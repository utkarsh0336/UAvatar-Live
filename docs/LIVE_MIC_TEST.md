# Live Video Call: local physical-microphone test (owner's PC)

The automated runs use a simulated microphone. This test is the human check: your own voice, a natural pause, and
an interruption. It runs locally and changes nothing on the hosted site.

## A. Without a GPU (FAKE renderer: checks audio, pacing, captions and interruption; the face is NOT MuseTalk)
1. WSL (Ubuntu-22.04):
   ```
   cd ~/uav-mt/bundle-test/uav-mt && . ~/uav-mt/venv-pod/bin/activate
   python mt_stream_server.py --avatar avatars/nancy_it --out ~/uav-mt/mic-fake --fake --port 8790
   ```
2. PowerShell, from `backend\`:
   ```
   $env:LIVE_AVATAR="musetalk"; $env:LIVE_AVATAR_PORT="8790"; python -m uav_backend.server --llm groq
   ```
   It serves the frontend locally. Open the printed URL in Chrome.
3. Press "Start a call", then "Start a call" on Nancy's card.
4. Pick **Live video call**, then "Test microphone", then "Join the call". Use headphones, so Nancy's voice does
   not reach your microphone.
5. Say: "Hi Nancy, what can you help me with today?" Wait for the full answer.
   - Check: her voice starts within a few seconds; the overlay says *FAKE renderer*.
6. Say: "Tell me about the starter plan." Pause for about 1 second mid-sentence, then finish with
   "...for a small clinic."
   - Check: she does not answer during your pause.
7. While she is answering, say: "Sorry, wait. What does it cost?"
   - Check: she stops within a moment, then answers the new question.
8. Open "Voice timings" in the call room and copy the numbers, or read them from the backend log (`metrics` lines).

## B. With the GPU (MuseTalk). Only after the GPU test is approved
Same steps, with the streaming server on the GPU pod and the SSH tunnel from section 5 of
`docs/LIVE_VIDEO_CALL_DESIGN.md`. Report separately:
- speech end → first audible;
- avatar hold;
- FPS;
- A/V offset;
- interruption → stop.

Pass targets:

| Check | Target |
|---|---|
| Video frame rate | 25 FPS |
| Interruption → stop | ≤ 250 ms |
| Pause | No reply during a 1 s pause |
| Answers | Every new question answered |
| Mouth | Closed while Nancy listens |
