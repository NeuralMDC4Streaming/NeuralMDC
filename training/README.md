# M2T image compression training

The training code in this directory trains the M2T image codec on a folder of images. An ELIC encoder turns RGB images into latents, a 12-layer Swin Transformer estimates their coding probabilities, and an ELIC decoder reconstructs the images. This copy follows the image model from [xinyuesherry/mt at commit d27ee89](https://github.com/xinyuesherry/mt/tree/d27ee89ae2dd48afd1f982b35db070cc11aaf931).

For conditional video training, per-description bitstreams and loss recovery, see the [video codec guide](video/README.md).

## Train on machine 152

The training source on machine 152 lives in `~/NeuralMDC/training`. Activate the existing training environment, replace the two example paths with your image folders, and choose a fresh run directory.

```bash
cd ~/NeuralMDC/training
source ~/mt-training/.venv/bin/activate

python train.py \
  --train-dir /path/to/train-images \
  --val-dir /path/to/validation-images \
  --run-dir runs/m2t-001
```

The loader scans subdirectories and converts images to RGB. It accepts JPEG, PNG, WebP, BMP, and TIFF. Only `--train-dir` is required. Supplying `--val-dir` enables end-of-epoch validation and saves the best weights.

Training uses the first visible GPU by default. Set `CUDA_VISIBLE_DEVICES` to select a GPU, use `--batch-size 1` for a smaller batch, or pass `--device cpu` for a CPU run.

## Training settings

| Option | Default | Meaning |
| --- | --- | --- |
| `--crop-size` | `384` | Side length of a random square training crop. Use a positive multiple of 16. Smaller images are padded. |
| `--batch-size` | `12` | Images per process per optimizer step. |
| `--epochs` | `100` | Total epochs, including any completed before a restart. |
| `--lr` | `1e-4` | Initial AdamW learning rate. The default 100-epoch schedule reduces it tenfold after epoch 50. |
| `--lambda-value` | `0.0035` | Weight on reconstruction error. Setting it to zero freezes the encoder and decoder. |

The training loss is `BPP + λ × 255² × MSE`. During training, BPP is estimated from the coding probabilities at randomly masked latent positions. Validation uses the model's QLDS coding order and divides the estimated bits by the original image's pixel count. It reports mean loss, estimated bits per pixel (BPP), and PSNR in dB. Run `python train.py --help` for the full option list.

## Checkpoints and restarts

| File in `--run-dir` | When it is written | How to use it |
| --- | --- | --- |
| `latest.pt` | After each completed epoch | Add `--resume` to the original command and keep the same run directory. Training restores the model, optimizer, scheduler, and step counter and starts at the next epoch. |
| `best.pt` | When validation loss reaches a new minimum | Start a fresh run with `--weights runs/m2t-001/best.pt` and a new `--run-dir`. This also works with compatible upstream image-model weights. |
| `metrics.jsonl` | One line per completed epoch | Track `epoch`, `step`, `lr`, and `train_loss`. With validation enabled, each line also includes `val_loss`, `val_bpp`, and `val_psnr_db`. |

## Train on two GPUs

From the same directory and activated environment, launch one process per GPU. This example uses four images per GPU, for a total batch of eight. Rank 0 runs validation and writes checkpoints.

```bash
CUDA_VISIBLE_DEVICES=0,1 python -m torch.distributed.run \
  --standalone --nproc-per-node=2 train.py \
  --train-dir /path/to/train-images --val-dir /path/to/validation-images \
  --batch-size 4 --run-dir runs/m2t-ddp
```

## Set up another machine

From the repository’s `training/` directory, create a Python 3.11 environment and install the pinned dependencies. Machine 152 uses PyTorch 2.5.1 and torchvision 0.20.1 with CUDA 12.4.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python train.py --help
```

## Source layout

- `train.py` runs optimization, validation, distributed training, and checkpointing.
- `data.py` loads image folders and applies training crops.
- `mt_model/codec.py` defines the codec, masking, and likelihood estimation.
- `mt_model/elic.py`, `mt_model/transformer.py`, and `mt_model/layers.py` implement the encoder, decoder, attention blocks, and shared layers.
