"""Train the M2T image compression model on folders of RGB images."""
import argparse
import json
import math
import os
import random
import tempfile
from pathlib import Path

import numpy as np
import torch
from torch import distributed as dist
from torch.nn import functional as F
from torch.nn.parallel import DistributedDataParallel
from torch.utils.data import DataLoader, DistributedSampler

from data import ImageFolder
from mt_model.codec import MaskedImageModelingTransformer


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("--train-dir", type=Path, required=True, help="Folder of training images")
    parser.add_argument("--val-dir", type=Path, help="Optional folder of validation images")
    parser.add_argument("--run-dir", type=Path, default=Path("runs/mt"), help="Logs and epoch checkpoints")
    parser.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    parser.add_argument("--crop-size", type=int, default=384, help="Square crop, multiple of 16")
    parser.add_argument("--batch-size", type=int, default=12, help="Images per training process")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--epochs", type=int, default=100, help="Total number of epochs, including completed epochs")
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--lambda-value", type=float, default=0.0035)
    parser.add_argument("--weight-decay", type=float, default=0.03)
    parser.add_argument("--clip-max-norm", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=1024)
    parser.add_argument("--log-every", type=int, default=100)
    start = parser.add_mutually_exclusive_group()
    start.add_argument("--weights", type=Path, help="Initialize weights from an upstream or clean checkpoint")
    start.add_argument("--resume", action="store_true", help="Resume run-dir/latest.pt at the next epoch")
    args = parser.parse_args()
    if args.crop_size < 16 or args.crop_size % 16:
        parser.error("--crop-size must be a positive multiple of 16")
    if min(args.epochs, args.batch_size, args.log_every) < 1 or args.workers < 0:
        parser.error("epochs, batch-size and log-every must be positive, and workers nonnegative")
    if args.lr <= 0 or min(args.lambda_value, args.weight_decay, args.clip_max_norm) < 0:
        parser.error("lr must be positive, and loss/decay/clipping settings nonnegative")
    return args


def seed_process(seed):
    random.seed(seed)
    np.random.seed(seed % 2**32)
    torch.manual_seed(seed)


def rate_distortion(results, image, weight):
    pixels = image.shape[0] * image.shape[2] * image.shape[3]
    bpp = (-torch.log2(results["likelihoods"])).clamp(0, 50).sum() / pixels
    mse = F.mse_loss(results["x_hat"], image)
    return bpp + weight * 255 ** 2 * mse, bpp, mse


@torch.inference_mode()
def validate(model, loader, device, weight):
    model.eval()
    totals = np.zeros(3)
    for image in loader:
        image = image.to(device)
        h, w = image.shape[-2:]
        dh, dw = -h % 64, -w % 64
        top, left = dh // 2, dw // 2
        padded = F.pad(image, (left, dw - left, top, dh - top))
        results = model.inference(padded)
        results["x_hat"] = results["x_hat"][..., top:top + h, left:left + w]
        loss, bpp, mse = rate_distortion(results, image, weight)
        psnr = -10 * math.log10(mse.item()) if mse.item() > 0 else math.inf
        totals += (loss.item(), bpp.item(), psnr)
    loss, bpp, psnr = totals / len(loader)
    if not np.isfinite(loss):
        raise FloatingPointError("Non-finite validation loss")
    return {"val_loss": loss, "val_bpp": bpp, "val_psnr_db": psnr}


def save_atomic(value, path):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
    try:
        torch.save(value, name)
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def read_weights(path):
    state = torch.load(path, map_location="cpu", weights_only=True)
    state = state.get("state_dict", state)
    # Upstream DataParallel prefixes keys and saves resolution-specific attention masks.
    weights = {key.removeprefix("module."): tensor for key, tensor in state.items()
               if not key.endswith(".attn_mask")}
    return weights


def load_weights(model, path):
    model.load_state_dict(read_weights(path), strict=True)


