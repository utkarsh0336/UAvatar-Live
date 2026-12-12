# Live Video Call: facial realism root causes, fixes and the footage plan (2026-12-12)

Measured before changing anything. Evidence: `UAvatar-private/realism-ab-01/` (videos, clips, metrics) and
`UAvatar-private/deploy/staging-eval-01/` (hosted run, pod logs).

## 1. Root causes (confirmed)

| Owner's observation | Root cause | Evidence |
|---|---|---|
| Slow-motion face/head before the call starts | **My own `--idle-slow` change (11:07 IST)**: every idle frame was shown twice (with a blend), so head motion ran at half speed. Not a pacing or clock bug. | The server sends one frame per 40 ms tick from `perf_counter`. Saved clips have 0 duplicate frames at 25 fps. Removed at 11:16 IST. |
| Repetitive idle | The base is **one 149-frame (5.96 s) InfiniteTalk talking clip played forward then reversed (ping-pong)**, so the idle repeats exactly every 11.9 s and half of it is reversed motion. | Autocorrelation of the idle index signal: period 11.8 s, r = 0.81; 50 % of frames reversed. |
| Silent "speaking" look while listening | The base is a *talking* clip. MuseTalk on silence closes the mouth, but head bobbing, eyebrow raises and jaw motion of speech remain. | Mouth closed (dark fraction 0.016), yet mouth-region motion (4.68) is close to whole-face motion (5.37). |
| Lips "too fast, rushed, mechanical" | **Not timing, not TTS pace.** MuseTalk renders every frame independently: smaller jaw opening and more fast flutter than InfiniteTalk. | Mouth cycles/s are the same as InfiniteTalk (2.3–2.8 vs 2.5–2.7), and Kokoro onsets/s are the same (4.9–6.2 vs 5.4–5.7). Mouth opening is about half (max 0.08–0.13 vs 0.20). The >4 Hz share is higher (0.21–0.26 vs 0.15–0.18). |

## 2. Changes made (variant C, on the staging pod since 11:23 IST; flags in `pod/boot.sh`)
- `--idle-slow` **rejected** and removed from use. The flag is kept only so the A/B can be repeated.
- `--idle-walk` (`IdleWalker`), a "video texture" over the listening frames:
  - It plays only **forward** frames at **native 25 fps**: no interpolation, no slow-down, no reversal.
  - At random segment ends (1–4 s) it jumps only to frames that look no more different than a 90th-percentile natural frame step. It avoids frames shown recently.
  - Speech starts from the walker's current base frame, so there is no pose jump.
  - 60 s simulation:
    - reversed frames: 50 % → 0 %;
    - periodicity: r 0.81 → 0.08;
    - p99 step distance: 4.27 → 4.09 (no visible cuts);
    - repeated 2-s windows: 0 → 7 of 58. These are exact re-uses, because only 6 s of footage exist, which the walker cannot avoid. The old loop had 0 here only because it played everything in strict order.
  - Video: `realism-ab-01/idle/idle_60s_A_pingpong_vs_B_walk.mp4`.
- `--lip-smooth`: centred [1,2,1]/4 temporal smoothing of the per-frame Whisper prompts. There is no added delay and the audio is unchanged.
  - GPU A/B on identical Kokoro audio (4 texts covering P/B/M, F/V, O/U, A/E, S/T and pauses): the >4 Hz flutter share fell in 7 of 8 pairs (−10 to −24 %).
  - Mouth opening was unchanged, and the mouth close-ups show no blur.
  - Videos: `realism-ab-01/lip/mouth_*_LEFT-A-raw_RIGHT-C-smooth.mp4`.
- Kokoro speed 0.9 vs 1.0 (same text): no consistent improvement (flutter got worse in 2 of 4 texts). **Speed 1.0 is kept.**
- Hosted run (variant C):
  - 7/7 checks; frames drawn 99–100 %;
  - interruption stop 246 ms;
  - speech end → audible 1.67–1.77 s (the warm-up turn took 2.39 s).

## 3. What the current footage cannot do
MuseTalk only repaints the **lower face**. Eyes, brows, head pose, smiles and all "listening / thinking / emotion"
behaviour come from the base video. With one 6-s talking clip:
- idle will always show speech-like head and brow motion (only reduced, never neutral);
- there is no true stillness, acknowledgement, thinking or smile to select;
- Groq emotion tags cannot change the face. Each reply's `[[EMO:…]]` tag (`emotion.py`) already reaches the live
  renderer in the `B` (begin turn) message, but the MuseTalk server ignores it because there is no footage to
  select. **Emotional facial animation is NOT implemented.**

## 4. Footage needed (InfiniteTalk, same consented portrait, same framing, background and lighting)
All sequences are generated from the same reference image, so the walker can join them at matching frames.

| Set | Count × length | Drive | Used for |
|---|---|---|---|
| Listening, neutral (attentive, blinks, breathing, near-still periods) | 6 × 10 s | silence / room tone | listening, silence, connecting |
| Acknowledge (tiny nod or soft smile) | 3 × 4 s | silence | occasional, while listening |
| Thinking (slight gaze shift, closed mouth) | 3 × 4 s | silence | between end of user speech and first audio |
| Warm smile (happy) | 2 × 6 s | silence | emotion: happy/excited |
| Sympathetic (sad), brief brow raise (surprised), calm serious (angry) | 1 × 6 s each | silence | emotion tags |
| Speaking base, calmer head motion | 2 × 10 s | neutral speech | MuseTalk speaking base |

In total about 2.5 minutes. Not verified yet: whether InfiniteTalk keeps the mouth closed and expressions subtle on
silent audio. A 10-s pilot clip should be generated first.

