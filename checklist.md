# Checklist

Start of every session, on both devices: [worklog/START-HERE.md](worklog/START-HERE.md). The module Avatar Trainer has its own status: [docs/avatar-trainer/STATUS.md](docs/avatar-trainer/STATUS.md).

## A call as if a person sat there (local branch `real-call`, 30 December 2026; [REAL_CALL.md](docs/REAL_CALL.md))
- [x] Film of the whole call before the change, and a tool that films it again.
- [x] Round 1: listening and thinking face, pauses, "stop", mood, small talk, room sound, less waiting.
- [ ] Round 2: the owner chooses a voice for Jarvis and one for Nancy on the page without names; then it goes into the call.
- [x] Round 3, what works without a rented GPU: colours, sharpness, teeth and folds of the live picture; shot list and draft consent form.
- [ ] One call with the real live face (the owner's written yes for exactly this call).
- [ ] The owner: "real lag raha hai, live karo". Before that nothing goes to GitHub, the server or the website.
- [ ] Before the site is built for the server: take `nancy-face.bin` out, unless the owner has said yes for the live site (her picture is made by AI: no consent form is needed, word of 2 January 2027).

## Phase 3 — FlashTalk-14B live renderer (owner choice 2026-12-22: most realistic)
- [x] Sync latest main in a clean worktree; merge the desktop's uncommitted work on a branch; all offline suites pass.
- [x] Research: InfiniteTalk is not real-time; SoulX-FlashTalk-14B is its streaming distillation (8xH800-class for real time).
- [x] Add `--engine flashtalk` to the existing worker (same wire protocol; backend/browser unchanged) with multi-GPU lockstep.
- [x] CPU tests with a fake model: chunking, BGR order, shorter-chunk validation, 2-rank lockstep, smoke harness → MP4.
- [x] Pin code/weights/licences (code `2ba2e1e`, weights `f3fda64` apache-2.0 54.5 GB, wav2vec `3991242` MIT).
- [x] Prepare the approved Nancy still (hash-matched) as a 416x720 crop and the frozen 5.44 s UCXO WAV (private scratch, not committed).
- [x] Owner approval for Run A (1 GPU, ≤50 min, $5 cap) — 2026-12-22; spent ≈ $3.01, pods deleted (404).
- [x] Run A render: identity kept, gestures present, lip lag 0 (crude); 3.96 s/step on 1 GPU.
- [ ] Owner watches the Run A clip with sound and accepts the look.
- [x] Owner approval for Run B (8 GPU, ≤25 min, $15) — spent ≈ $10.17, pod deleted (404).
- [x] Run B: 33-frame step p95 0.829 s < 1.12 s (real-time); 17-frame chunks not real-time; first frame ≈ 1.6–2.0 s est.
- [x] Connect to the call in code: `LIVE_GPU_RENDERER=flashtalk` + `LIVE_GPU_GPU_COUNT=8`, torchrun boot, pinned setup, bundle builder; 48 gpu-manager checks pass.
- [ ] Run C (owner approval): one 8-GPU live call through gpu_manager — Phase 3 live acceptance (latency, interruption, lip sync, cleanup).

## Nancy Sales — live-call engineering checkpoint
- [x] Add guarded renderer/voice turn cancellation, avatar status labels and local QA metrics.
- [ ] Verify real mic, lip timing, response latency and interruption on an approved Phase 3 test.

## Nancy Sales — Phase 2 offline checkpoint
- [x] Verify the local source-tagged product replies, price objections and refusal cases.
- [x] Fit and score offline candidates; do not ship weights that failed their gates.
- [ ] Validate Sales speaking style and motion on separate role-play takes.
- [ ] Run real-mic live video acceptance separately in Phase 3.

Mark items only when actually completed, with evidence in [docs/STATUS.md](docs/STATUS.md).

## New first page, Sofia's new picture, custom module preview (2026-12-25)
- [x] Replace the page for name and code by the new first page; ask for the code only where a server requires one.
- [x] Sofia: 215 recorded lines, no repeating, new hair, jaw edge, skin and room; no visible change from the still picture to the live face.
- [x] More avatars in scrollable cards (Noa, Eitan, Riya, Daniel, Meera, Kabir), marked "In the making" or "Planned".
- [x] "Create your own avatar": all pages of the custom module as a labelled preview (scaffolding, no training).
- [x] Describe Nancy everywhere as a live voice call, also in Sofia's answers.
- [x] Fix the covered bar of the call room; move the older tests to the new first page.
- [x] Test the production build in Chrome and Edge: site, Sofia, spoken talks, custom module, simulated call.
- [ ] Test with a real microphone and loudspeaker, on a real phone, and in Safari and Firefox.
- [x] Copy the private pictures and sounds to the hosted server (list in `frontend/README.md`).
- [ ] Decide about the access code of the hosted server.
- [x] Only `main` on GitHub, with everything in it; the two finished branches removed (2026-12-25).
- [x] Deploy to uavatar-live.ubossai.com (2026-12-25, 12:45 IST), checked on the public address.
- [ ] A call with Nancy on the live site after this deploy (the owner types the access code).
- [ ] Connect the custom module to a real training service (needs the owner's plan, GPU budget and consent records).
- [ ] Real live video call with Nancy (GPU, owner's approval for every run).

## Sofia on the home page (2026-12-25)
- [x] Put Sofia live into the hero picture frame of the home page; Nancy stays on the avatar page.
- [x] Pass `verify-sofia.mjs` on the dev server and the production preview (desktop, access code, phone size).
- [x] Check speaking, interrupting, "go on" and opening pages with a simulated voice in Chrome and Edge.
- [x] Compare the home page before and after: nothing outside the picture frame moved.
- [x] Check the licences against the project the face comes from; keep the "Credits" link in the frame.
- [ ] Test with a real microphone and loudspeaker in Chrome, and on a real phone.
- [x] Decide whether phones need a visible "AI avatar" label and "Credits" link before a talk starts: her card on the new first page shows the label on phones too, and the credit is in the footer.
- [x] Deploy (2026-12-25, see the list above).

## Phase 2. Nancy Sales local preflight
- [x] Replay one sourced UCXO product question, a price/SAP objection and a refusal without a paid model.
- [x] Run the real CPU speech stack through loopback with synthetic mic/playout; verify interruption and Sales session isolation in fixtures.
- [x] Implement and test local-only caller name greeting/recall and UCXO pronunciation.
- [x] Verify variable Groq Free Plan replies via the local synthetic voice smoke; record measured latency.
- [x] Run the existing avatar benchmark harness offline (55 fixture tests; no GPU).
- [x] Measure first-text, synthesis lock wait, and simulated first audio for the tuned Groq voice.
- [x] Verify the narrow UCXO first-question route around one second (three synthetic calls).
- [x] Prevent interrupted or discarded local turns from starting queued speech inference.
- [ ] Meet the one-second typical target on generated, open-ended replies without filler.
- [ ] Verify physical microphone and speakers/headphones; measure browser playback and repeat under load.
- [x] Connect small first-party Sales facts lookup on the local voice path.
- [x] Train and evaluate the local Sales skill probe; keep it disabled after failing the acceptance baseline.
- [x] Prepare the default-deny gesture preflight and held-out capture plan.
- [ ] Supply approved Sales gesture footage and a compatible motion path before any avatar fine-tune.
- [ ] Obtain product owner approval, then expand the curated knowledge allowlist.
- [ ] Verify a second selected identity uses the same Sales knowledge revision but a distinct voice ID and independent call state.
- [x] Display the verified Nancy desk portrait on the private loopback call UI; label it as static.
- [x] Exercise video-reply transport with a CPU fixture, not an animated avatar.
- [x] Index all locally present Sales PDFs and answer explicit reference-location requests without an external call.
- [ ] Gesture training deferred until a real visible avatar can be assessed.
- [ ] Approve GPU/video work separately; do not treat voice or a placeholder as live avatar acceptance.

## 1. Foundation
- [x] Inspect workspace and local tools
- [x] Project rules (AGENTS.md)
- [x] PRD, architecture, benchmark plan, budget, status docs
- [x] .gitignore and local Git repository
- [x] GPU configuration and rates read from RunPod (read-only, 2026-12-11)
- [x] Per-run spend caps authorized by user (smoke test: 105 min / $3.00)
- [x] Decide which Pod UAvatar-Live may use: not the existing one (other project). A separate short-lived Pod is proposed

## 2. Model and licence screening
- [x] Shortlist realtime-capable open-weight avatar models with sources (docs/MODEL_SCREENING.md)
- [x] Record code and weight licences separately from primary sources
- [x] Re-verify FlashHead and Ditto licences, helpers and streaming behaviour from primary sources (Prompt 03)
- [x] FlashHead Pro internal evaluation supported by documented Apache-2.0 component terms (Lite and Ditto blocked)
- [ ] FlashHead Pro production-use clearance (ambiguities flagged per AGENTS.md; clearance process not yet defined)
- [x] Conditional recommendation (primary: FlashHead Pro; no suitable fallback currently)
- [ ] User reviews official demos
- [ ] Consented avatar asset obtained and consent recorded
- [x] Benchmark text corpus prepared (benchmark/corpus.json)
- [ ] Fixed audio recorded/generated once, frozen, hashed
- [x] Benchmark harness specification and example config
- [x] Local benchmark tooling: config/corpus validation, manifests, event format, summaries (CPU-tested)
- [x] Reproducible FlashHead Pro environment: hash-locked, resolution and install verified locally in WSL (benchmark/pod/flashhead_env/)
- [ ] Worker script updated to use the lock and the prebuilt flash_attn wheel (proposed, not applied)
- [ ] GPU model adapter and worker instrumentation (needs real model; not started)
- [x] First GPU run plan (docs/FIRST_GPU_RUN.md): RTX 5090 Secure, 105 min / $3.00 proposed, cutoff schedule T+15/T+50/T+70/T+85
- [x] Worker smoke script, step timer and smoke config prepared locally (synthetic WSL dry run: full / cutoff / STOP / failure paths)
- [x] Run labels corrected: two new-process runs; no warm-model claim; "fixed-audio smoke test" label
- [x] Input format checker (`check-inputs`), tools bundle builder, `.gitignore` covers photos/archives/videos/manifests
- [x] JupyterLab transfer path documented for template runpod-torch-v280 (not verified by us); SSH alternative described
- [x] presenter.png received, verified (PNG 1672x941), original kept unmodified, private copy + avatar_asset manifest (user authorization recorded) verified
- [x] A02-en-long received (ElevenLabs TTS 'Maya', Free plan; user-authorized), verified 16 kHz mono 16.93 s, private copy + audio manifest verified
- [x] All 5 upload files ready in the private smoke folder
- [x] Listen-check A02 content (confirmed by user 2026-12-11)
- [x] Pins resolved and enforced: code 8ca0f75, weights 74d81686, wav2vec2 22aad52d; precision bf16 recorded (+ runtime evidence step)
- [x] Image preprocessing inspected (cover-resize + centre crop); previews A (original) and B (760 px square crop) prepared
- [x] User selected image B (presenter_square_760.png); asset manifest finalized and verified
- [x] Paid run authorized (ref chat-approval-2026-12-11b-fh-pro-smoke-01; 105 min / $3.00); execute readiness READY
- [x] Validate inputs and build/verify private manifests
- [x] Deploy option chosen: A (user deploys from console, sets Jupyter password)
- [x] Read-only rate/stock/template check (2026-12-11): RTX 5090 Secure $1.39/h, MEDIUM; runpod-torch-v280 confirmed
- [x] Code bundle built: benchmark/runs/fh-pro-smoke-01/upload/uav_tools.zip
- [x] Real input paths, consent reference and audio source
- [x] Separate approvals at run time: paid execution; Pod termination (new test Pod only)
- [ ] Re-read RTX 5090 Secure rate and stock immediately before launch (last read 2026-12-11: $1.39/h, MEDIUM)

## 3. Bounded GPU benchmark
- [x] Spend cap agreed for the run (smoke test)
- [ ] Offline throughput / first-frame / VRAM measured
- [ ] Streaming worker measured
- [x] First FlashHead Pro preview clip generated and retained (offline, RTX A4000, 2026-12-11)
- [ ] Visual rubric review with retained samples (teeth tint found; upper-lip diagnosis done on A; Variant B not run)
- [ ] Model selected on evidence

## 4. One-avatar live conversation (first milestone)
- [x] InfiniteTalk selected as the only renderer (user, 2026-12-11); pinned Avtar setup audited read-only (commit 50aa0a9, Wan2.1-I2V-14B-480P, chinese-wav2vec2, lightx2v 4-step)
- [x] InfiniteTalk code audit: audio -> first frame path, full-audio dependencies, clip continuity (benchmark/infinitetalk/README.md)
- [x] 4K definition: native buckets verified (no UHD bucket); 1280x704 x3 + 24 px bands -> 3840x2160 delivery path defined
- [x] Upscale comparison tool written and checked on a Lanczos control (not an AI upscaler)
- [ ] AI temporal upscaler chosen (SeedVR2 / FlashVSR / other): licence + quality + speed not yet tested
- [x] Avatar renderer seam in the backend (NullRenderer default, FrameGate, InfiniteTalk clip feeder), offline-tested
- [x] Emotion tags (happy/sad/surprised/excited/angry/neutral) from Groq -> renderer prompt; live Groq probe 6/6 tags, +2-7 ms
- [ ] Emotion visibly rendered by InfiniteTalk (unverified; needs GPU probe)
- [ ] InfiniteTalk per-phase timing on GPU (phase_probe.py prepared, untested; ~50 min / ~$2.25 proposed, not authorized)
- [ ] Live InfiniteTalk video at 25 fps: BLOCKED (measured 1.57 fps on 4x RTX PRO 6000 = 15.9x short; first clip ~46 s)
- [x] Video replies mode (pre-call choice; voice call unchanged); states transcribing/preparing/rendering/ready/failed; one render per session; stale results discarded
- [x] Video replies browser flow with labelled FIXTURE renderer: verify:video 20/20 (not InfiniteTalk)
- [x] InfiniteTalk pod kit vendored read-only from Avtar; worker contract and command verified locally (fake worker, pinned upstream parser)
- [x] Video replies milestone: real InfiniteTalk clip played with its own audio in the browser call room (2026-12-11, pod 39bjl5d5zxr554; automated test with a SYNTHETIC mic; speech-end -> playing 329.6 s, generate 261.7 s)
- [ ] Video replies with the user's physical microphone (pending; first real-mic attempt rendered OK but the call had ended, so the clip was discarded)
- [x] Test pod 39bjl5d5zxr554 terminated and verified gone (get-pod 404); clip and full pod logs saved privately
- [ ] Video replies latency usable for a call (InfiniteTalk ~5.5 min per reply; live calls need a real-time renderer, not chosen)
- [x] Hosted mode: access code gate (hashed codes, signed HttpOnly/Secure/SameSite=Strict cookie, 5-try rate limit), static frontend, health redaction, MAX_CALL_S, one call at a time (test_hosted 30/30)
- [x] Linux build without the Windows PC: Docker image + compose for Hostinger (deploy/hostinger), built and run in WSL Ubuntu; hosted browser test 12/12 with real Groq; fixture call PASS on 4 pinned cores
- [x] Hostinger VPS: deploy key added, DNS A record uavatar-live.ubossai.com, app healthy on 172.16.1.1:8795 (VIDEO_RENDERER=none)
- [x] HTTPS route for uavatar-live.ubossai.com in ubossai-gateway-1 (append-only, validated, backed up; other sites match baseline)
- [x] LIVE private pilot https://uavatar-live.ubossai.com: voice call 16/16 (simulated mic), access control verified, restart-safe
- [x] Clip ownership per visitor session; server-wide render bound (1 running + 1 waiting); unique job ids across calls
- [x] Two simultaneous calls isolated (pair 6/6); pilot limit MAX_CALLS=2; busy message verified with MAX_CALLS=1
- [ ] Live URL tested with a physical microphone
- [x] Hosted InfiniteTalk Video replies test from the live URL (synthetic mic): clip played with its own audio, 10/10; speech-end -> playing 532 s; pod m0em0hzsu168dd terminated (~$1.02 est.); Video replies OFF again
- [x] Durable gateway route: uavatar-live-gateway-check.timer (Gloviaa pattern), no shared rebuild
- [ ] Video replies for wider access (5.5-9 min per reply; needs always-on GPU approval or a real-time renderer)
- [x] Voice-call latency measured on the VPS: 2.35-2.97 s speech-end -> first audio (Groq); barge-in stop 270 ms
- [ ] Hosted Video replies test (needs separate GPU approval; VIDEO_RENDERER=none on first deploy)
- [ ] 4K upscaled review copy of the first real clip (no verified AI upscaler; Lanczos copy only, labelled)
- [ ] Recorded 4K preview of Nancy exposed in the UI (no 4K clip exists yet)
- [x] Voice preview (scaffolding, not the milestone): browser mic → VAD/STT → LLM streaming → stock TTS → browser audio, through AvatarSession
- [x] Groq adapter (server-side, streaming, key only in backend/.env); offline unit checks with a fake HTTP stream
- [x] Barge-in for the voice preview: cancel turn, stop playback, discard queued audio (fixture-tested, offline)
- [x] First live Groq request with the short English test conversation (2026-12-11, openai/gpt-oss-20b, PASS)
- [ ] English-only behaviour checked with a real Indian-accent speaker (tested only with synthetic Kokoro voices)
- [ ] Voice preview tested with a real microphone and speakers/headphones (echo behaviour unverified)
- [ ] Browser mic → conversation engine → avatar worker → browser A/V
- [ ] Interruption working and measured (T2)
- [ ] T1, T3, T4, T5 measured with stated sample sizes
- [ ] Milestone report with evidence

## 5. Quality and latency improvements
- [ ] Iterate against rubric and targets
- [x] English-only release scope for the voice preview: English STT (no translation), English-only replies, ask-to-repeat fallback (2026-12-11)
- [ ] Hindi / Hinglish support: deferred beyond this release (needs multilingual STT and voice)
- [ ] Longer stability runs

## 6. Login and avatar library
- [x] Local frontend preview (React + TS + Vite, `frontend/`): sign-in preview, avatar selection, pre-call mic test with level meter, call room. Verified 55/55 locally at desktop and mobile widths (scaffolding: simulated states, still portrait)
- [x] Session adapter interface (`AvatarSession`) ready for the self-hosted WebRTC session
- [ ] Wire the real WebRTC session (replace `PreviewSession`)
- [ ] Live captions (control disabled until available)
- [ ] Test on real devices, Safari and Firefox, and a real browser permission denial
- [ ] Authentication
- [ ] Avatar library with consent records
- [ ] Decide whether the portrait may be committed to the repository (separate approval; currently git-ignored)

## 7. Multi-user isolation and load tests
- [ ] Session isolation verified
- [ ] Concurrent sessions per GPU measured
- [ ] User-initiated conversation saving

## 8. Deployment and cost controls
- [ ] Idle timeout / scale-to-zero
- [ ] Spend monitoring and alerts
- [ ] Reconnection (T6) verified
- [ ] Production deployment

## Sales Nancy behaviour (flag SALES_NANCY, 2026-12-14)
- [x] Kit extracted outside the repo, all files read, verify_pack.py OK
- [x] Sales persona + reviewed product facts + per-call meeting state behind SALES_NANCY (default off; default prompt byte-identical)
- [x] Offline tests: test_sales 227/227; all regression suites pass; fixture_call PASS with flag off and on
- [x] Optional authorized Groq A/B command prepared (tests.sales_eval --live-groq; offline by default; not run)
- [ ] Owner review of UBOSS / UCXO product statements (docs/SALES_NANCY.md)
- [x] Authorized Groq A/B on the 24 cases (text, 14 Dec): ON v2 safer than OFF; greeting bug found and fixed
- [ ] Blind human grading of the A/B replies; invitation misses (T03/T12/T18/T13) to improve
- [ ] Real-mic test: interruption during the invitation, new call after refusal
- [ ] Groq first-token latency A/B with the longer prompt
- [ ] Frontend sends call_id (reconnect of the same call)
- [x] Staging activation: SALES_NANCY=1 on uavatar-live-staging (14 Dec 17:59 IST), healthy, flag confirmed in log
- [ ] Live video call with the flag on + owner real-mic call on staging (first try 14 Dec: GPU setup >600 s, not sales-related)
- [x] GPU start fixes on staging: Retry waits for a loading pod; setup log kept on timeout (42/42)
- [ ] Faster video start: network volume cache (script ready; volume needs approval)

## Sales-call conversation analysis (Nancy playbook)
- [x] 3 ZIPs safely extracted outside the repo; 12 WAV (5 UK, 7 US) + 1 PDF verified; all files readable (ffprobe)
- [x] PDF entries matched to WAV names; usage terms checked (none stated)
- [ ] Usage clearance for internal AI analysis of the recordings (vendor terms / customer consent): user
- [ ] Pilot: 2 UK + 2 US samples transcribed locally, roles and timestamps (blocked on clearance)
- [ ] docs/NANCY_SALES_PLAYBOOK.md (only after the pilot yields evidence)

- [x] Real-time call shortlist + first-test proposal (docs/REALTIME_CALL_TEST_PLAN.md); no Pod
- [x] Approval: MuseTalk 1.5 test on RTX 4090, cap 75 min / $1.20
- [x] Local prep + rehearsal + voice-only baseline (n=15)
- [x] MuseTalk GPU run (pod d58yffc710uas9, 2026-12-12, ~$0.18; total ~$0.21 of $1.20). Results in STATUS
- [ ] Decide: MuseTalk live call next step (closer GPU region / TTS contention check)
- [x] Local rehearsal of StreamingAvatarRenderer with a CPU fake renderer (before any Pod)
- [ ] Voice-path latency work (endpointing, GPU/streaming STT, GPU TTS) for the <=1 s end-to-end target

## Live Video Call (hosted goal)
- [x] L1 latency diagnosis: matched alternating A/B (n=28/mode); first-chunk fix: video path 3.97 → 3.31 s median
- [x] Production licence review (docs/LICENSING_LIVE_VIDEO.md): commercial release NOT cleared (MuseTalk data, face-parse)
- [x] GPU manager (caps, idle 2 min, lifetime, stopAt, own pods only): 22 offline checks
- [x] L2 Live Video Call mode wired end-to-end; local FAKE-renderer call 7/7; renderer-loss fallback verified
- [x] L3 listening idle loop verified on CPU (mouth closed, blinks/head motion kept)
- [x] L5 speech worker rehearsed on CPU (remote STT/TTS, fallback, full call 6/6); CUDA path untested
- [x] Pod bundle includes speech worker + models (sha256-pinned)
- [ ] Docker/compose for the live manager (ssh client, /data/live-gpu volume) + watchdog timer
- [ ] Approval: network volume + one-time volume setup + one GPU test from the VPS (priced)
- [ ] Approval: enable LIVE_GPU on the hosted VPS with caps
- [ ] Owner acceptance: real call on https://uavatar-live.ubossai.com with a physical mic
- [x] Hosted staging + one GPU evaluation pod (real Whisper/Kokoro/MuseTalk on GPU, 13.7 GB VRAM); automated hosted runs pass
- [x] Root cause: slow motion (own half-speed idle), repetition (ping-pong 6-s base), rushed lips (MuseTalk flutter)
- [x] Variant C: forward-only idle walker + centred lip smoothing (A/B videos saved)
- [ ] Owner visual acceptance of variant C on a real call
- [ ] Approval: InfiniteTalk neutral/expression footage pilot (~$0.60), then full set (~$8.30 est.)
- [ ] Emotion-driven footage selection (needs that footage)
- [ ] Latency: median ≤1 s (now ~1.7 s; endpointing 600 ms is the largest piece)
- [x] Missing replies root cause (pause → barge-in cancel during STT) fixed by audio merge; browser tests 23/23 voice + live rehearsal
- [x] Neutral still idle fallback (real blinks, breathing, no loop/reverse/slow) + forward-only speech path (offline + rehearsal)
- [ ] GPU staging retest of fixes (needs approval: one pod, ≤75 min, ≤$1.20) + owner physical-mic test
- [ ] Kokoro 1.0/0.95/0.90 lip analysis on rendered clips
- [x] GPU staging retest of the reliability fixes (2026-12-12, pod svs4cfvehrh998): 23/23 simulated-mic checks
- [x] Speculative reply start at a 300 ms pause, released at the 600 ms endpoint: median 1752 → 1443 ms, P95 2407 → 1839 ms (GPU)
- [ ] Latency median ≈1 s (not met: 1.44 s; next levers: GPU near the VPS, endpoint tuning)
- [ ] 1.2 s mid-sentence pause still lets Nancy start briefly (merged afterwards); one unexplained lost carry (open)
- [ ] Owner physical-mic test on staging (pending owner confirmation)
- [x] GPU pod svs4cfvehrh998 deleted after the owner's mic test (404 / list empty); staging down, route removed, key shredded
- [x] Explain the $4.15 balance drop: svs4 $0.86 + foreign pod ybri3tsbcypmpw $3.29 (not ours)
- [x] Alive-idle variant D code: LivePortrait offline renderer (no InsightFace), behaviour engine, library builder, pod player (--idle-lib), b'S' presence state, review tool; rollback copy of variant C
- [x] Render the probe and the library on the local RTX 3050 (36 segments, 492 s, 27 MB); review clips A–F made and inspected
- [ ] Clips C–F (speech transitions, interruption, 5-min call) with real MuseTalk
- [ ] Neutral body footage (breathing chest/shoulders): needs owner approval for paid generation
- [x] Version D preview defects fixed: soft face (detail transfer), teeth on smile (lip hold), post-reply ghost/lip motion (short eye-safe walk)
- [x] STT: prompt only above 1.6 s + beam 5 (129 → 138/144 synthetic short-word clips, same speed); lone "by" → "Bye"
- [ ] Real-mic check of short words ("Why", "What", "When") after the STT change
- [ ] Voice-call latency: deploy speculative start to production; hosted Groq STT test (both need owner approval)
- [ ] Live GPU test of Version D (--idle-lib) with real MuseTalk (needs approval)
- [ ] mt_stream_server: survive a client disconnect during hello

## 8. Nancy staging: automatic GPU + desk composition (2026-12-14 request)
- [x] Phase 1 failure found: staging used a manual pod via a static SSH tunnel; that pod was deleted on schedule (12 Dec 18:56 IST), tunnel looped on a dead IP, LIVE_GPU=none and no RUNPOD_API_KEY -> "connection refused" -> silent voice fallback
- [x] Phase 2 durable staging: web `restart: unless-stopped`, manual tunnel removed, old shared code rotated (removed), invitations with expiry/revoke (CLI on server, hashes only), invite rate limit kept
- [x] Phase 3 GPU lifecycle code: persisted state + cross-process lock, idempotent start, lost-create reconcile, leases + heartbeats (45 s), exact 60 s idle deadline with fencing, provider confirmation, stopAt + in-pod self-delete + host watchdog timer, fail-closed limits + kill switch; 37 fixture checks
- [x] Phase 3 UI: real phases (allocating/loading/connecting), Cancel, Retry video / Use voice only / End call with request ref; no silent voice switch; live only with a usable mic; first painted frame confirms video
- [x] Hosted check without GPU (no key): failure flow 4/4 on https://<staging-host>/ (simulated mic)
- [x] Phase 5: owner chose the previous Nancy (nancy_it, Version D); desk composition dropped
- [x] Paid proof on hosted URL: cold start, context, interruption, rejoin reuse, +60 s termination confirmed, second cold start ($0.27, simulated mic)
- [x] Lip lead (~120 ms) measured and corrected (--lip-delay 3); 57 s speaking base nancy_it2 deployed to staging
- [ ] Owner real-mic + mobile test of the lip fix; set starts/day back to 4 tomorrow
- [x] Real-time facial animation survey + RTX 4090 test: FlashHead Lite ~124 fps, full-face expressions
- [x] FlashHead Lite live streaming server + staging integration + hosted test (3/3, 25 fps, +60 s cleanup)
- [x] Full-window live video (cover) deployed
- [x] Living idle (LivePortrait library) on a real GPU pod (3/3)
- [x] Staging open to anyone with the link (ACCESS_OPEN=1)
- [x] Uniform quality idle/speech + 1024 HD output on a real GPU pod (3/3, 25 fps)
- [x] Limits: $25/day, $200/month, no start cap
- [x] Start cap superseded by owner decision (no start cap)
- [x] Point 19: acceptance points defined (speech, latency, accessibility, fallback) and the generated manager demo made (InfiniteTalk 1280x704 -> 1080p upscale, labelled; pod deleted, ~$7.99)
- [x] Point 19: mic-denied and GPU-failure fallback checked on staging; voice-call latency/barge-in measured (first turn 13.1 s cold, then 2.2-2.3 s; barge-in 238 ms)
- [ ] Point 19: fix staging speech env (ModuleNotFoundError tqdm in cached venv-speech) and re-record a genuine live VIDEO call
- [ ] Warm up TTS/STT at call start (first-turn 13 s on staging)
- [ ] Human end-to-end viewing of UAvatar-Natural-Manager-Demo.mp4 before it goes to the manager

### Phase 2 - Grounded local Sales voice (Dec 21)
- [x] Add narrow source-backed forms and UAvatar AI answers; preserve the dynamic path for mixed turns.
- [x] Verify private-notes isolation with a synthetic value and a buyer fact control.
- [x] Compare first voice output on identical synthetic controls; preserve pricing and SAP guardrails.
- [ ] Verify real mic/browser latency, source link and interruption with the user's call setup.
- [ ] Review the source cards and expand document coverage for the invite-only pilot.

### Local Nancy call polish
- [x] Fit the complete portrait in the Local Call Room without zoom.
- [x] Distinguish audible barge-in from a pause in the caller's original sentence.
- [x] Answer the everyday avatar definition directly, without treating it as a brand question.
- [x] Exercise changed turn handling, synthesis boundaries and portrait styles in local checks.
- [ ] Listen for gaps with the user's microphone and speakers on varied longer answers.

### Phase 2 - Roadmap acceptance
- [x] Verify index integrity, curate the bounded fact route, isolate raw dataset and held-out material.
- [x] Pass fresh synthetic buyer dialogue with document control, SAP, price, objection, request and withdrawal.
- [x] Verify invite admission and denied unauthenticated call entry with fixtures; build local microphone/caption/camera-optional UI.
- [x] Freeze internal Phase 3 inputs and checklist; no spend or GPU.
- [ ] Real desktop and phone rehearsals (interrupt, wait, backchannel, echo and end call).
- [ ] Owner signs off public product cards for the invite-only pilot; no animation permission or spend implied.

### Full local Sales knowledge recheck
- [x] Verify all 27 PDFs, 100,000 synthetic sales rows and 44,884 retail rows in the local index.
- [x] Wire local voice reference lookups for each collection without reading excerpts aloud or sending them to Groq.
- [x] Add and test local coaching for the eight Sales skills; keep buyer answers separate from practice.
- [ ] Do not treat mobile-viewport simulation as a physical-phone test, or local source verification as external-pilot approval.

- [x] From-start real Chrome checks with synthetic mic at desktop and mobile viewport; 34 targeted tests and frontend build pass.
- [ ] Report physical device calls and source sign-off separately; Chrome viewport checks are not physical-phone sign-off.

- [x] Full-width call frame uses an uncropped foreground and source-matched edge fill.
- [x] Desktop and narrow-phone Chrome smoke checks pass; source links are clickable.
- [x] Recheck first-party product pages and document exact claims for owner review.

### Phase 2 local live video rehearsal
- [x] Session-only name on voice and live video handshake; welcome after first painted video frame.
- [x] Enable labelled, loopback-only CPU video protocol fixture; no rendered likeness or cloud.
- [x] Chrome desktop: verify live fixture frames, voice, grounded reply, greeting, and interruption.
- [x] Freeze cue scenarios and recheck local ZIP eligibility.
- [ ] Physical desktop/phone audio and owner source sign-off.
- [ ] Phase 3: separate approved render; obtain cleared paired captures and prove a face/hand/torso motion renderer before any gesture training claim.

- [x] Square voice/rehearsal frame, unobscured photo and captions below it; local stream visible in a separate inset.

- [x] Meet-inspired local Spotlight and side-by-side self-view layouts; verified with Chrome and synthetic devices.

- [x] Rework call room to use supplied full-stage visual reference; keep Nancy photo, mic/camera/end, secondary controls and local rehearsal distinct.

- [x] Compare v4 inventory against existing Sales inputs and inspect human motion allowlists.
- [x] Validate all six synthetic paired clips and isolated held-out Sales classifier trial.
- [ ] Approve facts and test physical devices; obtain cleared human paired motion and explicit renderer support before training.

- [x] Fit and evaluate an actual lightweight CPU Sales LoRA; save checkpoint without replacing the working Nancy.
- [x] Fit a synthetic motion-cue probe with a whole held-out scene; keep non-validated gesture output out of Nancy.
- [ ] Resolve recorded human training permissions and verify a renderer with explicit body control.
- [ ] Product-owner and physical-device acceptance remain.

- [x] Second CPU adapter pass with 79 total pairs; compare 14 frozen generation checks against v1.
- [x] Keep v2 off the live call: strict result 5/14.
- [x] Revalidate Phase 3's existing still and short WAV hashes without running a renderer.

- [x] Retest Sales CPU adapter v2 and compare v3-v6 against fixed 14 + 24 cases.
- [x] Strengthen local policy for booking, refusal, price/integration and identity; verify through actual call code and synthetic Chrome.
- [ ] Expand genuinely unseen Sales dialogue coverage and collect human device evidence before acceptance.

- [x] Phase 2 local implementation: recheck read-only indexes, run 84 known transcript cases, 41 automated tests, frontend build and synthetic Chrome calls.
- [x] Preserve v7 as the best CPU experiment; v8 regressed on independent sets. Keep experimental weights separate from the working call.
- [ ] Release acceptance: physical laptop/phone mic/speaker and exact product-card approval. No real-render or RunPod sign-off.

- [x] Verify both local KB indexes and freeze 26 separate 8B evaluation prompts; add checks for tampering and exact training overlap.
- [x] Separate the completed 8B smoke from full text model training; retain the current grounded model routing.
- [ ] Run pinned 8B base vs. adapter on the approved runner; blind-grade relevance, accurate limits, refusals and unsupported claims before promotion.
- [ ] Resolve the source-by-source authorization gaps for footage and connect a renderer with real face/hand/torso inputs.
- [ ] Train and verify the real-motion candidate in a live call; measure response start, interrupt stop, FPS, lip-sync and identity stability, then record the actual manager demo.

- [x] Evaluate the 8B adapter on 26 held-out fictional prompts and reject live promotion after hard failures.
- [x] Add local regression coverage for unconfirmed rates, billing/tax, trial access, audit access, camera policy and sign-off.
- [ ] Obtain approved product-specific rates, currency, billing unit, tax terms, effective date and a source before quoting a number.
- [ ] Complete real gesture training and live rendering acceptance separately; a text benchmark is not gesture evidence.

- [x] Write the Phase 2 closeout sequence and test the opt-in full-motion wire extension without changing current workers.
- [x] Add an evidence gate for real call latency, FPS, lip sync, identity, rights, and four held-out Sales scenarios.
- [ ] Connect the authorized Nancy face/body rig and verify the real worker; collect training-cleared motion clips.
- [ ] Train a motion candidate on approved takes, pass the real call gate and record that call for manager review.

- [x] Supersede the rig-first plan; implement and test the open-source face/listening profile and the same-voice pace presets.
- [ ] Verify the portrait-use record and select training-cleared facial footage; use only a compatible authorized renderer.
- [ ] Fit/compare the face and speaking variant, then pass a real call and record the manager proof. Upper-body training is not required.

- [x] Run and inspect the real open-source CPU facial render on the fixed Nancy portrait. Keep it separate from live product acceptance.
- [x] Prepare an opt-in FlashHead Pro setup with matching Pro model and Wan VAE; keep existing Lite defaults.
- [ ] Obtain a compatible real-time runner and separately budget the first short speech/lip-sync test. Do not train body/hand movements or mark Phase 2 done based on the silent offline clip.

### Phase 2 - Knowledge gate and holdout (Dec 22)
- [x] Point 28: text-chat workflow image (private `text-chat-28/Nancy-Text-Chat-Workflow.png`).
- [x] Router "LLM classifies, approved cards speak" + guard; tracker fixes; 24 test modules pass.
- [x] Seal holdout A/B; run A baseline and candidate; freeze candidate before B.
- [x] Holdout B: candidate 0 critical vs baseline 2 (manual grade).
- [x] Offline buyer scenario recorded: 7/8 checks (ASR misheard "UApprove").
- [x] FlashTalk offline sample, neutral vs sales prompt (~$1.37, pod deleted). [x] Human review of the A/B video (owner: OK).
- [x] Signed performer release (Avantika).
- [x] Phase 2 closed by owner decision; learned gesture training deferred to backlog (12 takes -> Schedule A -> GPU approval).
- [x] Fresh sealed holdout C: 0 critical; post-B fixes hold on unseen phrasing.
- [x] Tracker "cancel that" -> deferred; Whisper module-name fixes; steady voice rate; double hold cue.
- [x] Offline buyer scenario re-run after fixes: 8/8.
- [ ] Backlog (needs footage): learned gesture/expression training from Avantika's 12 takes.
- [ ] Owner review of `sales_kb.py` card facts (`owner_review_pending`).

### Dataset knowledge ingest (Dec 22)
- [x] Rights check of all dataset files (55 archived sources: automatic training ingest = no).
- [x] 3 new product cards (v4) + router labels; secret/proof guards; percent fix.
- [x] Dataset held-out cases sealed as holdout D: 0 hard fails / 28.
- [ ] Owner review of v4 cards and logged weak replies (EVAL-002/004/018, E10).

### Full dataset ingest (Dec 22, owner decision: all sources yes)
- [x] Owner override recorded (55 sources set to yes; original ZIP unchanged).
- [x] Full local index: PDFs, DS01, DS02, all text files, media transcripts. Installed for start-nancy-sales.ps1.
- [x] Local transcription of all 167 media files (115 with speech, 201 min).
- [x] Distilled coaching notes (coaching turns only) and coaching routing fixes, unit-tested.
- [ ] Re-run coaching set E (E08) after the Groq daily limit resets.
- [ ] Gesture learning: needs GPU approval and a motion-controllable renderer.
- [x] Local model speed test on RTX 3050 (llama3.2:3b, qwen3.5:4b, gemma3:4b): usable speed, not yet usable quality.
- [x] Router fine-tune on the 3050: Qwen3.5-0.8B classifier. Gold set: 78.0% exact, 83.3% same answer, 93 ms (Groq 472 ms). Wired local-first with Groq fallback.
- [x] Speech (Whisper + Kokoro) on the local GPU with CPU fallback. Fixture call, speech end to first audible: 1.8 s → 0.9–1.26 s.
- [ ] Live call with the local router and GPU speech (needs Groq quota for the replies).
- [x] Sales Nancy (`groq-sales`) live on uavatar-live.ubossai.com, 2026-12-22 17:39 IST (backup tag `uavatar-live:backup-20261222-120420`).
- [ ] Real voice call on the site with an access code (owner). The two calls at 17:49 and 17:50 IST got no reply because background sound held the mic open; retry once the noise filter is live.
- [x] Noise and echo filter in code (VAD level gate + echo check). 24 test modules and the offline fixture call pass.
- [x] Noise and echo filter live on uavatar-live.ubossai.com, 2026-12-22 18:17 IST (backup tag `uavatar-live:backup-20261222-124341`).
- [x] Warm welcome at call start (no name needed), warm small talk, warmer persona and fixed lines (2026-12-23).
- [x] Second-opinion speech recognition: base.en, then small.en on unsure lines; idle keep-warm for the speech models.
- [x] Both live on uavatar-live.ubossai.com, 2026-12-23 10:12 IST (backup tag `uavatar-live:backup-20261223-043503`).
- [ ] Owner call on the site to confirm the welcome, the tone and recognition on a real voice.
- [x] "Tell me more" goes deeper through the reviewed cards; no line repeated in a call; "repeat that" repeats (2026-12-23).
- [x] Varied wording (`SALES_VARIATION=1` on the site): welcome, small talk, bridges, paraphrased reviewed lines.
- [x] Dynamic conversation live on uavatar-live.ubossai.com, 2026-12-23 10:48 IST (backup tag `uavatar-live:backup-20261223-050820`).
- [x] Salesperson-style answers to product, pick, buy, recommend, why, who-uses, benefit, demo, trial and identity questions, local with no LLM call (2026-12-23).
- [x] Salesperson answers live on uavatar-live.ubossai.com, 2026-12-23 11:31 IST (backup tag `uavatar-live:backup-20261223-054755`).
- [x] Natural turn-taking: Nancy keeps talking over "mm-hmm", coughs and noise. She stops for words or continued speech, and waits on unfinished lines (2026-12-23).
- [x] Generated (Groq) replies are spoken sentence by sentence.
- [x] Caller memory: a problem or kind of business the caller states shapes the next answers.
- [x] End-of-call summary for Sales calls: the topics' source pages and a contact link.
- [x] Hosted speech cache fills in the background: the site serves at once, and a deploy now takes it down for 17 s instead of 3 min 22 s.
- [x] All of the above live on uavatar-live.ubossai.com, 2026-12-23 12:25 IST (backup tag `uavatar-live:backup-20261223-065300`).
- [ ] Owner call on the site: "mm-hmm" and "Stop" while Nancy talks, a stated problem, then "Which one should I buy?".
- [x] The welcome is not cut off by sound at call start; words over it are answered after it. Unheard reply captions are removed (2026-12-23).
- [x] The caller's sign-in name is used on site calls too: "Hi <name>, and welcome!". It stays out of model prompts, logs and saved state (2026-12-23).
- [x] Welcome and name fixes live on uavatar-live.ubossai.com, 2026-12-23 12:37 IST (backup tag `uavatar-live:backup-20261223-070546`).
- [x] Sign-in text matches the name use; live 2026-12-23 12:41 IST (backup tag `uavatar-live:backup-20261223-070841`).
- [ ] Test call on the live link (greeting heard in full, name used).
- [ ] Owner: fill in `docs/OWNER_FACTS_NEEDED.md` (card review, missing facts, privacy decision for lead capture).

## Live call with Jarvis and Nancy (prompts 0 to 10, state of 30 December 2026)

- [x] 0: repository, questions to the owner, what runs and lies at Modal.
- [ ] 1: cards of SPM: made and checked by Claude; no person has approved them yet.
- [x] 2: speed of the face on a rented card.
- [ ] 3: answers from cards, refusals, open talk: built; since 31 December 2026 also 574 whole prepared answers from the owner's papers for all three avatars (Jarvis and Nancy live, Sofia on the laptop). The owner has still to judge the sheet of 60 answers.
- [x] 4: the GPU at Modal: start, end, limits, proof.
- [ ] 5: video call on staging with a code, 4 minutes for each avatar.
- [ ] 6: the 2-minute call for visitors: built and tested with stand-ins; not on a phone, not on staging.
- [ ] 7: five starts measured, limits tested; six calls in a row not run.
- [ ] 8: LiveKit: a plan, nothing built.
- [ ] 9: 20 calls on staging, then the live website. Misuse tests ran with stand-ins.
- [ ] 10: morning report and counts are built; no timer runs. Sharper picture and Hindi not begun.

## The new design of the education module (31 December 2026)

- [x] Frame, menu, bell and account for every role; pages of UMaster, School Master, Teacher and Student; the class that fills the screen.
- [x] Guides for teachers, office and admin name the new pages, in three languages.
- [ ] What stands under "Not there yet" and "Not tried" in [M22](docs/school/status/M22.md).
- [ ] The education module on a server: only on the owner's word.

## He listens while you speak, in four languages (2 January 2027; [STRICT_INTERACTION.md](docs/STRICT_INTERACTION.md))

- [x] The logic of L01 to L09 and P01 to P10 for Nancy, Jarvis, Sofia and the teacher, behind switches that are off.
- [x] The one run on a rented card as one command, tried with stand-ins.
- [x] Both ears on the small card of the PC: a look takes 22 to 55 ms, the last hearing in Spanish 0.19 s and in Hindi 0.67 s (p95).
- [ ] L05: silent within 250 ms (p95). Jarvis and Nancy 0.66 to 1.5 s, the teacher 0.24 to 0.35 s. By understanding words it cannot be reached; silence at the first sound is the owner's choice.
- [ ] A single Hindi word is known as Hindi only 17 of 44 times; the teacher hears spoken Hindi 3 of 10 times.
- [x] Calls for help in new words: signs in four languages, then the language model is asked. 36 of 40 that nobody had read.
- [ ] The same lists once with the model of the live call (goes to an outside service: the owner's yes).
- [ ] The run on the card: place, minutes and limit from the owner.
- [ ] Real people: an interruption, an echo, each language by somebody who speaks it.
- [x] Nancy's picture is made by AI (the owner's word and the mark in the file, 2 January 2027): no consent form, and she may move while she listens. On the laptop since then; the live site waits for the owner's word.
