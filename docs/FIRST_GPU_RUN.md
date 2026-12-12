# First GPU Run: FlashHead Pro Fixed-Audio Smoke Test

Status: **local preparation complete. Awaiting the user's explicit approval. Nothing has been created, started, uploaded or run.**
- The shared RunPod balance does not authorize spending.
- The existing Pod and network volumes belong to the user's **other avatar project** and are out of scope. Do not use, modify, stop or terminate them, and do not run commands in them.

## 1. What the test is (and is not)
**Label:** *Fixed-audio smoke test: FlashHead Pro, lossy acceleration off.*

**Purpose:**
1. Verify that FlashHead Pro installs and runs on an RTX 5090 with its pinned stack.
2. Render the consented face with the frozen `A02-en-long` clip, so you can inspect face quality and lip-sync.
3. Collect initial generation timings.

**Not measured:** live-conversation latency (T1), interruption (T2), browser delivery, A/V sync in transport, or **warm-model latency**.

**Inputs and settings:**
- One consented photo and one frozen WAV, rendered twice with seed 42, `--audio_encode_mode stream`, face crop off, and `FLASHHEAD_LOSSY_ACCEL=0`.
- Only `Model_Pro/`, `VAE_Wan/` and `wav2vec2-base-960h` are downloaded, at pinned revisions. A licence guard aborts the run if Lite or LTX files appear.
- Licence: internal evaluation is supported; production use is not cleared ([MODEL_SCREENING.md §3.1](MODEL_SCREENING.md#31-soulx-flashhead-soul-ai-lab--re-verified-in-prompt-03)).

**Run labels** (both generations start a **new Python process** that reloads the model):

| Label | Meaning |
|---|---|
| `run1_new_process_first` | First model load after download. Chunk 0 includes in-process warm-up |
| `run2_new_process_repeat_cached_files` | Repeat in a new process. The model files are likely in the OS page cache, but **the model is reloaded**. This is *not* a warm-model measurement |

Within each run, FlashHead's own log line per chunk is recorded as `first_chunk_in_process` or `later_chunks_in_process`. These numbers are **upstream-reported**, not measured by our clock. Step durations (install, download, each generation as a whole) are measured by our step timer.

## 2. Pod configuration (verify everything again immediately before launch)
| Item | Value | Source |
|---|---|---|
| GPU | 1× NVIDIA GeForce RTX 5090 (32 GB), **Secure**, on-demand | Catalog read 2026-12-11: $1.39/h, Secure stock MEDIUM, Community NONE |
| Template / image | Official **Runpod Pytorch 2.8.0** (`runpod-torch-v280`) → `runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404` | RunPod's official template guide. The earlier `…ubuntu2204` tag is **dropped**, because JupyterLab support is documented only for this template |
| Ports | `8888/http` (JupyterLab), `22/tcp` | Template defaults |
| JupyterLab | Starts **only if `JUPYTER_PASSWORD` is set**; the password becomes the login token. A console deploy sets it automatically | RunPod guide: the `/start.sh` gate was live-verified on 2026-08-25. **Not verified by us** |
| Disk | Container disk 30 GB, plus a **Pod volume** of 50 GB at `/workspace`. **No network volume.** The Pod volume is deleted when the Pod is terminated | Template mounts `/workspace`, Jupyter's root folder |
| CUDA floor | 12.8 | Blackwell requirement |
| Python | System Python is 3.12 and PEP-668 managed. The script builds its own **3.10 venv with `uv`** and leaves system Python untouched | RunPod guide (`uv` preinstalled) |

**Charges** (RunPod pricing docs, read 2026-12-11):
- Compute and disk are billed per second.
- Container and Pod-volume disk cost **$0.10/GB/month** while running. 80 GB is about **$0.011/h**.
- **No ingress or egress fees.**
- Deploying requires a balance covering at least one hour.
- **Before launch:** re-read the RTX 5090 Secure rate and stock, and confirm the console shows the same price and disk settings. If the rate is higher than $1.39/h or stock is NONE, stop and ask.

## 3. Time, cost and the cutoff schedule
**Proposed limits (not authorized):** 105 min and **$3.00 total incremental charges** for this test Pod.
- 105 min × ($1.39 + $0.011)/h = **$2.45**, under the $3.00 limit.
- Planned termination at T+85 costs about **$2.00**.
- The typical estimate is 45–60 min, about **$1.05–$1.40**.

**T0** is the moment the Pod is created, when billing starts. All deadlines below count from T0:

| Time | Gate | Who |
|---|---|---|
| T+0 → T+15 | Pod running. Open JupyterLab and upload the 5 files (§4). I verify their hashes and start the script with `CUTOFF_EPOCH = T0 + 70 min` | **You** (upload); me (verify, start) |
| **T+15** | **Transfer gate:** if the inputs are not on the Pod and verified, **terminate now** (about $0.35 spent) | Me, or you if my tools are unavailable |
| T+15 → T+70 | Script runs unattended; I poll its log | Me |
| **T+50** | **Setup gate:** if `download_weights` has not finished, stop the run: `touch /workspace/uav/STOP`, then kill the running step's process. The script then collects what exists | Me |
| **T+70** | **Work cutoff, enforced in the script:** no new step starts and any running step is killed. `run1` needs ≥ 8 min left to start and `run2` ≥ 6 min, otherwise the step is skipped. Collection keeps a 3-min reserve | Script |
| T+73 → T+83 | Download the archive and its `.sha256` in JupyterLab. I verify the hash locally | **You** (download); me (verify) |
| **T+85** | **Planned termination deadline, even if archive retrieval failed.** Termination needs the user's separate approval at run time | You approve; you or I terminate |
| **T+105** | **Hard backstop** (the 105-min limit). The 20-min gap after T+85 is for confirmation and recovery only. Both clocks start at Pod creation | You |

**Failure path (shutting down takes priority over saving results):**
1. **Upload blocked** (JupyterLab 502 or blank, upload fails): don't troubleshoot past T+15. Terminate, then re-plan. The SSH fallback needs an account change and is out of scope.
2. **Setup failure or flash-attn over 20 min:** the script collects logs and exits with code 1. Go straight to download, then terminate.
3. **Download blocked or you are unavailable at T+73–T+85:** I copy the **text artefacts only** through RunPod `exec-pod` (`summary.txt`, `run_info.json`, `events.jsonl`, `skipped.jsonl`, log tails, `.sha256`). Each call is capped at 1 MiB, and they are saved to `benchmark/runs/fh-pro-smoke-01/text_fallback/`. **Then I terminate at T+85 anyway.** The videos are lost, and a rerun needs new approval.
4. **My session or RunPod tools are unavailable:** you terminate in the console (Pods → the test Pod → Terminate) and confirm it no longer appears.
5. **Anything at or after T+85:** terminate first and investigate later.

**When you must be available:**
- **T0–T+15** (JupyterLab login and uploads; and the Pod deploy, if you choose to do it yourself, §6).
- **About T+70–T+85** (archive download).
- **Reachable throughout** as the backup for termination.

I can do the rest: verify hashes, start and poll the script, the gates, the text fallback, and termination with read-back. **Termination by me requires your authorization in the approval.**

## 4. File transfer (JupyterLab browser upload and download)
**Status:**
- RunPod docs say that **all official RunPod PyTorch templates have JupyterLab pre-configured** (Connect → HTTP Services → Jupyter Lab, port 8888). Their guide adds that it starts only when `JUPYTER_PASSWORD` is set.
- RunPod's transfer guide documents drag-and-drop or menu upload in Jupyter.
- **Download** uses JupyterLab's standard file-browser *Download* action. RunPod docs do not describe it specifically.
- **None of this has been verified by us** on an RTX 5090 Pod.

**Upload: 5 files, to `/workspace/uav/` in JupyterLab.** Create the folders `uav` and `uav/inputs` in the file browser.

| File | Destination | Private? |
|---|---|---|
| `uav_tools.zip` (code only) | `/workspace/uav/` | No |
| `reference.png` or `reference.jpg` (your photo, neutral file name) | `/workspace/uav/inputs/` | **Yes** |
| `A02-en-long.wav` | `/workspace/uav/inputs/` | **Yes** |
| `asset_manifest.json` (hash, size, consent reference) | `/workspace/uav/inputs/` | **Yes** |
| `audio_manifest.json` (hash, size, format) | `/workspace/uav/inputs/` | **Yes** |

Both manifests are produced locally (§5).

The total upload is a few MB, which is well inside the proxy's 100-s request limit.

**Download:** `/workspace/uav/results/fh-pro-smoke-01.tar.gz` and `fh-pro-smoke-01.tar.gz.sha256` → local `benchmark/runs/fh-pro-smoke-01/` (git-ignored). The archive is expected to be a few MB: two ~25 s 512×512 MP4s plus text.

**Verify and unpack locally:**
```
python -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" benchmark/runs/fh-pro-smoke-01/fh-pro-smoke-01.tar.gz
type benchmark\runs\fh-pro-smoke-01\fh-pro-smoke-01.tar.gz.sha256
tar -xzf benchmark/runs/fh-pro-smoke-01/fh-pro-smoke-01.tar.gz -C benchmark/runs/fh-pro-smoke-01
```
- The archive contains the **videos and private manifests**. It stays under `benchmark/runs/`, which Git ignores along with `*.mp4`, `*.wav`, `*.png`, `*.jpg`, `*.tar.gz` and `*.zip`.
- `git check-ignore` confirmed this for each kind of file.

**SSH alternative (not prepared):**
- It needs an SSH public key, either registered in your RunPod account settings (an account change) or passed as `PUBLIC_KEY` at deploy.
- Transfer would then use `scp -P <port> -i <key> <file> root@<ip>:/workspace/uav/inputs/` and the reverse direction for the archive, using the Pod's public TCP port.
- It is out of scope for this step; use it only if you choose it later.

## 5. Your recording and photo (local, private)
**Exact text to record (`A02-en-long`, from `benchmark/corpus.json`):**

> Before we begin, let me briefly explain how this works. You can ask me about your account, a product, or anything you'd like to plan. If I'm moving too quickly, just stop me and I'll pause. My goal is to give you a clear, practical answer, and then check whether it actually helped.

- **How to speak:** naturally, at a normal conversational pace and volume. Do not exaggerate articulation, over-enunciate, or slow down for the avatar.
- **Recording:** a quiet room with no music, about 15–25 s.

**Storage:** keep private files **outside the repo**, for example in `C:\Users\USER\Documents\UAvatar-private\fh-pro-smoke-01\`.

**Convert the recording** (FFmpeg 9.1 is installed locally; the command was tested on a synthetic tone):
```
ffmpeg -i "<your recording>" -map 0:a:0 -ac 1 -ar 16000 -c:a pcm_s16le -map_metadata -1 -fflags +bitexact "C:\Users\USER\Documents\UAvatar-private\fh-pro-smoke-01\A02-en-long.wav"
```
This produces mono 16-bit PCM WAV at 16 kHz with metadata stripped (no device or location tags).

**Photo:**
- Copy it to the same folder as `reference.png` or `reference.jpg`, so the file name reveals nothing.
- Front-facing, well lit, face centred and filling much of the frame, near-square, at least 512 px on the shorter side.

**Validation and manifests** (I run these once you give the paths and consent reference; only format facts and hashes are printed):
```
python benchmark/bench.py check-inputs --audio <wav> --image <photo>
python benchmark/bench.py manifest --kind audio --corpus benchmark/corpus.json --entry A02-en-long=<wav> --source-note "<human recording | TTS + version>" --out <private folder>/audio_manifest.json
python benchmark/bench.py manifest --kind avatar_asset --entry reference_image=<photo> --consent-ref <your reference> --out <private folder>/asset_manifest.json
python benchmark/bench.py verify-manifest <private folder>/audio_manifest.json --files-dir <private folder>
python benchmark/bench.py verify-manifest <private folder>/asset_manifest.json --files-dir <private folder>
python benchmark/pod/make_bundle.py --out <private folder>/uav_tools.zip
```

The checker accepts only this format: WAV that is mono, 16-bit, 16 kHz and 5–60 s long; a photo that is a PNG or JPEG (by file signature). It warns if the photo is under 512 px or not near-square, and that JPEG orientation is not checked. Software does not check consent.

## 6. Execution outline (only after approval)
1. **Before launch:** re-read the RTX 5090 Secure price and stock. Confirm the other project's resources stay untouched.
2. **Deploy the Pod** with the §2 settings. Two options:
   - **Chosen: option A.** You deploy it from the console with template `runpod-torch-v280`, set the Jupyter password there, and give me the Pod ID. The credential never passes through this chat. Console settings are in §9.
   - Either way, I read the Pod back and record T0.
3. **You** upload the §4 files. I unpack and verify with `exec-pod`: `python3 -m zipfile -e /workspace/uav/uav_tools.zip /workspace/uav/tools`, then the two `verify-manifest` commands.
4. **I start the script detached:**
   ```
   sh -c "cd /workspace/uav && RUN_ID=fh-pro-smoke-01 INPUT_IMAGE=<reference.png> INPUT_AUDIO=A02-en-long.wav CUTOFF_EPOCH=<T0+4200> nohup bash tools/pod/smoke_flashhead_pro.sh > run.log 2>&1 &"
   ```
   Then I poll `run.log` and apply the §3 gates.
5. **Download and verify** (§4), **terminate**, re-read the Pod list, and record the times and estimated cost. Record the provider-reported charge in [BUDGET.md](BUDGET.md) once billing shows it.

## 7. What is saved in the archive
- `videos/run1_new_process_first.mp4`, `videos/run2_new_process_repeat_cached_files.mp4`, `video_sha256.txt`
- `run_info.json` (test label and run meanings), `summary.txt` / `summary.json` (step durations and upstream-reported chunk timings by process), `events.jsonl`, `gpu.csv` (VRAM and utilisation every 0.5 s), `skipped.jsonl` (if the cutoff hit)
- `logs/<step>.log` for every step
- `pip_freeze.txt`, `flashhead_commit.txt`, `hf_revisions.json`, and copies of both **private** manifests

## 8. Local verification done for this plan
- **Unit tests:** 55 CPU tests pass, including input checks, bundle contents and reproducibility, the step timer, timeouts, and FlashHead log parsing.
- **Worker script, synthetic dry run in local WSL Ubuntu 22.04** (stubs for uv, git, nvidia-smi and the model; no GPU, network or provider):
  - The full path ran every step, then packed both videos into the archive with hashes.
  - A tight cutoff refused to start `run1` and exited with code 3, after collecting.
  - A failed step collected and exited with code 1.
- **Still unverified until the paid run:** the real installs, flash-attn wheel availability, JupyterLab behaviour, GPU compatibility, output quality, and every timing figure.

## 9. Option A: console settings (read-only checks of 2026-12-11)
**Live reads:**
- **GPU (`get-gpu-type`):** RTX 5090 Secure costs **$1.39/h**. Stock is **MEDIUM** overall, but **LOW** in each listed data centre (EU-CZ-1, EU-RO-1, EUR-IS-1, EUR-IS-2, EUR-NO-1). CUDA 13.2 is available.
- **Template (`get-template runpod-torch-v280`):**
  - "Runpod Pytorch 2.8.0", image `runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404`;
  - container disk 30 GB, persistent volume 50 GB at `/workspace`;
  - ports `8888/http` and `22/tcp`; `startJupyter: true`;
  - allowed CUDA 12.8–13.4.

**Expected incremental cost** at $1.39/h plus 80 GB of disk at $0.10/GB/month (≈$0.011/h), with no transfer fees:

| Billed duration | Cost |
|---|---|
| 45 min | $1.05 |
| 60 min | $1.40 |
| **T+85** | **$1.98** |
| **T+105** backstop | **$2.45** |

All are under the $3.00 limit.

**Console steps** (Pods → Deploy):
1. **Cloud:** Secure Cloud. **Pricing:** On-Demand (not Spot or interruptible).
2. **GPU:** RTX 5090, count **1**. If there's a CUDA filter, 12.8 or higher. Data centre: any with stock.
3. **Template:** **Runpod Pytorch 2.8.0** (`runpod-torch-v280`).
4. **Edit template / overrides:**
   - Container disk **30 GB**.
   - Volume disk **50 GB** at `/workspace`. This is a **Pod volume**, deleted with the Pod.
   - Ports **8888/http** and **22/tcp**.
   - Set **`JUPYTER_PASSWORD`** to a value you choose, and don't share it here.
5. **Network volume:** **none**. Do not select any existing volume; they belong to the other project.
6. **Pod name:** `uavatar-live-fh-smoke-01`.
7. **Before clicking Deploy:** the summary must show **$1.39/h** for the GPU and **1× RTX 5090**. If it shows a higher price, stop.
8. **After deploy:** note the creation time (T0) and send me the Pod ID.

## 10. Pins, precision and image preprocessing (verified 2026-12-11, read-only)
**Pins** (enforced in `smoke_flashhead_pro.sh`; the clone step fails if `HEAD` differs):

| What | Value | Source |
|---|---|---|
| FlashHead code | `8ca0f753181ec972eb6eff8455638f0878a74317` | `git ls-remote` of the official GitHub repo: `HEAD` = `main` |
| FlashHead weights | `Soul-AILab/SoulX-FlashHead-1_3B@74d81686a7bd750b276ec1ade295bc4077c5868a` (lastModified 2026-11-19) | HF model API. Files downloaded: `Model_Pro/` (6.03 GB), `VAE_Wan/` (0.51 GB), `config.json`, `model_index.json` |
| wav2vec2 | `facebook/wav2vec2-base-960h@22aad52d435eb6dbaf354bdad9b0da84ce7d6156` | HF model API |

**Precision: bf16** (from the source at the pinned commit):
- `generate_video.py` → `flash_head/inference.py` constructs `FlashHeadPipeline(...)` without `param_dtype`.
- The pipeline's default is `param_dtype=torch.bfloat16` (`flash_head_pipeline.py:67`).
- With `FLASHHEAD_LOSSY_ACCEL=0`, the FP8 GEMM (vLLM), FP16 VAE accumulation and fused bf16 RoPE paths are off.
- The worker's `precision_evidence` step records these source lines, the accel flag, the torch/CUDA versions, the GPU name and `torch.cuda.is_bf16_supported()` into the archive. Runtime tensor dtypes are not instrumented.

**Image preprocessing** (`flash_head/utils/utils.py:184 resize_and_centercrop`):
- The image is scaled by `max(512/h, 512/w)` (bilinear), then **centre-cropped** to 512×512. There is no padding and no aspect distortion.
- Face crop (`--use_face_crop`) is off. When enabled, upstream's helper crops a square of **2.0× the detected face width** (suggested 1.5–3.0), with 55% above the face centre.
- For `presenter.png` (1672×941), the model sees original columns ~366–1307 at full height, which equals a centred 941 px square. That is about 3.4× the face width.

**Image candidates** (private, in `…/fh-pro-smoke-01/image_candidates/`):
- **A:** `presenter.png` unchanged.
- **B:** `presenter_square_760.png`, a derived 760×760 crop at (457, 0). It keeps the full head and the shoulders and is about 2.7× the face width.
- The asset manifest stays on A until the user chooses.
