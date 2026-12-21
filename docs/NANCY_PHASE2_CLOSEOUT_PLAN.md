# Nancy Sales | Phase 2 closeout plan

Revision note: the owner removed the MetaHuman and separately trained hands/torso requirements. For current execution and evidence gates use NANCY_PHASE2_FACE_FIRST.md.


Scope: one Sales avatar, one stable Nancy face and voice. Keep the working local call and verified knowledge routing. Keep paid runs off unless the exact rate, duration and cap are agreed; the previous text benchmark and approval are closed. Do not substitute a still, a mock stream or an offline animation for a real call. Official prices stay unknown until an approved product price sheet is supplied.

## 1. Preserve verified Sales answers [local gate passed]

- Use the indexed knowledge library for retrieval and approved product cards for outward-facing facts. Keep pricing, tax, access privileges, ISO status and integrations unconfirmed unless supported. The 8B adapter's 6/26 strict passes and five hard failures disqualify that checkpoint from a live role.
- Keep official information outside model weights. Training examples for the next candidate should teach concise discovery, objections, and refusal handling, not remember product prices. Preserve the 26 old tests for regression and add fresh scenario families. Promote only after blind comparison to the existing grounded product and conversation path, with no critical unsupported claims, pressure or false external actions. The full text fine-tune requested by the owner is not complete.

## 2. Connect real-time motion cues [local interface gate passed]

- The conversation sends a deterministic turn-scoped cue with the first speaking turn, only if the worker explicitly declares nancy-sales-motion-v1 and face, torso, left-hand and right-hand support and identifies itself as non-rehearsal.
- An objection chooses restrained acknowledgment; refusal takes priority and returns a respectful neutral close; ordinary replies use neutral explanation. Listening and interrupt use the existing presence/cancel messages. The worker must apply the playback gate to reject previous and cancelled turns and drop queued motion when the caller interrupts.
- The protocol addition forwards only IDs and current emotion. It does not transfer caller words, recordings, pose biometrics or avatar identity data. The existing portrait/audio worker receives the old message unchanged. The reference worker-side MotionGate is a tested contract, not evidence a rig has been connected.

## 3. Bring in the actual Nancy rig and training-cleared footage [blocked]

- Snapshot the authorized Nancy face-and-body rig (asset version, rig kind, voice, usage scope). On this laptop the checked UAvatar-Live checkout and its private media folder contain a still portrait and voice sample, not a connected Nancy full-body rig. The laptop reports Intel Iris Xe, not CUDA. A compatible renderer or explicitly approved runner must be available before real inference.
- Use Epic's MetaHuman Control Rig as the first full-body evaluation candidate if the existing Nancy rig is available and authorized. Epic documents real-time facial input and separate captured body/hand animation and rig controls; neither fact establishes our live quality or FPS. Do not try to train FlashHead to accept inputs that the current worker does not expose.
- Record or confirm 12 original takes from one consented performer (simultaneous front and 45-degree; waist-up, both hands visible; fixed camera/lighting, isolated voice tracks and common clap/timecode). Use three variants per scenario, not repeated copies. Record the specific rights and checksums in the existing gesture manifest, and keep both views and both audio tracks in the same take group. Hold back one complete take per scenario.
- Four capture targets:
  1. Listening: neutral idle, one acknowledgment nod, long silent buyer turn.
  2. Price objection: calm question, restrained open-hand acknowledgment, then settle.
  3. Clear refusal: brief acknowledgment; no pitch, no repeated gestures on the way out.
  4. Interruption/resume: speaking stops at buyer onset, settles into listening, responds to the new question with a clean transition.
- Twelve takes are for an initial controlled motion proof, not evidence for a large-scale learned full-avatar model. Source-labeled third-party reference-only entries do not silently enter training. No real footage training or upload was executed in this step.

## 4. Render and verify a real call [blocked on 3]

- Connect the compatible rig with the same locked avatar and voice. First prove that an explicit hand/torso cue changes the intended motion without changing identity, then A/B an untouched take against the neutral baseline. Measure on a real call, not just a standalone render.
- Observe at least four scenarios. Target first audio median at or below 1,000 ms and P95 at or below 1,500 ms across at least 20 caller turns, every tested interruption at or below 250 ms across at least ten, at least 25 delivered FPS across measured windows, and audio/video absolute P95 offset at or below 100 ms across 20 observations. Review actual visible identity, hands, torso, lip-sync and return to listening.
- Run the evidence gate from backend with: python -m tests.nancy_live_acceptance <measurements.json>. It validates an already measured evidence summary and rejects a CPU rehearsal. It cannot independently prove media rights or human perceptual quality; keep notes and the original reviewed run separate. Do not call Phase 2 done or send a manager demo as real until this gate passes and the actual video has been inspected.

References used for renderer selection:
- https://github.com/Soul-AILab/SoulX-FlashHead
- https://dev.epicgames.com/documentation/metahuman/realtime-animation
- https://dev.epicgames.com/documentation/metahuman/character-animation-from-mono-video-capture-in-unreal-engine-and-unreal-editor-for-fortnite
- https://dev.epicgames.com/documentation/metahuman/animating-metahumans-with-control-rig-in-unreal-engine

