# Local UAvatar-Live call and source index

## What is running here
- The local Sales launcher starts Whisper, Kokoro and Groq voice on 127.0.0.1:8787. Vite on 127.0.0.1:5173 proxies API and WebSocket. It is not a public deployment.
- Avatar registry: frontend/src/avatars.ts. It defines one usable Nancy profile in this checkout; it does not wire the entire 20-avatar collection.
- Call screens: frontend/src/screens/PreCall.tsx sets mode and mic/camera options; CallRoom.tsx shows the selected portrait or video and handles playout. frontend/src/session contains voice, live renderer and WebSocket transport.
- Backend: uav_backend/server.py exposes capabilities and call routes; conversation.py handles turn-taking, source selection and audio. speech.py is local Whisper and Kokoro. sales_kb.py is the small public verified-source card set used by Groq. local_sales_refs.py returns a local reference number and page without sending archive content to the model.
- Portrait: the named desk PNG from the user’s private UAvatar-Live Nancy handoff is served locally only through the backend as a still, no-store asset; it is not in the Vite public tree or build. No video preview is passed off as live. Use it for the local UI only; this does not establish approval to publish or animate the likeness.
- Delayed video replies: video_replies.py queues rendered clips; infinitetalk_remote.py talks to the separate InfiniteTalk worker over SSH; inline fixtures merely exercise that protocol. Continuous live video: live_provider.py uses an already-configured stream or separately authorized GPU resource; historical FlashHead Lite and a FlashHead Pro benchmark are present. Their existence does not mean either is running. Do not enable any hosted/cloud worker in the CPU local Sales profile.

## Sales document search
- The available Windows archive is Nancy_Sales_Master_Dataset_v1.zip. All 27 PDFs were indexed. Only pages with extractable content are in FTS; the two missing text pages have no image or PDF drawing commands. Full synthetic Sales text and retail examples are separate collections; numeric embeddings are not useful source facts and are not indexed. Raw call recordings and held-out tests are not included.
- Say "Find local sales notes about objection handling" in a local call for a reference number and page. The lookup output is handled locally, not sent to Groq or retained in the chat history. The PDF text is not read to the caller or promoted to public facts.
- The local CLI can search full excerpts and keep collections separate: `python -m tests.index_sales_archive search PATH_TO_INDEX "objection handling"`. Use `--kind synthetic_sales_examples` or `--kind retail_examples` on the full index. Build with `python -m tests.index_sales_archive build ARCHIVE INDEX --include-text`. The PDF extractor is a pinned optional local dependency (pypdf 6.6.2). The existing voice dependencies do not change.
- Indexing is retrieval preparation, not changing the Groq model weights. Private PDFs and third-party examples don't become approved product claims by being indexed. Each additional external-facing fact needs its source/date and owner review.

## Real-video handoff (paused by request)
Finish desktop/mobile voice and source checks first. A separate decision needs an approved likeness for animation, a chosen renderer (recorded smoke before streaming), a latency/quality check and explicit spend approval. Gesture training is deferred until Nancy is visible in a proper real-time render.
- Verified full on-device index: 27 PDFs, 100,000 synthetic Sales conversations, 44,884 retail examples, and 152,715 searchable chunks. Default reference speech intentionally uses the PDF-only index, so numeric tables and generic practice material cannot become product facts.

## Phase 2 execution plan: Sales answers before gesture work

1. Keep the full index searchable on Windows for source review. Never route raw PDFs, practice text or audio to the provider. Take a short fact only from a dated first-party source; review the card before an external pilot.
2. In customer calls, narrow the source facts to the product and question. Treat objection, demo and follow-up techniques separately from factual claims. Unknown pricing/integrations remain unknown.
3. For a first-turn, high-confidence exact FAQ, speak a cached, short, source-linked answer on the CPU. The caption links only to the fixed first-party source. Follow-ups, combined questions and requests clearly requiring context go through the existing Groq path.
4. Verify the explicit notes channel with a disposable private value and test that buyer turns do not open that index or send the value to the mocked provider. Keep a positive UCXO fact control and regress caller identity and cancellation.
5. Run the same synthetic WebSocket speech inputs before and after. On this laptop, digital forms went from 3.95 s to 1.01 s, UAvatar AI from 3.62 s to 0.96 s (both with source IDs), and the pricing/SAP question still used Groq at 2.74 s (baseline 2.96 s). The metric is end of input to first simulated playout acknowledgement. One trace per prompt/path, not microphone, browser, or percentile evidence. No GPU or paid service used.
6. Next gated check: use the real mic and browser with agreed first-party card review. Expand document coverage by reviewing sources one at a time, not by inserting the whole archive. For open questions, measure first chunk synthesis and interruption on fresh and follow-up turns before changing speech settings. No gesture or live renderer work as part of this phase.

Validation: 22 focused offline tests plus three measured synthetic voice prompts on each revision. Reproduce with tests.smoke_sales_grounded_voice against the already authorized, idle localhost backend.
