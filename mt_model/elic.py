# Copyright (c) Meta Platforms, Inc. and affiliates.
#
# This source code is licensed under the MIT license found in the
# LICENSE file in the root directory of this source tree.

from typing import List, Optional

import torch.nn as nn
from compressai.layers import AttentionBlock
from torch import Tensor

from .layers import make_conv, make_deconv


class ResidualUnit(nn.Module):
    """Simple residual unit"""

    def __init__(self, N: int) -> None:
        super().__init__()
        self.conv = nn.Sequential(
            make_conv(N, N // 2, kernel_size=1),
            nn.ReLU(inplace=True),
            make_conv(N // 2, N // 2, kernel_size=3),
            nn.ReLU(inplace=True),
            make_conv(N // 2, N, kernel_size=1),
        )
        self.activation = nn.ReLU(inplace=True)

    def forward(self, x: Tensor) -> Tensor:
        identity = x
        out = self.conv(x)
        out += identity
        out = self.activation(out)
        return out


class ELICAnalysis(nn.Module):
    def __init__(
            self,
            num_residual_blocks=3,
            channels: List[int] = [256, 256, 256, 192],
            compression_channels: Optional[int] = None,
    ) -> None:
        """Analysis transform from ELIC (https://arxiv.org/abs/2203.10886), which
        can be configured to match the one from "Devil's in the Details"
        (https://arxiv.org/abs/2203.08450).

        Args:
            num_residual_blocks: defaults to 3.
            channels: defaults to [256, 256, 256, 192].
            compression_channels: optional, defaults to None. If provided, it must equal
                the last element of `channels`.
        """
        super().__init__()
        if len(channels) != 4:
            raise ValueError(f"ELIC uses 4 conv layers (not {len(channels)}).")
        if compression_channels is not None and compression_channels != channels[-1]:
            raise ValueError(
                "output_channels specified but does not match channels: "
                f"{compression_channels} vs. {channels}"
            )
        self._compression_channels = (
            compression_channels if compression_channels is not None else channels[-1]
        )

        def res_units(N):
            return [ResidualUnit(N) for _ in range(num_residual_blocks)]

        channels = [3] + channels

        self.transforms = nn.Sequential(
            make_conv(channels[0], channels[1], kernel_size=5, stride=2),
            *res_units(channels[1]),
            make_conv(channels[1], channels[2], kernel_size=5, stride=2),
            *res_units(channels[2]),
            AttentionBlock(channels[2]),
            make_conv(channels[2], channels[3], kernel_size=5, stride=2),
            *res_units(channels[3]),
            make_conv(channels[3], channels[4], kernel_size=5, stride=2),
            AttentionBlock(channels[4]),
        )

    @property
    def compression_channels(self) -> int:
        return self._compression_channels

    def forward(self, x: Tensor) -> Tensor:
        x = self.transforms(x)
        return x


class ELICSynthesis(nn.Module):
    def __init__(
            self,
            num_residual_blocks=3,
            channels: List[int] = [192, 256, 256, 3],
            output_channels: Optional[int] = None
    ) -> None:
        """
        Synthesis transform from ELIC (https://arxiv.org/abs/2203.10886).

        Args:
            num_residual_blocks: defaults to 3.
            channels: defaults to [192, 256, 256, 3].
            output_channels: optional, defaults to None. If provided, it must equal
                the last element of `channels`.
        """
        super().__init__()
        if len(channels) != 4:
            raise ValueError(f"ELIC uses 4 conv layers (not {channels}).")
        if output_channels is not None and output_channels != channels[-1]:
            raise ValueError(
                "output_channels specified but does not match channels: "
                f"{output_channels} vs. {channels}"
            )

        self._compression_channels = channels[0]

        def res_units(N: int) -> List:
            return [ResidualUnit(N) for _ in range(num_residual_blocks)]

        channels = [channels[0]] + channels
        self.transforms = nn.Sequential(
            AttentionBlock(channels[0]),
            make_deconv(channels[0], out_channels=channels[1], kernel_size=5, stride=2),
            *res_units(channels[1]),
            make_deconv(channels[1], out_channels=channels[2], kernel_size=5, stride=2),
            AttentionBlock(channels[2]),
            *res_units(channels[2]),
            make_deconv(channels[2], out_channels=channels[3], kernel_size=5, stride=2),
            *res_units(channels[3]),
            make_deconv(channels[3], out_channels=channels[4], kernel_size=5, stride=2),
        )

    @property
    def compression_channels(self) -> int:
        return self._compression_channels

    def forward(self, x: Tensor) -> Tensor:
        x = self.transforms(x)
        return x
