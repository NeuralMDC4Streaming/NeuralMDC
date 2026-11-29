from pathlib import Path

from PIL import Image
from torch.utils.data import Dataset
from torchvision import transforms


class ImageFolder(Dataset):
    """Load images recursively, retaining full resolution for validation."""

    def __init__(self, root, crop_size=None):
        root = Path(root).expanduser()
        if not root.is_dir():
            raise ValueError(f"Image directory does not exist: {root}")
        extensions = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
        self.paths = sorted(p for p in root.rglob("*") if p.suffix.lower() in extensions and p.is_file())
        if not self.paths:
            raise ValueError(f"No supported images found in {root}")
        ops = [transforms.RandomCrop(crop_size, pad_if_needed=True)] if crop_size else []
        self.transform = transforms.Compose([*ops, transforms.ToTensor()])

    def __len__(self):
        return len(self.paths)

    def __getitem__(self, index):
        with Image.open(self.paths[index]) as image:
            return self.transform(image.convert("RGB"))
