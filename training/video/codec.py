"""Encode ordered frames into description files, or reconstruct from any received subset."""

import argparse
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch
import torch.nn.functional as F
from mt_model.codec import MaskedImageModelingTransformer, coding_order
from torchvision.transforms.functional import to_pil_image
from train import load_weights

from .data import read_frame
from .descriptions import code_description, layout, received_prefix, recover
from .model import MaskedVideoModelingTransformer


def filename(frame, stream):
    return f"frame-{frame:06d}/description-{stream:03d}.npz"


def natural_key(path):
    return [int(s) if i % 2 else s.lower() for i, s in enumerate(re.split(r"(\d+)", path.name))]


def setup(args):
    models = [MaskedImageModelingTransformer(), MaskedVideoModelingTransformer()]
    for model, path in zip(models, [args.image_weights, args.video_weights]):
        load_weights(model, path)
        model.eval().to(args.device)
    return models


def encode(args, dest, models):
    paths = sorted(
        (
            p
            for p in args.frames.iterdir()
            if p.is_file()
            and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}
        ),
        key=natural_key,
    )
    if not paths:
        raise ValueError(f"No frames in {args.frames}")
    radii = []
    previous = None
    for i, p in enumerate(paths):
        image = read_frame(p).unsqueeze(0).to(args.device)
        if i == 0:
            h, w = image.shape[-2:]
            dh, dw = -h % 64, -w % 64
            groups = layout(
                (h + dh) // 16, (w + dw) // 16, args.streams, args.split, args.seed, args.device
            )
        if image.shape[-2:] != (h, w):
            raise ValueError(f"Frame size changed at {p.name}")
        padded = F.pad(image, (dw // 2, dw - dw // 2, dh // 2, dh - dh // 2))
        intra = i % args.gop == 0
        model = models[0 if intra else 1]
        latent = model.g_a(padded).round()
        radius = max(1, int(latent.abs().max().item()))
        radii.append(radius)
        for sid in range(args.streams):
            words = code_description(
                model,
                latent.shape,
                groups == sid,
                None if intra else previous,
                radius,
                source=latent,
            )
            path = dest / filename(i, sid)
            path.parent.mkdir(exist_ok=True)
            np.savez(path, **words)
        previous = latent
    info = {
        "version": 1,
        "height": h,
        "width": w,
        "descriptions": args.streams,
        "split": args.split,
        "seed": args.seed,
        "gop": args.gop,
        "radii": radii,
    }
    (dest / "manifest.json").write_text(json.dumps(info, indent=2) + "\n")
    print(f"Encoded {len(paths)} frames, {args.streams} descriptions per frame.")


def decode(args, dest, models):
    info = json.loads((args.input / "manifest.json").read_text())
    if info["version"] != 1:
        raise ValueError("Unsupported video reference format")
    h, w = info["height"], info["width"]
    dh, dw = -h % 64, -w % 64
    count = info["descriptions"]
    groups = layout((h + dh) // 16, (w + dw) // 16, count, info["split"], info["seed"], args.device)
    limits = dict(args.keep_steps)
    if any(s < 0 or s >= count for s in (*args.drop, *limits)):
        raise ValueError(f"Description IDs must be in [0, {count - 1}]")
    order = coding_order(*groups.shape).to(groups.device)
    shape = (1, 192, *groups.shape)
    previous = None
    previous_complete = set()
    for i, radius in enumerate(info["radii"]):
        intra = i % info["gop"] == 0
        model = models[0 if intra else 1]
        reference = None if intra else previous
        latent = torch.zeros(shape, device=args.device)
        visible = torch.zeros_like(groups, dtype=torch.bool)
        complete = set()
        for sid in range(count):
            path = args.input / filename(i, sid)
            if (
                sid in args.drop
                or not path.is_file()
                or (not intra and sid not in previous_complete)
            ):
                continue
            mask = groups == sid
            with np.load(path, allow_pickle=False) as payload:
                arrived = received_prefix(order, mask, payload.files, limits.get(sid))
                part = code_description(
                    model, shape, mask, reference, radius, payload=payload, positions=arrived
                )
            latent[:, :, arrived] = part[:, :, arrived]
            visible |= arrived
            if torch.equal(arrived, mask):
                complete.add(sid)
        if len(complete) < count:
            # The upstream temporal recovery uses the maximum previous symbol.
            bound = radius if intra else max(1, int(previous.max().item()))
            recover(model, latent, visible, reference, bound)
        image = model.g_s(latent)[0, :, dh // 2 : dh // 2 + h, dw // 2 : dw // 2 + w].clamp(0, 1)
        to_pil_image(image.cpu()).save(dest / f"frame-{i:06d}.png")
        print(
            f"frame={i} complete_ids={sorted(complete)} recovered_positions={(~visible).sum().item()}"
        )
        previous, previous_complete = latent, complete


def stream_limit(value):
    try:
        sid, steps = map(int, value.split(":"))
        if steps < 0:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError("Expected STREAM:STEPS with a nonnegative step count")
    return sid, steps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--image-weights", type=Path, required=True)
    common.add_argument("--video-weights", type=Path, required=True)
    common.add_argument("--out", type=Path, required=True)
    common.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    modes = parser.add_subparsers(required=True, dest="mode")
    enc = modes.add_parser("encode", parents=[common])
    enc.add_argument(
        "--frames", type=Path, required=True, help="Folder of numbered images in display order"
    )
    enc.add_argument("--streams", type=int, default=4)
    enc.add_argument("--split", choices=("random", "interleave"), default="random")
    enc.add_argument("--seed", type=int, default=0)
    enc.add_argument("--gop", type=int, default=32)
    dec = modes.add_parser("decode", parents=[common])
    dec.add_argument("--input", type=Path, required=True)
    dec.add_argument(
        "--drop", nargs="*", type=int, default=[], help="Zero-based description IDs to omit"
    )
    dec.add_argument(
        "--keep-steps",
        nargs="+",
        type=stream_limit,
        default=[],
        metavar="STREAM:N",
        help="Keep only the first N nonempty entropy blocks of selected descriptions",
    )
    args = parser.parse_args()
    if args.mode == "encode" and min(args.gop, args.streams) < 1:
        parser.error("gop and streams must be positive")
    if args.out.exists():
        parser.error(f"Choose a new output directory: {args.out}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    models = setup(args)
    with TemporaryDirectory(dir=args.out.parent) as tmp, torch.inference_mode():
        dest = Path(tmp) / "result"
        dest.mkdir()
        if args.mode == "encode":
            encode(args, dest, models)
        else:
            decode(args, dest, models)
        os.rename(dest, args.out)


if __name__ == "__main__":
    main()
