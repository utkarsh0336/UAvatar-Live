# UAvatar Education: Nancy teaches Class 10 maths at a chalkboard

Code for the education prototype (live page: a private claude.ai artifact). Nancy explains quadratic
equations, turns to a full chalkboard, writes each line by hand, turns back and speaks lip-synced; students
can interrupt by voice or text and the lesson resumes at the same line.

**Not in this repo (private, kept in `UAvatar-private`):** Nancy's portrait, all rendered video, audio and
images, the motion-dataset clips, model weights and cloud upload tokens (see `.gitignore`). Scripts still
use the absolute paths of the GPU PC (`C:\Users\USER\Documents\UAvatar-private\edu-gpu`, WSL
`/mnt/c/...`); make them configurable before running elsewhere.

| Folder | Contents |
|---|---|
| `scripts/` | scene building, pose sequences, Kokoro TTS, Ditto renders, benchmarks, chalk compositor |
| `pod/` | scripts that run on RunPod A40 pods (Wan2.1-Fun-14B-Control, VideoX-Fun commit `2f62475`) |
| `web/` | classroom page templates and build scripts (`template_chalk2.html` + `build_page_chalk2.mjs` = current version) |
| `handoff/` | the original handoff brief, first page version and motion-extraction code |
| `data/` | lesson text, plans, manifests and pose keypoints needed to rebuild |
| `results/` | measurements (Ditto benchmarks, render logs, lip-sync proxy, cloud runs) |

---


Everything here is reproducible from `scripts/` (run inside WSL `Ubuntu-22.04`, user `nancy`).

## Pipeline

| Step | Script | Output |
|---|---|---|
| Matte Nancy's approved portrait, put her in a classroom next to an empty whiteboard | `scripts/make_scene.py` (rembg + BiRefNet-portrait, pymatting) | `build/scene/scene_full.png`, `nancy_src.png` (800×900 Ditto source), `layout.json` |
| Lesson voice, 29 lines + 3 short phrases | `scripts/tts_lesson.py` (kokoro-onnx, `af_heart`, CPU) | `build/tts/*.wav`, `manifest.json` |
| Job list + board timing (head turn toward board on writing/pointing lines) | `scripts/make_jobs.py` | `build/jobs_all.json`, `build/timing.json` |
| Render every clip with Ditto (offline TensorRT) | `scripts/render_ditto.py` via `run_render.sh` | `~/edu-render/raw/*.mp4` (Linux FS) |
| Crop to the changed region, encode for the web, measure lip-sync / A-V / jumps | `scripts/finalize.py` | `build/web/media/*.mp4`, `scene.jpg`, `results/media_metrics.json` |
| Build the page | `web-src/build_page.mjs` (node) | `build/web/index.html` |
| One-shot | `scripts/pipeline_all.sh` | all of the above except finalize/page |

Benchmarks: `scripts/bench_ditto.py` + `run_bench.sh` (VRAM sampled with nvidia-smi every 200 ms), results in `results/bench/`.

## Environments

- `~/edu-tts/venv` (new): kokoro-onnx 0.6.1, rembg 2.0.69, onnxruntime 1.23 (CPU). BiRefNet weights cached in `~/.u2net/`.
- Kokoro model files reused from `C:\Users\USER\.cache\uavatar-live\models\kokoro\` (Sales Nancy's copy, not modified).
- Ditto: existing `~/uavatar-ditto-trt` (unchanged).

## Licences of what this build uses

| Component | Code | Weights | Commercial |
|---|---|---|---|
| Ditto | Apache-2.0 | Ditto weights Apache-2.0; **bundled InsightFace detection/landmark weights: non-commercial research only** | Must replace InsightFace parts before launch |
| Kokoro-82M via kokoro-onnx | MIT | Apache-2.0 | Yes (see repo `docs/LICENSING_LIVE_VIDEO.md` for the training-data note) |
| rembg / BiRefNet-portrait | MIT / MIT | MIT | Yes |
| pymatting | MIT | n/a | Yes |
| Motion data (`motion.json`) | own OpenCV code | from the 104 APPROVED clips only | Yes, per your permission |

## Results (2026-12-16, Unreal Editor closed)

| Measure | Value | Status |
|---|---|---|
| Free VRAM before any model | 6,880 MiB (3,930 MiB with Unreal open, 78–80 % busy) | measured |
| Ditto online, fed at live speed, 760 px | 8.59 fps, first frame 1.30 s, 3.1× real time, +2,635 MiB | measured |
| Ditto offline pre-render | 10.17 fps; full lesson (34 clips, 200 s) in 563 s, VRAM peak 3,843 MiB total | measured |
| Kokoro TTS on CPU | 172 s audio in 36 s | measured |
| Lip-sync proxy (lip contrast vs audio level) | 27/32 clips within ±40 ms, median +40 ms | measured |
| Browser playback (preview, Chrome engine) | 25 fps video, 60 fps page, A/V median 15 ms | measured |
| Answer latency in claude.ai | page measures it live (Status tab) | not measured by me |
| Live lip-synced answers | not feasible: needs 25 fps, Ditto gives ~9 | measured limit |
| Pose-driven body renderer | not run; see survey notes in the final report | not measured |

Links: artifact https://claude.ai/artifact/Cj7iBpoj5MsfyJauV5vDHv · local preview `http://localhost:8781/preview.html`
(start it with `python -m http.server 8781 --bind 127.0.0.1 --directory build/web`; port 8765 is taken by another app).

Known artefacts: faint grey fringe on outer hair strands (chair behind the hair in the source photo); answer voice differs from the lesson voice (artifact cannot run Kokoro).

## Chalkboard version (2026-12-17): Nancy writes by hand

| Step | Script | Notes |
|---|---|---|
| Start frame + pose sequences (6 rows, 2 pointing; head-led smooth turn) | `scripts/make_control.py`, `scripts/make_controls_rows.py` | motion from approved clip 006_12 |
| Cloud generation | `build/animate/pod/predict_batch.py`, `run_batch.sh`, `bootstrap.sh` | Wan2.1-Fun-V1.1-14B-Control (Apache-2.0), RunPod A40, `model_full_load_and_qfloat8` (cpu offload OOMs at 50 GB RAM) |
| Lesson plan, audio splits, Ditto jobs | `scripts/build_lesson_plan.py` | |
| Talking parts in the new scene | `scripts/run_render_chalk.sh` | Ditto, source `build/animate/start.png` |
| Compose 34 clips (chalk under the hand, model chalk erased) | `scripts/compose_chalk.py` via `run_compose.sh` | DWPose hand tips + u2net_human_seg masks |
| Page | `web-src/make_template_chalk.py`, `web-src/build_page_chalk.mjs` | output `build/chalk/web/` |

Measured: 21.3–21.9 min per 5-s clip on an A40 (VRAM 36.9 GB); cloud cost ≈ $2.05 for 8 clips + ≈ $0.58 test.
Known: chalk looks oversized in her hand; on some turn-backs her hand passes in front of her face; 832×480 resolution.