**Estimate, not measured:**
- The hosted InfiniteTalk run took 488 s to generate a ~7 s clip on a $2.69/h GPU. About 150 s of footage is about
  21 clips ≈ 2.9 h ≈ $7.80, plus about $0.50 setup.
- A 10-s pilot is about $0.60.
- MuseTalk preparation (masks, latents) runs locally on CPU.
- Nothing has been generated. **This needs separate approval.**

## 5. Conversation-state behaviour (design, once the footage exists)

| State | Source |
|---|---|
| Connecting | Neutral listening sequence. No black screen: the portrait shows until frame 0. |
| Listening / silence | Neutral sequences, with occasional acknowledgements (never periodic). |
| Thinking (STT + LLM wait) | Thinking sequence. |
| Speaking | The speaking base, rendered by MuseTalk on the TTS audio. |
| Interrupted | Already stops in under 250 ms; then back to listening through a matching frame. |

The emotion tag selects the next idle/speaking family **between turns only**, never mid-sentence.

## 6. Alive idle and listening (owner brief 2026-12-12, after the 14:00 IST mic test)

### Owner feedback
- Blinks look natural.
- The rest of the face and body still reads as a photograph.

### Available footage
Inventory of 2026-12-12:
- Three InfiniteTalk clips of about 17.5 s in total, all with Nancy speaking: `it_base_155810.mp4` (149 frames) and two reply clips. All are 896×448 with the same identity, office and framing.
- Lips are closed only at the clip ends.
- No silent, breathing or listening footage exists.
- The local machine has an RTX 3050 with 8 GB, which can run small models offline at no cost.

### Variant D: cached alive-idle library
- **Renderer:** LivePortrait (KwaiVGI, MIT code and weights), run offline on the local GPU, animates the calm anchor frame (frame 6 of the MuseTalk listening render).
  - It controls head pitch, yaw and roll, a tiny head shift, eyelids (via its eye-retargeting network), gaze, a soft closed-lips smile and brows.
  - The face crop is pasted back into the untouched frame, so background, clothing and framing stay pixel-identical.
  - No mouth control is ever applied.
- **Licence:** InsightFace is not used, because its models are non-commercial. The crop comes from Nancy's known face box and LivePortrait's own MIT landmark model.
  - The keypoint indices for smile, gaze and brows follow the community ComfyUI-AdvancedLivePortrait editor. That repository has no LICENSE file, so no code was copied; only which keypoints move which feature was taken from it.
- **Behaviour engine** (`benchmark/liveportrait/idle_behaviour.py`):
  - Each movement type has its own random timing (gamma or log-normal): head adjustments and held tilts, band-limited micro-sway, asymmetric breathing with occasional deeper breaths, eye contact by default with micro-shifts and brief glances, blinks at 12–17 per minute (fast close, slow open, about 10 % doubles), and soft smiles with slow onset.
  - Listening uses fewer glances, an engaged brow, more frequent small smiles and a rare slow acknowledgement nod. The nod is never tied to sentences or microphone events.
  - Thinking uses a brief glance away and a return.
  - Every segment starts and ends at the anchor pose.
  - In 60 s of tracks there is no loop structure: yaw autocorrelation at 5, 10 and 20 s is about 0.
- **Library build** (`build_idle_library.py`): about 5 min of idle, about 2.8 min of listening and 8 thinking segments, stored as H.264 at CRF 12. They play as cached frames, so a call adds no GPU work.
- **Player** (`pod/lib_idle.py`, `--idle-lib`):
  - Plays segments in random order and never repeats one of the last four.
  - On a state change it waits up to 0.48 s for a near-neutral frame, then crossfades over 5 frames.
  - After a reply, the existing settle walk and crossfade land on the library.
  - Speech still starts from the anchor pose.
  - The backend sends `b'S' {"state": idle|listening|thinking}` (`live_avatar.presence`). Older servers ignore it.
- **Rollback:** `--idle-lib` omitted gives exactly variant C. Copies of the variant C files and bundle are in `Documents/UAvatar-private/rollback/idle-C-still-20261212/`.

### What variant D cannot do honestly
- **Breathing in the chest and shoulders.** LivePortrait animates the head and face only. The breathing visible in D is the slight rise of the head with each inhale. Moving the torso would need 2D warping of the body, which the owner ruled out.
- **Residual pose difference at speech start.** Speech frames come from the speaking source video at the anchor pose. If a reply starts while the idle head is off neutral (up to about 2°), there is a small step, mitigated by the thinking state returning towards neutral.

### Footage needed for genuine body presence (paid GPU generation; needs the owner's approval)
All clips must use the same consented portrait, office, lighting, framing and 896×448 output. The audio must be silent or room tone, and every clip must start and end on the neutral anchor pose.

| Clip | Length | Content |
|---|---|---|
| Relaxed idle | 3 × 20 s | Natural breathing, small posture shifts |
| Attentive listening | 2 × 20 s | Slight lean-in, engaged face |
| Gentle breathing close-up | 1 × 20 s | Shoulders and chest |
| Subtle head adjustment and tilt | 2 × 8 s | |
| Soft professional smile | 2 × 6 s | Closed lips |
| Brief thoughtful look | 2 × 4 s | |
| Natural acknowledgement nod | 2 × 4 s | |

- Total: about 3 min.
- Cost: on the earlier measured InfiniteTalk throughput, about $4–8 on one RTX 4090/L40S class pod. This is an estimate, not a quote.
- These clips would replace the LivePortrait library as the idle source. MuseTalk would then close any residual mouth motion with silent audio.