def train(args, device, rank, world_size):
    seed_process(args.seed)
    train_data = ImageFolder(args.train_dir, args.crop_size)
    sampler = DistributedSampler(train_data, seed=args.seed) if world_size > 1 else None
    loader = DataLoader(train_data, batch_size=args.batch_size, num_workers=args.workers,
                        shuffle=sampler is None, sampler=sampler, pin_memory=device.type == "cuda")
    val_loader = None
    if rank == 0 and args.val_dir:
        val_loader = DataLoader(ImageFolder(args.val_dir), batch_size=1, num_workers=args.workers)

    latest = args.run_dir / "latest.pt"
    if latest.exists() and not args.resume:
        raise FileExistsError(f"{latest} already exists. Use --resume or choose another --run-dir.")
    if args.resume and not latest.is_file():
        raise FileNotFoundError(f"Cannot resume without {latest}")
    if rank == 0:
        args.run_dir.mkdir(parents=True, exist_ok=True)

    model = MaskedImageModelingTransformer()
    if args.weights:
        load_weights(model, args.weights)
    if args.lambda_value == 0:
        model.g_a.requires_grad_(False)
        model.g_s.requires_grad_(False)
    model.to(device)
    network = model
    if world_size > 1:
        ids = [device.index] if device.type == "cuda" else None
        network = DistributedDataParallel(model, device_ids=ids, broadcast_buffers=False)
    optimizer = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad), lr=args.lr,
                                  betas=(0.9, 0.98), weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.StepLR(optimizer, step_size=max(1, args.epochs // 2), gamma=0.1)
    start_epoch, step, best = 0, 0, math.inf
    if args.resume:
        ckpt = torch.load(latest, map_location="cpu", weights_only=True)
        model.load_state_dict(ckpt["state_dict"])
        optimizer.load_state_dict(ckpt["optimizer"])
        scheduler.load_state_dict(ckpt["scheduler"])
        start_epoch, step, best = ckpt["epoch"], ckpt["step"], ckpt["best_val_loss"]
        del ckpt
    config = {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()}
    if rank == 0:
        print(json.dumps(dict(config, start_epoch=start_epoch, train_images=len(train_data),
                              val_images=len(val_loader.dataset) if val_loader else 0,
                              world_size=world_size)), flush=True)

    for epoch in range(start_epoch, args.epochs):
        seed_process(args.seed + epoch * world_size + rank)
        if sampler is not None:
            sampler.set_epoch(epoch)
        network.train()
        epoch_sum = torch.zeros(2, dtype=torch.float64, device=device)
        lr = optimizer.param_groups[0]["lr"]
        for image in loader:
            image = image.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            loss, bpp, mse = rate_distortion(network(image), image, args.lambda_value)
            if not torch.isfinite(loss):
                raise FloatingPointError(f"Non-finite training loss at step {step + 1}")
            loss.backward()
            if args.clip_max_norm > 0:
                torch.nn.utils.clip_grad_norm_(network.parameters(), args.clip_max_norm, error_if_nonfinite=True)
            optimizer.step()
            step += 1
            epoch_sum[0] += loss.detach() * len(image)
            epoch_sum[1] += len(image)
            if rank == 0 and (step == 1 or step % args.log_every == 0):
                print(f"epoch={epoch + 1} step={step} loss={loss.item():.5f} "
                      f"bpp={bpp.item():.5f} mse={mse.item():.6f}", flush=True)
        scheduler.step()
        if world_size > 1:
            dist.reduce(epoch_sum, dst=0)
        if rank == 0:
            metrics = {"epoch": epoch + 1, "step": step, "lr": lr,
                       "train_loss": (epoch_sum[0] / epoch_sum[1]).item()}
            if val_loader is not None:
                metrics.update(validate(model, val_loader, device, args.lambda_value))
                if metrics["val_loss"] < best:
                    best = float(metrics["val_loss"])
                    save_atomic({"state_dict": model.state_dict(), "epoch": epoch + 1,
                                 "val_loss": best}, args.run_dir / "best.pt")
            save_atomic({"state_dict": model.state_dict(), "optimizer": optimizer.state_dict(),
                         "scheduler": scheduler.state_dict(), "epoch": epoch + 1, "step": step,
                         "best_val_loss": best, "config": config}, latest)
            record = json.dumps(metrics)
            print(record, flush=True)
            with (args.run_dir / "metrics.jsonl").open("a") as log:
                log.write(record + "\n")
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
        rank = dist.get_rank() if world_size > 1 else 0
        train(args, device, rank, world_size)
    finally:
        if dist.is_initialized():
            dist.destroy_process_group()


if __name__ == "__main__":
    main()
