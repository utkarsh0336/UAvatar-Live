# FlashHead Pro inference environment (pre-resolved, hash-locked)

Python environment for `python generate_video.py --model_type pro ...` from
SoulX-FlashHead @ `8ca0f753181ec972eb6eff8455638f0878a74317`, on
**Linux x86_64, CPython 3.10, CUDA 12.8 wheels, torch 2.7.1+cu128**.
Single GPU, `FLASHHEAD_LOSSY_ACCEL=0`, `use_face_crop` off (the default).

Prepared and checked locally on 2026-12-11 (Windows + WSL Ubuntu-22.04). **It has not
been run on a Pod, and FlashHead inference has not been run with it.** No model weights
were downloaded.

| File | What it is |
|---|---|
| `requirements-inference.in` | Trimmed top-level requirements. Each line says why it is needed (upstream file:line). |
| `requirements-inference.lock.txt` | Full pin set: 97 packages with sha256 hashes and index URLs. Generated, so don't edit it by hand. |
| `overrides.txt` | **Not used by the lock.** Only needed if you install the unmodified upstream `requirements.txt` instead (see "Fallback"). |

## How the lock was generated

Run from this folder with uv 0.13.10 (Windows host; the target platform is set explicitly):

```
uv pip compile requirements-inference.in --python-platform x86_64-manylinux_2_28 --python-version 3.10 --index-url https://pypi.org/simple --extra-index-url https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match --no-build --generate-hashes --emit-index-url -o requirements-inference.lock.txt
```

- `--no-build` makes the lock wheel-only: nothing gets compiled on the Pod, and no sdist build code ran during resolution.
- torch and torchvision are pinned with the `+cu128` local version, so they can only come from the PyTorch cu128 index.
- No overrides were needed.
- The hashes cover every file of each pinned version, for all platforms. That is normal uv behaviour and it does no harm.

## How a worker should install it (recommended replacement for 3 steps in smoke_flashhead_pro.sh)

This one command replaces `install_torch`, `install_requirements`, and the `huggingface_hub<1.0` install inside `download_weights`:

```bash
export UV_HTTP_TIMEOUT=300 UV_LINK_MODE=copy   # attempt 1 died on uv's 30 s default timeout
uv pip install --python "$PY" --require-hashes --index-strategy unsafe-best-match \
  -r flashhead_env/requirements-inference.lock.txt
```

- `--index-strategy unsafe-best-match` is **required at install time too**. The lock already contains the `--index-url` and `--extra-index-url` lines, but not the strategy. With uv's default `first-index` strategy, a package that also exists on the PyTorch index (numpy, pillow, ...) is only looked up there.
- Optional flash-attn, after the lock is installed. Use the prebuilt wheel, not `pip install flash_attn==2.8.0.post2 --no-build-isolation`, which runs the sdist's setup.py and can fall back to a long CUDA compile:

```bash
FA=flash_attn-2.8.0.post2+cu12torch2.7cxx11abiTRUE-cp310-cp310-linux_x86_64.whl
curl -fL --retry 5 -o "$FA" "https://github.com/Dao-AILab/flash-attention/releases/download/v2.8.0.post2/$FA"
echo "8d7502817aacefb906a06d991b5c5777ecbc541aeefd76fb46466aaa787f0034  $FA" | sha256sum -c - \
  && uv pip install --python "$PY" --no-deps "./$FA"
```

- Step timeouts: about 4.25 GB has to be downloaded (next section). The Pod managed roughly 5.6 MB/s for the torch stack in attempt 2 (3.6 GB in 10 min 49 s). At that rate the whole lock takes about 13 minutes, so use a step timeout of at least 1800 s, or make the network faster or pre-seed a uv cache on a volume. The smoke script itself was **not** modified.

## Download size (estimate from index metadata, not a measured transfer)

Each pin was matched to the wheel a cp310 / manylinux_2_28 x86_64 installer selects. Sizes come from the PyPI JSON API; the two `+cu128` wheels were sized with a HEAD request to download.pytorch.org.

| Part | Size |
|---|---|
| **Total, 97 wheels** | **4054.8 MiB (4.25 GB)** |
| torch + nvidia-* + triton + torchvision | 3668.9 MiB |
| Everything else | ~386 MiB |
| Untrimmed upstream equivalent (142 packages) | 4421.9 MiB |
| flash-attn wheel (optional) | 244 MiB (255,921,529 B) |

