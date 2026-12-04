"""Temporal model from net/mit_video_v2.py in xinyuesherry/mt (d27ee89)."""

import itertools

import numpy as np
import torch
from mt_model.codec import MaskedImageTransformer, coding_order, mixture_likelihood
from mt_model.elic import ELICAnalysis, ELICSynthesis
from mt_model.layers import quantize_ste
from torch import nn


def predict(model, current, visible, previous=None, previous_visible=None):
    """Return mixture parameters for current-frame symbols only."""
    channels = current.shape[1]
    mask = visible.expand_as(current).to(current.dtype)
    if previous is not None:
        if previous_visible is None:
            previous_visible = torch.ones_like(mask)
        current = torch.cat((previous, current), dim=1)
        mask = torch.cat((previous_visible.expand_as(previous).to(current.dtype), mask), dim=1)
    params = model.mim.forward_with_given_mask(current, mask)
    return tuple(t[:, :, -channels:] for t in params)


class MaskedVideoModelingTransformer(nn.Module):
    def __init__(self):
        super().__init__()
        self.g_a = ELICAnalysis()
        self.g_s = ELICSynthesis()
        self.mim = MaskedImageTransformer(latent_dim=384)

    def _training_pair(self, previous, current):
        quantized = quantize_ste(current)
        noisy = current + torch.empty_like(current).uniform_(-0.5, 0.5)
        # The upstream pair also draws noise for the visible reference. Preserve its RNG sequence.
        torch.empty_like(previous).uniform_(-0.5, 0.5)
        h, w = current.shape[-2:]
        rank = int(np.random.uniform(0.05, 0.99) * h * w)
        scores = torch.randn(h * w, device="cpu").to(current.device)
        visible = (scores > scores.sort().values[rank]).view(1, 1, h, w)
        hidden = ~visible.expand_as(current)
        params = predict(self, quantized, visible, quantize_ste(previous))
        likelihood = torch.ones_like(current)
        likelihood[hidden] = mixture_likelihood(noisy[hidden], *(t[:, hidden] for t in params))
        return quantized, likelihood

    def _validation_pair(self, previous, current):
        quantized = current.round()
        order = coding_order(*current.shape[-2:]).to(current.device)
        likelihood = torch.empty_like(current)
        for step in order.unique().tolist():
            active = (order == step).expand_as(current)
            params = predict(self, quantized, order < step, previous.round())
            likelihood[active] = mixture_likelihood(
                quantized[active], *(t[:, active] for t in params)
            )
        return quantized, likelihood

    def forward(self, frames):
        # Each target uses the immediately preceding frame in the five-frame window.
        latents = [self.g_a(image) for image in frames]
        pair = self._training_pair if self.training else self._validation_pair
        results = []
        for previous, current in itertools.pairwise(latents):
            quantized, likelihood = pair(previous, current)
            results.append({"x_hat": self.g_s(quantized), "likelihoods": likelihood})
        return results
