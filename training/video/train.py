"""Fine-tune the conditional video transformer on Vimeo-90K septuplets."""

import argparse
import json
from pathlib import Path

import torch
from torch.nn import functional as F
from torch.utils.data import DataLoader
from train import rate_distortion, read_weights, save_atomic, seed_process

from .data import VimeoWindows
from .model import MaskedVideoModelingTransformer


def initialize(model, image_path, temporal_path):
    weights = read_weights(image_path)
    for name in ("g_a", "g_s"):
        prefix = name + "."
        part = {k[len(prefix) :]: v for k, v in weights.items() if k.startswith(prefix)}
        getattr(model, name).load_state_dict(part, strict=True)
    if temporal_path:
        weights = read_weights(temporal_path)
        model.mim.load_state_dict(
            {k[4:]: v for k, v in weights.items() if k.startswith("mim.")}, strict=True
        )


def epoch_loss(model, loader, device, weight, optimizer=None):
    model.train(optimizer is not None)
    total, count = 0.0, 0
    with torch.set_grad_enabled(model.training):
        for batch in loader:
            batch = batch.to(device)
            h, w = batch.shape[-2:]
            dh, dw = (0, 0) if model.training else (-h % 64, -w % 64)
            padded = (
                F.pad(batch, (dw // 2, dw - dw // 2, dh // 2, dh - dh // 2)) if dh or dw else batch
            )
            frames = padded.unbind(dim=1)
            if optimizer:
                optimizer.zero_grad(set_to_none=True)
            results = model(frames)
            for result in results:
                result["x_hat"] = result["x_hat"][..., dh // 2 : dh // 2 + h, dw // 2 : dw // 2 + w]
            loss = sum(
                rate_distortion(result, target, weight)[0]
                for result, target in zip(results, batch.unbind(dim=1)[1:])
            )
            if not torch.isfinite(loss):
                raise FloatingPointError("Non-finite video loss")
            if optimizer:
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.mim.parameters(), 1.0, error_if_nonfinite=True)
                optimizer.step()
            total += loss.item() * len(batch)
            count += len(batch)
    return total / count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequences", type=Path, required=True)
    parser.add_argument("--train-list", type=Path, required=True)
    parser.add_argument("--val-list", type=Path)
    parser.add_argument(
        "--image-weights", type=Path, help="Image checkpoint with the trained ELIC transforms"
    )
    parser.add_argument(
        "--temporal-weights", type=Path, help="Optional upstream v2 or release video checkpoint"
    )
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--run-dir", type=Path, default=Path("runs/video"))
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--crop-size", type=int, default=256)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--lambda-value", type=float, default=0.0035)
    parser.add_argument("--seed", type=int, default=1024)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    args = parser.parse_args()
    if not args.resume and not args.image_weights:
        parser.error("a new run requires --image-weights")
    if args.resume and (args.image_weights or args.temporal_weights):
        parser.error("use either --resume or initialization weights")
    if args.crop_size < 16 or args.crop_size % 16 or min(args.epochs, args.batch_size) < 1:
        parser.error("use a positive crop divisible by 16 and positive epochs and batch size")
    if args.workers < 0 or args.lr <= 0 or args.lambda_value < 0:
        parser.error("invalid worker count, learning rate or distortion weight")
    latest = args.run_dir / "latest.pt"
    if latest.exists() and not args.resume:
        raise FileExistsError(f"{latest} exists. Resume or choose a fresh run directory.")
    args.run_dir.mkdir(parents=True, exist_ok=True)
    seed_process(args.seed)
    train = DataLoader(
        VimeoWindows(args.sequences, args.train_list, args.crop_size),
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=args.workers,
    )
    val = (
        DataLoader(VimeoWindows(args.sequences, args.val_list), num_workers=args.workers)
        if args.val_list
        else None
    )
    model = MaskedVideoModelingTransformer()
    if not args.resume:
        initialize(model, args.image_weights, args.temporal_weights)
    model.g_a.requires_grad_(False)
    model.g_s.requires_grad_(False)
    model.to(args.device)
    optimizer = torch.optim.AdamW(
        model.mim.parameters(), lr=args.lr, betas=(0.9, 0.98), weight_decay=0.03
    )
    scheduler = torch.optim.lr_scheduler.StepLR(optimizer, max(1, args.epochs // 2), gamma=0.1)
    start, best = 0, float("inf")
    if args.resume:
        state = torch.load(latest, map_location="cpu", weights_only=True)
        model.load_state_dict(state["state_dict"])
        optimizer.load_state_dict(state["optimizer"])
        scheduler.load_state_dict(state["scheduler"])
        start, best = state["epoch"], state["best_val_loss"]
        del state
    for epoch in range(start, args.epochs):
        seed_process(args.seed + epoch)
        loss = epoch_loss(model, train, args.device, args.lambda_value, optimizer)
        metrics = {"epoch": epoch + 1, "train_loss": loss}
        scheduler.step()
        if val:
            metrics["val_loss"] = epoch_loss(model, val, args.device, args.lambda_value)
            if metrics["val_loss"] < best:
                best = metrics["val_loss"]
                save_atomic(
                    {"state_dict": model.state_dict(), "epoch": epoch + 1, "val_loss": best},
                    args.run_dir / "best.pt",
                )
        save_atomic(
            {
                "state_dict": model.state_dict(),
                "epoch": epoch + 1,
                "optimizer": optimizer.state_dict(),
                "scheduler": scheduler.state_dict(),
                "best_val_loss": best,
            },
            latest,
        )
        print(json.dumps(metrics), flush=True)


if __name__ == "__main__":
    main()
