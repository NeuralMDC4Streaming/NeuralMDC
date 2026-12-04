"""Seeded token splitting and per-description range coding, ported from infer_loss_aaai25.py."""

import random

import constriction
import numpy as np
import torch
from mt_model.codec import coding_order

from .model import predict


def layout(height, width, count, mode, seed, device):
    total = height * width
    if not 1 <= count <= total:
        raise ValueError(f"Expected 1 to {total} descriptions for this latent grid")
    positions = list(range(total))
    if mode == "interleave":
        groups = torch.arange(total) % count
    elif mode == "random":
        # Upstream uses shuffled raster indices and odd weights 1, 3, ..., 2M-1.
        random.Random(seed).shuffle(positions)
        sizes = [int(((2 * i + 1) / count**2) * total) for i in range(count)]
        sizes[-1] += total - sum(sizes)
        if min(sizes) < 1:
            raise ValueError("Grid too small for these unequal description sizes")
        groups = torch.empty(total, dtype=torch.long)
        start = 0
        for i, size in enumerate(sizes):
            groups[positions[start : start + size]] = i
            start += size
    else:
        raise ValueError(f"Unknown split mode: {mode}")
    return groups.view(height, width).to(device)


def probability_tables(params, radius):
    # Original discrete three-Gaussian mixture plus the 0.001 Laplace tail.
    probs, means, scales = params
    support = torch.arange(-radius, radius + 1, dtype=means.dtype, device=means.device)
    laplace = torch.distributions.Laplace(support.new_tensor(0.0), support.new_tensor(1.0))
    tail = 0.001 * (laplace.cdf(support + 0.5) - laplace.cdf(support - 0.5))
    block_size = max(1, min(1024, 262144 // support.numel()))
    for offset in range(0, means.size(1), block_size):
        sl = slice(offset, offset + block_size)
        diff = (support - means[:, sl, None]).abs()
        factor = -(2**-0.5)
        upper = 0.5 * torch.erfc(factor * ((0.5 - diff) / scales[:, sl, None]))
        lower = 0.5 * torch.erfc(factor * ((-0.5 - diff) / scales[:, sl, None]))
        tables = 0.999 * (probs[:, sl, None] * (upper - lower)).sum(dim=0) + tail
        yield sl, tables


def parameters_at(model, latent, visible, previous, previous_visible, active):
    params = predict(model, latent, visible, previous, previous_visible)
    return tuple(t[:, active].reshape(3, -1) for t in params)


def received_prefix(order, group, payload, limit=None):
    """Later QLDS stages depend on earlier decoded stages of the same description."""
    visible = torch.zeros_like(group)
    for index, step in enumerate(order[group].unique().tolist()):
        if (limit is not None and index >= limit) or f"s{step}" not in payload:
            break
        visible |= (order == step) & group
    return visible


def code_description(
    model, shape, group, previous, radius, *, source=None, payload=None, positions=None
):
    """Encode from source, or decode solely from words, position mask and prior context."""
    encoding = source is not None
    if encoding == (payload is not None):
        raise ValueError("Supply one of source or payload")
    result = torch.zeros(shape, device=group.device)
    order = coding_order(*shape[-2:]).to(group.device)
    family = constriction.stream.model.Categorical(perfect=True)
    words = {}
    for step in order[group if positions is None else positions].unique().tolist():
        active = ((order == step) & group).expand_as(result)
        visible = (order < step) & group
        params = parameters_at(model, result, visible, previous, group, active)
        name = f"s{step}"
        if encoding:
            symbols = (source[active] + radius).cpu().numpy().astype(np.int32)
            coder = constriction.stream.queue.RangeEncoder()
        else:
            coder = constriction.stream.queue.RangeDecoder(
                np.asarray(payload[name], dtype=np.uint32)
            )
            decoded = []
        for sl, tables in probability_tables(params, radius):
            probabilities = tables.double().cpu().numpy()
            if encoding:
                coder.encode(symbols[sl], family, probabilities)
            else:
                decoded.append(coder.decode(family, probabilities))
        if encoding:
            words[name] = coder.get_compressed()
            result[active] = source[active]
        else:
            values = np.concatenate(decoded).astype(np.int32) - radius
            result[active] = torch.from_numpy(values).to(result)
    return words if encoding else result


def recover(model, latent, visible, previous, radius):
    """Fill missing locations in QLDS order; retain every received symbol."""
    order = coding_order(*latent.shape[-2:]).to(latent.device)
    missing = ~visible
    for step in order[missing].unique().tolist():
        locations = (order == step) & missing
        active = locations.expand_as(latent)
        params = parameters_at(model, latent, visible, previous, None, active)
        guessed = [
            tables.argmax(dim=1) - radius for _, tables in probability_tables(params, radius)
        ]
        latent[active] = torch.cat(guessed).to(latent)
        visible = visible | locations
    return latent
