"""Run from training/ with python -m unittest video.test_descriptions."""

import unittest

import torch
from mt_model.codec import MaskedImageTransformer, coding_order
from torch import nn

from .descriptions import code_description, layout, received_prefix, recover


class DescriptionTest(unittest.TestCase):
    @torch.inference_mode()
    def test_sparse_steps_and_missing_tail(self):
        torch.manual_seed(123)
        shape = (1, 4, 4, 4)
        y = torch.randint(-2, 3, shape).float()
        previous = torch.randint(-2, 3, shape).float()
        groups = layout(4, 4, 4, "random", 0, "cpu")
        self.assertEqual(groups.flatten().bincount().tolist(), [1, 3, 5, 7])
        order = coding_order(4, 4)
        for reference in (None, previous):
            model = nn.Module()
            model.mim = MaskedImageTransformer(
                latent_dim=4 if reference is None else 8, dim=16, depth=2
            )
            model.eval()
            full = torch.zeros_like(y)
            for sid in range(4):
                mask = groups == sid
                payload = code_description(model, shape, mask, reference, 2, source=y)
                part = code_description(model, shape, mask, reference, 2, payload=payload)
                full[:, :, mask] = part[:, :, mask]
                # A missing intermediate block invalidates later blocks of this stream.
                keys = list(payload)
                if len(keys) > 1:
                    payload.pop(keys[1])
                    prefix = received_prefix(order, mask, payload)
                    self.assertTrue(torch.equal(prefix, mask & (order == int(keys[0][1:]))))
                    part = code_description(
                        model, shape, mask, reference, 2, payload=payload, positions=prefix
                    )
                    restored = recover(model, part, prefix, reference, 2)
                    self.assertTrue(torch.equal(restored[:, :, prefix], y[:, :, prefix]))
                    self.assertTrue(torch.isfinite(restored).all())
            self.assertTrue(torch.equal(full, y))
