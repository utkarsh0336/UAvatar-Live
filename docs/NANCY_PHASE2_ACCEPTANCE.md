# Nancy Sales: Phase 3 live-call checks

This checklist was originally drafted as a Phase 2 gate. The owner clarified that Phase 2 is offline Sales knowledge, speech behavior, and gesture training; the live GPU call in this document is Phase 3.

The 57-second clip is real private browser video with a synthetic caller. It does not demonstrate trained expressions, a physical microphone, or the production latency target. No product or pricing claims were added in this pass.

## Changes ready for the next private run

1. **Delivery:** Price-only and integration-only questions get shorter replies without inventing facts. Listening nods, smiles, and brow motion are more restrained. Pre-rendered, state-tagged LivePortrait clips switch at their neutral endpoints. This is a procedural adjustment, not model fine-tuning. Do not use reference-only media for training; use original or training-cleared captures if a learned model is required.
2. **Speed:** The local pilot can prewarm up to two fixed reply chunks. Enable `--cache-idle-chunks 8` when starting the private FlashHead Pro worker to keep silent animation from competing with speech inference; leave the default unchanged elsewhere. If using `--idle-lib`, regenerate its clips from the updated controls and verify identity, framing, and audio-to-video transitions. Log audio arrival, wait before generation, first-batch processing, and browser video hold separately. Do not claim the improvement or target in an animated call until measured.
3. **Interruption:** Client cuts are isolated by turn ID; a late cancellation cannot stop the next reply. The synthetic recorder now waits for actual output scheduling, not the optimistic server speaking state. It records audible interruptions separately from cancelled, unheard replies.

## Acceptance on a private call

- Use an explicitly authorized real microphone, with headphones first and then speakers to test echo. Do not record a person unless they agree. Keep the caller microphone local when practical; a separate renderer only needs Nancy’s synthesized audio, not the buyer's recording.
- Use English (including accented English). Check an approvals question, a price objection, a clear refusal during an audible reply, and a pause mid-sentence. Look for a quiet, attentive face without repeated nodding, exaggerated brows, or static-looking head/torso cuts. Verify no invented prices or integrations and no renewed meeting pitch after refusal.
- Run at least 20 warmed turns over multiple sessions. Report typical and P95 speech-end to **both** audible voice and visible speaking, together with delivered FPS and frame coverage. Targets: typical ≤1.0 s, P95 ≤1.5 s, ≥25 FPS, and lip motion within ±100 ms. Browser timestamps check presentation alignment, not whether the right phoneme shape was generated; inspect replay for that distinction.
- During several intentional interruptions after speech is audible, measure caller speech onset to audible stop from a capture that includes both signals, with browser/server metrics for attribution. Pass at ≤250 ms. Confirm no late speech or stale moving-mouth frames restart, especially between two successive turns. A pre-playback cancellation or synthetic playback acknowledgement is not physical-mic proof.

No new RunPod run is assumed by these instructions. Test rollback: omit `--cache-idle-chunks`, keep the default live worker configuration, and restore the previous approved assets. Do not change deployment settings to run the checks.

## Collect and score just the numbers

For loopback-only testing, append `?nancyQa=1` to the UAvatar-Live URL, join a **Live video call**, and download **test timings** from the end-call screen. The JSON contains only per-turn timing and frame numbers: no transcripts, video, voice recording, participants, or session tokens. It intentionally does not claim the input was a physical microphone. Collect at least two distinct call reports. Separately review physical measurements and record a private observations JSON with `physicalMicConfirmed`, `maxAbsLipSyncMs`, `audibleStopMs` (at least three), and `naturalMotionApproved`.

`python benchmark/phase2_call_gate.py call1.json call2.json --observations observed.json`

Missing physical observations, duplicate reports, video fallback, slow replies, low frame coverage, or late interruptions cannot yield a pass. This gate does not certify facial model training.
