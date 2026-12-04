from pathlib import Path

import torch
from PIL import Image
from torch.utils.data import Dataset
from torchvision.transforms import RandomCrop
from torchvision.transforms.functional import to_tensor


def read_frame(path):
    with Image.open(path) as im:
        return to_tensor(im.convert("RGB"))


class VimeoWindows(Dataset):
    """Three contiguous five-frame windows per listed Vimeo-90K septuplet."""

    def __init__(self, root, split, crop=None, limit=None):
        self.crop = crop
        self.sequences = []
        names = [name for name in Path(split).read_text().splitlines() if name.strip()]
        for name in names[:limit]:
            folder = Path(root) / name.strip()
            frames = [folder / f"im{i}.png" for i in range(1, 8)]
            for path in frames:
                if not path.is_file():
                    raise FileNotFoundError(path)
            self.sequences.append(frames)
        if not self.sequences:
            raise ValueError(f"No sequences listed in {split}")

    def __len__(self):
        return 3 * len(self.sequences)

    def __getitem__(self, index):
        sequence, offset = divmod(index, 3)
        frames = torch.stack([read_frame(p) for p in self.sequences[sequence][offset : offset + 5]])
        if self.crop:
            frames = RandomCrop(self.crop)(frames)  # sample the same crop for all five frames
        return frames
