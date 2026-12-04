# Loss-resilient video codec

Train the temporal masked transformer, encode an ordered sequence into independently deliverable descriptions, and reconstruct video when some descriptions or their final entropy blocks are missing. The image model supplies the intra-frame codec. The video model conditions each predictive frame on the preceding frame.

Run the commands below from `training/` in a Python 3.11 environment. On machine 152, use `cd ~/NeuralMDC/training` and `source ~/mt-training/.venv/bin/activate`.

```bash
python -m pip install -r video/requirements.txt
python -m unittest video.test_descriptions
```

## Train the video stage

Start with a trained [image checkpoint](../README.md) containing the ELIC transforms and the image entropy model. Use the standard Vimeo-90K septuplet layout with seven frames (`im1.png` through `im7.png`) per sequence and one sequence directory per line in each split file.

```bash
python -m video.train \
  --image-weights runs/image/best.pt \
  --sequences /data/vimeo_septuplet/sequences \
  --train-list /data/vimeo_septuplet/sep_trainlist.txt \
  --val-list /data/vimeo_septuplet/sep_testlist.txt \
  --run-dir runs/video
```

Each septuplet yields three five-frame windows. A shared random crop keeps the frames aligned. For each of the four adjacent pairs, the transformer sees the previous quantized latent and a randomly masked current latent. It estimates the coding probabilities at the hidden positions. The upstream fine-tuning stage freezes the image analysis and synthesis transforms. Its loss sums the estimated BPP and `lambda × 255² × MSE` for the four targets. The reconstruction term is constant with respect to the temporal transformer's parameters in this frozen stage.

`--batch-size` counts five-frame windows per process and defaults to 12, the upstream batch. One 256 × 256 batch of 12 peaks near 9 GiB on the GPU. Validation uses the first 1,000 listed sequences, as upstream does. Set `--val-limit N` to change the count, or `--val-limit 0` to use the whole list.

By default the temporal transformer starts from random weights. Supply `--temporal-weights PATH` to initialize it from an upstream v2 or release video checkpoint. For a restart, use the same data and run directory with `--resume`, omitting both initialization flags. `latest.pt` restores the last completed epoch, the weights and AdamW. The learning-rate schedule follows the current `--lr` and `--epochs`, so a restart can extend training: the rate drops tenfold once half of the new total has completed. With `--val-list`, `best.pt` contains the model with the lowest validation loss. The image and video entry points each support their corresponding upstream DataParallel checkpoint keys.

To train on two GPUs, launch one process per GPU. This example keeps the upstream total of 12 windows per step. Each process validates its own share of the windows, and rank 0 writes the checkpoints.

```bash
CUDA_VISIBLE_DEVICES=0,1 python -m torch.distributed.run --standalone --nproc-per-node=2 \
  -m video.train --batch-size 6 \
  --image-weights runs/image/best.pt \
  --sequences /data/vimeo_septuplet/sequences \
  --train-list /data/vimeo_septuplet/sep_trainlist.txt \
  --val-list /data/vimeo_septuplet/sep_testlist.txt \
  --run-dir runs/video-ddp
```

## Encode and decode

Provide a folder of consecutively numbered, equally sized RGB frames. Set the paths below to your image and video checkpoints; the source release ships without pretrained weights. Use the same model weights, device backend and numerical environment for encoding and decoding.

```bash
IMAGE=runs/image/best.pt
VIDEO=runs/video/best.pt

python -m video.codec encode --frames /path/to/clip --out runs/encoded \
  --image-weights "$IMAGE" --video-weights "$VIDEO" --streams 4 --gop 32

python -m video.codec decode --input runs/encoded --out runs/full \
  --image-weights "$IMAGE" --video-weights "$VIDEO"

python -m video.codec decode --input runs/encoded --out runs/two-of-four \
  --image-weights "$IMAGE" --video-weights "$VIDEO" --drop 1 3
```

The decoder reads the manifest, received entropy words and checkpoints. It writes numbered RGB PNGs at the original resolution. `--drop` uses zero-based description IDs. Add `--keep-steps 2:3` to receive only the first three nonempty entropy blocks of description 2. An absent description file is also treated as lost. A missing intermediate entropy block makes the rest of that description unusable for the frame.

- **Stream layout.** The default `--split random --seed 0` reproduces the upstream seeded permutation and unequal token counts proportional to `1, 3, …, 2M−1` for `M` descriptions, with the rounding remainder in the last stream. `--split interleave` distributes raster positions round-robin. The simulator and project-page animations also discuss the paper's broader multi-branch pyramid design. These commands implement the two concrete layouts verified in the source snapshot. [Paper, Section IV](https://arxiv.org/html/2608.22891v1#S4)
- **Independent entropy coding.** Each description has its own QLDS-ordered range-coded blocks. A P-frame description uses only its matching previous-frame description as entropy context. The release container stores a JSON manifest and one NPZ per frame and description. Names inside each NPZ identify coding steps, including when some steps are empty. The containers add overhead beyond the raw entropy words.
- **Loss recovery.** The masked transformer estimates missing symbols using the observed current latent and, for P-frames, the previous reconstruction. Received symbols are retained. Once a reference description is incomplete, its dependent P-frame stream is skipped until the next intra refresh. Other streams keep decoding.

## Source and verification

The model and training stage are ports of `net/mit_video_v2.py`, `train_cond_transformer.py` and `data/vimeo_datasets.py`. The description split, per-stream coding and loss recovery come from `infer_loss_aaai25.py`. The CLI and on-disk container are new to this release. [Upstream source snapshot d27ee89](https://github.com/xinyuesherry/mt/tree/d27ee89ae2dd48afd1f982b35db070cc11aaf931)

On machine 152, fixed-weight comparisons checked four adjacent-frame reconstructions and likelihoods against upstream, exact I/P entropy words for nonzero test symbols, and exact recovered latent tokens after a description loss. Command-line tests covered a training update and resume, seven-frame encode/decode, two dropped descriptions, a partial stream and a burst loss followed by intra refresh. These checks used test weights. Paper-quality rate–distortion results require trained checkpoints and benchmark runs.
