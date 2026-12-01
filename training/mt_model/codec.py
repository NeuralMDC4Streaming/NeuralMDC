"""Image codec and likelihood-based validation from the upstream M2T training path."""
from functools import lru_cache

import numpy as np
import torch
from torch import nn

from .elic import ELICAnalysis, ELICSynthesis
from .layers import make_conv, quantize_ste
from .transformer import SwinTransformerBlock


def mixture_likelihood(symbols, probs, means, scales):
    normal = torch.distributions.Normal(means, scales)
    mass = normal.cdf(symbols + 0.5) - normal.cdf(symbols - 0.5)
    # Match the effective upstream training expression, including the 0.999 factor.
    return 0.999 * (probs * mass).sum(dim=0) + 1e-10


@lru_cache(maxsize=16)
def coding_order(height, width, steps=12):
    """Generate the upstream QLDS schedule once per validation latent shape on CPU."""
    count = height * width
    order = np.full((height, width), -1, dtype=np.int64)
    g = 1.32471795724474602596
    a1, a2 = 1.0 / g, 1.0 / g / g
    n = filled = 0
    while filled < count:
        n += 1
        row = round(((0.5 + n * a1) % 1) * height) % height
        col = round(((0.5 + n * a2) % 1) * width) % width
        if order[row, col] == -1:
            order[row, col] = filled
            filled += 1

    ratios = (np.arange(steps) + 1) / steps
    limits = np.clip(np.floor(count * ratios ** 2.2), 0, count - 1)
    for step, limit in enumerate(limits):
        order[(order <= limit) & (order > step)] = step
    return torch.from_numpy(order)


class MaskedImageTransformer(nn.Module):
    def __init__(self, latent_dim=192, dim=768, depth=12):
        super().__init__()
        self.dim = dim
        self.delta = 5.0
        self.blocks = nn.ModuleList([
            SwinTransformerBlock(dim=dim, num_heads=8, window_size=4,
                                 shift_size=0 if i % 2 == 0 else 2)
            for i in range(depth)
        ])
        self.embedding_layer = nn.Linear(latent_dim, dim)
        self.entropy_parameters = nn.Sequential(
            make_conv(dim, dim * 4, 1, 1), nn.GELU(),
            make_conv(dim * 4, dim * 4, 1, 1), nn.GELU(),
            make_conv(dim * 4, latent_dim * 9, 1, 1),
        )
        self.mask_token = nn.Parameter(torch.zeros(1, 1, latent_dim))

    def forward_with_given_mask(self, latent_hat, mask):
        batch, channels, height, width = latent_hat.shape
        tokens = latent_hat.flatten(2).transpose(1, 2)
        visible = mask.flatten(2).transpose(1, 2)
        tokens = tokens * visible + self.mask_token * (1 - visible)
        tokens = self.embedding_layer(tokens / self.delta)
        for block in self.blocks:
            tokens = block(tokens, (height, width))
        features = tokens.transpose(1, 2).reshape(batch, self.dim, height, width)
        shape = (batch, 3, channels, height, width)
        probs, means, scales = self.entropy_parameters(features).chunk(3, dim=1)
        return (probs.reshape(shape).softmax(dim=1).transpose(0, 1),
                means.reshape(shape).transpose(0, 1),
                scales.abs().reshape(shape).transpose(0, 1).clamp(1e-10, 1e10))

    def forward_with_random_mask(self, latent):
        height, width = latent.shape[-2:]
        noisy = latent + torch.empty_like(latent).uniform_(-0.5, 0.5)
        latent_hat = quantize_ste(latent)
        rank = int(np.random.uniform(0.05, 0.99) * height * width)
        scores = torch.randn(height * width).to(latent.device)
        visible = (scores > scores.sort().values[rank]).reshape(1, 1, height, width)
        mask = visible.expand_as(latent).to(latent.dtype)
        probs, means, scales = self.forward_with_given_mask(latent_hat, mask)
        hidden = mask == 0
        likelihoods = torch.ones_like(latent)
        likelihoods[hidden] = mixture_likelihood(noisy[hidden], probs[:, hidden],
                                                  means[:, hidden], scales[:, hidden])
        return latent_hat, likelihoods

    def inference(self, latent_hat):
        order_cpu = coding_order(*latent_hat.shape[-2:])
        order = order_cpu.to(latent_hat.device).expand_as(latent_hat)
        likelihoods = torch.empty_like(latent_hat)
        for step in order_cpu.unique().tolist():
            mask = (order < step).to(latent_hat.dtype)
            probs, means, scales = self.forward_with_given_mask(latent_hat, mask)
            current = order == step
            likelihoods[current] = mixture_likelihood(latent_hat[current], probs[:, current],
                                                       means[:, current], scales[:, current])
        return likelihoods


class MaskedImageModelingTransformer(nn.Module):
    def __init__(self):
        super().__init__()
        self.g_a = ELICAnalysis()
        self.g_s = ELICSynthesis()
        self.mim = MaskedImageTransformer()

    def forward(self, x):
        latent_hat, likelihoods = self.mim.forward_with_random_mask(self.g_a(x))
        return {"x_hat": self.g_s(latent_hat), "likelihoods": likelihoods}

    def inference(self, x):
        latent_hat = self.g_a(x).round()
        return {"x_hat": self.g_s(latent_hat), "likelihoods": self.mim.inference(latent_hat)}