The biggest wheels outside the torch stack are opencv-contrib-python (84.9 MiB, pulled in by mediapipe), imageio-ffmpeg (64.8), llvmlite (56.9), scipy (35.9) and av (34.9).

In WSL the installed venv took 7.5 GB and the uv cache another 7.5 GB, so allow about 16 GB of free disk.

## Conflicts and unavailability in upstream requirements.txt (linux x86_64, py3.10, torch 2.7.1+cu128)

Each problem below was reproduced with `uv pip compile` on 2026-12-11. The resolver reports only one blocker at a time, so each was tested in isolation.

1. **`nvidia-nccl-cu12==2.27.3`**: unsatisfiable. torch 2.7.1+cu128 requires `nvidia-nccl-cu12==2.26.2` on linux x86_64. This was the Pod failure in attempt 3, where the chain ran through `xformers==0.0.31 -> torch==2.7.1`. The 2.27.3 pin is probably meant for the commented-out `vllm==0.10.1.1`; that is not verified. **Dropped**: NCCL comes in through torch.
2. **`mediapipe==0.10.9`**: the version is not on PyPI at all, so there is no wheel and no sdist for any platform ("there is no version of mediapipe==0.10.9"). This was the Pod failure in attempt 2.
3. **`mediapipe==0.10.21`**, the last cp310 wheel that still has `mp.solutions`, requires `numpy<2`. Upstream's `opencv-python>=4.12.0.88` needs `numpy>=2` (4.12.0.88 needs `>=2,<2.3`), so the two are incompatible.
4. **Unpinned `mediapipe`** resolves to **1.3.0**, a new major version. It is untested and not chosen here.
5. **`xfuser>=0.4.3`** resolves to **0.8.0**, which **resolves cleanly but fails at import time** with torch 2.7.1. `xfuser/__init__.py` imports `model_executor/layers/usp_sdma.py:362`, which passes `tags=` to `torch.library.custom_op`; torch 2.7.1 raises `TypeError: custom_op() got an unexpected keyword argument 'tags'`. This was seen in WSL. FlashHead imports xfuser unconditionally (`flash_head_model.py:12-17`), so `generate_video.py` would crash at startup. Versions 0.7.0, 0.6.0, 0.5.0 and 0.4.5 all import OK in a fresh process. **Pinned `xfuser==0.7.0`.**
6. Not a conflict, but upstream's `gradio==5.50.0` caps pillow, so it **downgrades** the torch-installed `pillow` from 12.3.0 to 11.3.0. That is avoided here because gradio is dropped.
7. Not a resolver problem: attempt 4 (overrides `mediapipe==0.10.35` and `nvidia-nccl-cu12==2.27.3`) resolved 141 packages, then **timed out after 1200 s while downloading** on the Pod. Its log stops partway through the download list. The trimmed lock cuts the non-torch download roughly in half (about 386 MiB instead of about 752 MiB).

## Upstream requirements dropped (static import tracing)

These were checked by grepping every `import`/`from` in `generate_video.py`, `flash_head/**` (including lazy imports), and the installed xfuser 0.8.0 and yunchang 0.6.4 sources.

| Package | Evidence it is not on the Pro CLI path |
|---|---|
| gradio==5.50.0 | Only imported by `gradio_app.py:1` and `gradio_app_streaming.py:4` |
| flask | No import anywhere in the repo |
| xformers==0.0.31 | No import in the repo, xfuser or yunchang. diffusers only probes it through package metadata. |
| opencv-python, opencv-python-headless | No `cv2` import in the repo. xfuser imports cv2 only lazily, inside a guard (`pipeline_consisid.py:60`). |
| scikit-image, decord, ftfy, easydict | No import anywhere in the repo |
| tokenizers, tqdm | Not imported directly. They are still installed as transformers/diffusers dependencies and pinned in the lock. |
| nvidia-nccl-cu12==2.27.3 | See conflict 1. torch brings 2.26.2. |

Kept, with evidence (details are in `requirements-inference.in`): torch, torchvision (`utils/utils.py:6`), diffusers, transformers, accelerate (used implicitly by `from_pretrained`), xfuser (unconditional import), librosa, imageio + imageio-ffmpeg (`generate_video.py:9-10`, `:92`), pyloudnorm (`utils/utils.py:8`), loguru, mediapipe.

Added because upstream never listed them, though they are imported directly: `einops` (`flash_head_model.py:6`) and `pyyaml` (`inference.py:2`).

