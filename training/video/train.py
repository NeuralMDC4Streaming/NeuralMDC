"""Fine-tune the conditional video transformer on Vimeo-90K septuplets."""

import argparse
import json
import os
from pathlib import Path

import torch
from torch import distributed as dist
from torch.nn import functional as F
from torch.nn.parallel import DistributedDataParallel
from torch.utils.data import DataLoader, DistributedSampler, Subset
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


def epoch_loss(network, model, loader, device, weight, optimizer=None):
    """Return the summed loss and window count on this process."""
    network.train(optimizer is not None)
    totals = torch.zeros(2, dtype=torch.float64, device=device)
    with torch.set_grad_enabled(network.training):
        for batch in loader:
            batch = batch.to(device, non_blocking=True)
            h, w = batch.shape[-2:]
            dh, dw = (0, 0) if network.training else (-h % 64, -w % 64)
            padded = (
                F.pad(batch, (dw // 2, dw - dw // 2, dh // 2, dh - dh // 2)) if dh or dw else batch
            )
            frames = padded.unbind(dim=1)
            if optimizer:
                optimizer.zero_grad(set_to_none=True)
            results = network(frames)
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
            totals[0] += loss.detach() * len(batch)
            totals[1] += len(batch)
    return totals


def mean_loss(totals, world_size):
    if world_size > 1:
        dist.all_reduce(totals)
    return (totals[0] / totals[1]).item()


def apply_schedule(optimizer, scheduler, lr, epochs, completed):
    """Apply the requested schedule after restoring StepLR, so --lr and --epochs can change on resume."""
    scheduler.step_size = max(1, epochs // 2)
    scheduler.base_lrs = [lr] * len(optimizer.param_groups)
    current = lr * scheduler.gamma ** (completed // scheduler.step_size)
    for group in optimizer.param_groups:
        group["initial_lr"] = lr
        group["lr"] = current
    scheduler._last_lr = [current] * len(optimizer.param_groups)


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequences", type=Path, required=True)
    parser.add_argument("--train-list", type=Path, required=True)
    parser.add_argument("--val-list", type=Path)
    parser.add_argument(
        "--val-limit",
        type=int,
        default=1000,
        help="Validate on the first N listed sequences, as upstream does; 0 uses all",
    )
    parser.add_argument(
        "--image-weights", type=Path, help="Image checkpoint with the trained ELIC transforms"
    )
    parser.add_argument(
        "--temporal-weights", type=Path, help="Optional upstream v2 or release video checkpoint"
    )
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--run-dir", type=Path, default=Path("runs/video"))
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument(
        "--batch-size", type=int, default=12, help="Five-frame windows per process per step"
    )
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
    if args.workers < 0 or args.lr <= 0 or args.lambda_value < 0 or args.val_limit < 0:
        parser.error("invalid worker count, learning rate, distortion weight or validation limit")
    return args


def run(args, device, rank, world_size):
    latest = args.run_dir / "latest.pt"
    if latest.exists() and not args.resume:
        raise FileExistsError(f"{latest} exists. Resume or choose a fresh run directory.")
    if args.resume and not latest.is_file():
        raise FileNotFoundError(f"Cannot resume without {latest}")
    if rank == 0:
        args.run_dir.mkdir(parents=True, exist_ok=True)
    seed_process(args.seed)
    train_data = VimeoWindows(args.sequences, args.train_list, args.crop_size)
    sampler = DistributedSampler(train_data, seed=args.seed) if world_size > 1 else None
    train = DataLoader(
        train_data,
        batch_size=args.batch_size,
        shuffle=sampler is None,
        sampler=sampler,
        num_workers=args.workers,
        pin_memory=device.type == "cuda",
    )
    val = None
    if args.val_list:
        val_data = VimeoWindows(args.sequences, args.val_list, limit=args.val_limit or None)
        # Every process scores a disjoint shard, so validation also scales across GPUs.
        val = DataLoader(
            Subset(val_data, range(rank, len(val_data), world_size)), num_workers=args.workers
        )
    model = MaskedVideoModelingTransformer()
    if not args.resume:
        initialize(model, args.image_weights, args.temporal_weights)
    model.g_a.requires_grad_(False)
    model.g_s.requires_grad_(False)
    model.to(device)
    network = model
    if world_size > 1:
        ids = [device.index] if device.type == "cuda" else None
        network = DistributedDataParallel(model, device_ids=ids, broadcast_buffers=False)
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
        apply_schedule(optimizer, scheduler, args.lr, args.epochs, start)
    if rank == 0:
        print(
            json.dumps(
                {
                    "start_epoch": start,
                    "lr": optimizer.param_groups[0]["lr"],
                    "train_windows": len(train_data),
                    "val_windows": len(val_data) if val else 0,
                    "world_size": world_size,
                    "batch_per_process": args.batch_size,
                }
            ),
            flush=True,
        )
    for epoch in range(start, args.epochs):
        seed_process(args.seed + epoch * world_size + rank)
        if sampler is not None:
            sampler.set_epoch(epoch)
        lr = optimizer.param_groups[0]["lr"]
        totals = epoch_loss(network, model, train, device, args.lambda_value, optimizer)
        metrics = {"epoch": epoch + 1, "lr": lr, "train_loss": mean_loss(totals, world_size)}
        scheduler.step()
        if val:
            totals = epoch_loss(model, model, val, device, args.lambda_value)
            metrics["val_loss"] = mean_loss(totals, world_size)
        if rank == 0:
            if val and metrics["val_loss"] < best:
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
        if world_size > 1:
            dist.barrier()


def main():
    args = parse_args()
    world_size = int(os.environ.get("WORLD_SIZE", 1))
    local_rank = int(os.environ.get("LOCAL_RANK", 0))
    device = torch.device("cpu")
    if args.device == "cuda":
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA unavailable. Select --device cpu for CPU training.")
        torch.cuda.set_device(local_rank)
        device = torch.device("cuda", local_rank)
    if world_size > 1:
        dist.init_process_group(backend="nccl" if device.type == "cuda" else "gloo")
    try:
        run(args, device, dist.get_rank() if world_size > 1 else 0, world_size)
    finally:
        if dist.is_initialized():
            dist.destroy_process_group()


if __name__ == "__main__":
    main()