Out of scope and not installed:
- `vllm` (`fp8_gemm.py:12`, only with `FLASHHEAD_LOSSY_ACCEL=1`)
- LTX/Lite path (`flash_head_pipeline.py:90-99`)
- `sageattention` (optional, wrapped in try/except)

`ffmpeg` (the system binary) is still needed at runtime by `generate_video.py:101-102`. The `install_ffmpeg` step handles that.

### mediapipe caveat
`flash_head_pipeline.py:17 -> utils/facecrop.py:10 -> utils/cpu_face_handler.py:1` runs `import mediapipe as mp` at module load, so mediapipe must be importable even though face crop is off.

The lock uses **mediapipe 0.10.35**, a py3-none manylinux_2_28 wheel with no numpy cap and no jax. It imports fine, but it **has no `mp.solutions`**; this was checked both by listing the wheel and at runtime. So `use_face_crop=True` would fail at `cpu_face_handler.py:16`.

If face crop is ever needed, switch to `mediapipe==0.10.21`. That brings `numpy<2`, jax, jaxlib and `protobuf<5`. That variant was **not** compiled or tested.

## flash_attn

- **Not required.** `flash_head_model.py:18-28` wraps `import flash_attn_interface` / `import flash_attn` in try/except. When neither is present, `flash_attention()` (`:70-74`) falls back to `torch.nn.functional.scaled_dot_product_attention`. The priority order is sageattention > FA3 > FA2 > SDPA. xfuser and yunchang guard their flash_attn imports as well (`yunchang/globals.py:84-89`, `xfuser/core/fast_attention/attn_layer.py:11-14`).
- Multi-GPU USP picks `AttnType.FA` when sage is missing (`flash_head_model.py:210-214`). That path was not checked and probably needs flash_attn; this is unverified.
- **Prebuilt official wheels exist.** Release v2.8.0.post2 was published 2025-06-14. HEAD requests returned 200, and the sizes and digests below come from the GitHub API:
  - `https://github.com/Dao-AILab/flash-attention/releases/download/v2.8.0.post2/flash_attn-2.8.0.post2+cu12torch2.7cxx11abiTRUE-cp310-cp310-linux_x86_64.whl`: 255,921,529 B, sha256 `8d7502817aacefb906a06d991b5c5777ecbc541aeefd76fb46466aaa787f0034`
  - `...cxx11abiFALSE-cp310-cp310-linux_x86_64.whl`: 255,921,741 B, sha256 `59db0757e47a2f932c1aa17600f6fcbd6d25d629252e6b578f23d20b098d9d63`
- **Use the `cxx11abiTRUE` wheel.** The locked torch reports `torch._C._GLIBCXX_USE_CXX11_ABI == True` (checked in WSL). In WSL the TRUE wheel installed with `--no-deps` in 16 s, passed `uv pip check`, and `flash_attn_func` ran on an RTX 3050 (sm_86) with output matching SDPA. The target Pod GPU was not tested.
- The upstream pip-on-sdist route was never tried. Its setup.py tries to download this same wheel and compiles if that fails.

## What was actually verified (2026-12-11)

- `uv pip compile` of the `.in` succeeded: 97 packages, no overrides.
- `uv pip compile` of the unmodified upstream file reproduced conflicts 1–4. Upstream plus `overrides.txt` compiled (142 packages).
- WSL Ubuntu-22.04 with glibc 2.35, using a throwaway uv-managed CPython 3.10.18 venv under `/tmp/fhenv`:
  - `uv pip install --require-hashes --index-strategy unsafe-best-match -r requirements-inference.lock.txt` installed all 97 packages. With a cold cache this took 381 s (about 10.8 MB/s).
  - `uv pip check` passed, and `--dry-run` against the installed venv reported "Would make no changes".
  - Every third-party import used on the CLI path succeeded in a fresh process, including the exact xfuser, yunchang, diffusers and transformers symbols.
  - `import mediapipe` worked, the imageio h264 mp4 writer worked (same call as `generate_video.py:92`), and torch CUDA SDPA ran on the RTX 3050.
- **Not verified**:
  - Importing or running FlashHead's own code. The upstream clone was deliberately never executed.
  - Model loading and inference, the target Pod GPU and driver, and Hopper/Blackwell kernels.
  - Multi-GPU USP.
  - Real download time on a Pod.
  - mediapipe's native graph runtime beyond import.
