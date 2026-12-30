# Live call: licences, language model cost, LiveKit plan

Read on 29 December 2026. [page] = read at the link. [own estimate] = our own reading, sum or judgement. Nothing was installed or measured. This is not legal advice.

## 1. AVTR-1

**Three licences** ([component map](https://github.com/avaturn-live/avtr-1/blob/main/LICENSE.md)):

| Part | Licence | Company use |
|---|---|---|
| Weights, `scripts/` | AVTR-1 Community License | Free below USD 10 million revenue a year [page] |
| `src/avtr1_renderer/` (runs the model) | PolyForm Noncommercial 1.0.0 | "no commercial use of any kind, regardless of the licensee's revenue" [page] |
| `src/avaturn_live_streamer/` (live session) | PolyForm Noncommercial 1.0.0, patent notice | the same words [page] |

Weights, from the [model licence](https://github.com/avaturn-live/avtr-1/blob/main/LICENSE-MODEL.md):
- Revenue counts "all subsidiaries, affiliates, and companies under common Control ... collectively". [page]
- From USD 10 million a paid licence is needed. A breach costs the fee plus damages of "double the amount". [page]
- Hosting for others is allowed, if the use limits are passed on in our own terms (section 3a). [page]
- Attachment A, 5: no output without "expressly and intelligibly disclaiming that the ... content is machine generated". [page]
- Attachment A, 7: no imitation of a person without consent. [page]
- Attachment A, 12: not "to provide medical advice and medical results interpretation". [page]
- Attachment A, 20: no product that "directly competes with Licensor's commercial products" without a separate licence. [page]

**InsightFace** ([third-party notices](https://github.com/avaturn-live/avtr-1/blob/main/THIRD-PARTY-NOTICES.md)):
- The code is MIT. The trained models are "for non-commercial research purposes only". A company must buy a licence or replace them. [page]
- Two files: `insightface_det.onnx` (finds the face) and `landmark106.onnx` (106 points). [page]
- Loaded by [`avatar_loader.py`](https://github.com/avaturn-live/avtr-1/blob/main/src/avtr1_renderer/avatar_loader.py), which prepares the portrait: find face, points, crop. [page]
- Replaceable: the notices name MediaPipe. The [file list](https://github.com/avaturn-live/avtr-1/blob/main/src/avtr1_renderer/artifact_configs/v1.py) already fetches `blaze_face` and `face_mesh`. [page]
- The swap means new crop code and a check of the picture. It sits inside the noncommercial renderer, so it does not solve the main problem. [own estimate]

**Card and speed:**
- 25 frames a second, in pieces of 5 frames. Real-time factor: L40 2.4, A100 2.2, RTX 4060 Ti 1.2, RTX 3070 1.1, L4 0.99, RTX 4060 0.86 ([README](https://github.com/avaturn-live/avtr-1#2-performance)); L40S 2.81 ([project page](https://avtr-1.avaturn.live/)). [page]
- As frames a second (factor x 25): L40S about 70, L40 60, A100 55, RTX 4060 Ti 30, L4 just under 25. [own estimate]
- Memory: no figure found in the README or on the project page. Cards of 8 GB are in the table, so 8 GB seems enough for one call. [own estimate]
- Needs Linux, CUDA 12, TensorRT 10. Engines are built once per type of card. [page]

**Verdict: may not, as published.** The renderer and the streamer forbid commercial use at any revenue. Before use on a company website:
1. A written Renderer Commercial License, and a Streamer one if that part is used (hello@avaturn.me). [page]
2. A model licence too, if the whole group reaches USD 10 million. [page]
3. InsightFace licensed or replaced. [page]
4. A visible line that the avatar is made by a machine, the limits in our terms, consent of the person shown. [own estimate from Attachment A]

Ask a lawyer: (a) may we run the weights with our own renderer? The [renderer notice](https://github.com/avaturn-live/avtr-1/blob/main/LICENSE-RENDERER.md) says its patent licence "does not permit independent reimplementation"; (b) does talk about medical products touch point 12; (c) does our use compete (point 20); (d) group revenue.

## 2. SoulX-FlashHead

| Part | Licence |
|---|---|
| Code | Apache-2.0 ([repo](https://github.com/Soul-AILab/SoulX-FlashHead)) [page] |
| Model weights 1.3B | Apache-2.0 ([model card](https://huggingface.co/Soul-AILab/SoulX-FlashHead-1_3B), [answer of a collaborator](https://github.com/Soul-AILab/SoulX-FlashHead/issues/86#issuecomment-7005447864)) [page] |
| Wan 2.1 VAE (Pro) | Apache-2.0 ([Wan](https://huggingface.co/Wan-AI/Wan2.1-T2V-1.3B)). Same checksum as Wan's own file [page] |
| wav2vec2-base-960h | Apache-2.0 ([card](https://huggingface.co/facebook/wav2vec2-base-960h)) [page] |
| LTX-Video 0.9 VAE (Lite) | RAIL-M of Lightricks, only for the "Permitted Purpose" ([licence](https://huggingface.co/Lightricks/LTX-Video/blob/main/ltx-video-2b-v0.9.license.txt)) [page] |

- **Pro: may.** The card says: "If you only use Pro variant (VAE_WAN), the whole workflow is under Apache-2.0." Keep the licence texts and notices. The card's header says `license: other`, so save a copy of the card and the answer. [page; advice is own estimate]
- **Lite: may not, unless Lightricks agrees in writing.** Permitted Purpose is "for academic or research purposes only, and explicitly excludes commercialization". The card calls it "Open-RAIL-M", which sounds freer than the text. The VAE file has the same checksum as the one in the LTX repository. The [question about commercial use](https://github.com/Soul-AILab/SoulX-FlashHead/issues/88) has no answer from the makers. [page]
- Ask a lawyer: whether Lite on a website that sells is "commercialization". We read it as yes. [own estimate]
- Speed claimed: Pro 30.6 frames a second on one RTX 5090 with `FLASHHEAD_LOSSY_ACCEL=1`, 20.2 without ([README](https://github.com/Soul-AILab/SoulX-FlashHead)); 10.8 on one RTX 4090 ([card](https://huggingface.co/Soul-AILab/SoulX-FlashHead-1_3B)). Lite 96 on one RTX 4090. [page]
- One user measured on an RTX 5090, before that speed-up: Pro 16 frames a second and 9 to 11 GB; Lite 87 and 5 to 6 GB ([issue 6](https://github.com/Soul-AILab/SoulX-FlashHead/issues/6)). [page]

## 3. Groq, `openai/gpt-oss-20b`

- Price for a million tokens: input $0.17, cached input $0.09, output $0.36 ([model page](https://console.groq.com/docs/model/openai/gpt-oss-20b)). [page]

| Limit ([page](https://console.groq.com/docs/rate-limits)) | Free | Developer | Our need [own estimate] |
|---|---|---|---|
| Requests a day | 100 | 500,000 | 500 |
| Requests a minute | 10 | 1,000 | depends on calls at once |
| Tokens a minute | 8,000 | 250,000 | 960 a request |
| Tokens a day | 200,000 | none shown | 480,000 |

The Developer numbers stand in the source of the page, behind a switch. The account's own limits page decides. [page]
- Month: 50 x 10 x 30 = 15,000 requests; 13.5 million tokens in, 0.9 million out. [own estimate]
- Cost: $2.30 + $0.32 = **$2.62 a month, about Rs 249** at 95, before tax. Hidden reasoning tokens would add output: 200 more a request adds about $1.08. [own estimate]
- Free is not enough: 100 requests are 10 calls a day. Developer has about 1,000 times the room we need. [own estimate]
- **Counted by the server** (`python -m uav_backend.costs`, the laptop, 29 and 30 December 2026): 14 requests in 26 calls, about 1 in 2 calls. These calls were short and mostly about products, where a card answers without the language model. A visitor who only chats needs one request for each answer, up to 10 in a call of 2 minutes, so the estimate above stays the number to plan with: the free plan carries 10 such calls a day, and more when people ask about products. [measured; the rest own estimate]
- Without the language model a call goes on: products, companies, refusals and small talk are answered by the rules, everything else with "no confirmed answer". [tests]
- Developer needs a payment method: credit card, US bank account or SEPA. For India the bill comes at $1, $10, then every $100 ([billing](https://console.groq.com/docs/billing-faqs)). [page]

## 4. LiveKit on our own server

**Plan in ten lines** [own estimate, built on the linked pages]
1. Server: a separate `livekit-server` container (Apache-2.0) with its own config, on its own ports. The other project's 3478/udp, 7881/tcp and 50000-50100/udp stay untouched.
2. Ports: 7980/tcp signal (local only), 7981/tcp media over TCP, 7982/udp all media on one port, 3479/udp TURN, 5350/tcp TURN over TLS (local only), 30100-30200/udp relay. First check that they are free.
3. Web: a new name in Caddy, `wss://` to 127.0.0.1:7980. A room token of short life comes from our own backend.
4. Strict networks: TURN over TLS on 443, under a second name (see the first risk).
5. Agent: Python, LiveKit Agents, beside the backend. It dials out by WebSocket and needs no open port.
6. Listening: Silero for voice activity and turn detector `v1-mini`, both on the processor; our ear in `stt_node`.
7. Answer and voice: our own core in `llm_node`, our voice in `tts_node`. Rules and knowledge stay in one place.
8. Avatar: a GPU container at Modal joins the room as its own participant, gets the voice by `DataStreamAudioOutput` and sends picture and voice together with `AvatarRunner`, in H.264.
9. Browser: `livekit-client`; find the avatar by `lk.publish_on_behalf`; show a still picture and keep the voice if it is missing.
10. Switch: one server setting, `websocket` or `livekit`, default `websocket`. If joining fails, the page uses today's way.

**What the pages say**
- Ports can be set; one UDP port can carry all media ([ports](https://docs.livekit.io/transport/self-hosting/ports-firewall), [sample config](https://github.com/livekit/livekit/blob/master/config-sample.yaml)). Media over TCP "cannot be behind load balancer or TLS". Docker should use host networking ([deployment](https://docs.livekit.io/transport/self-hosting/deployment)). [page]
- Agents need no inbound port; 4 cores and 8 GB are the starting rule for 10 to 25 calls ([agents](https://docs.livekit.io/deploy/custom/deployments)). [page]
- `v1-mini` is "free to use in any context", knows English and Hindi, and takes 310 to 340 MB per loaded copy ([turn detector](https://docs.livekit.io/agents/logic/turns/turn-detector)). [page]
- Own avatar workers are supported in Python ([avatar](https://docs.livekit.io/agents/models/avatar)). H.264 can be set when a track is published ([publish](https://docs.livekit.io/transport/media/publish)). [page]
- [`AvatarRunner`](https://github.com/livekit/agents/blob/main/livekit-agents/livekit/agents/voice/avatar/_runner.py) sets no codec, so we must publish the track ourselves or extend it. [page; advice is own estimate]

**livekit-lite-avatar** ([repo](https://github.com/muhammaddevops/livekit-lite-avatar)): the code is Apache-2.0. The LiteAvatar face weights and gallery faces have "none stated", and "No licence means no permission by default". There is no public tool for an own face. Good as a pattern, not as our face. Its 3D style is free for companies. [page]

**Can Modal send WebRTC out?** Very likely yes, but no sentence promises it for normal functions.
- Modal has its own [WebRTC example](https://modal.com/docs/examples/webrtc_yolo) on a GPU: STUN "works on many networks"; for hard cases it names TURN. [page]
- For Sandboxes, outbound goes to any public address, and IP routes suit "non-TLS traffic, including UDP" ([policies](https://modal.com/docs/guide/outbound-policies)). [page]
- Modal's [LiveKit article](https://modal.com/blog/livekit-modal) has a GPU avatar container that "joins the LiveKit room". It says nothing on UDP or TURN. [page]
- Our server has a public address, so the container only dials out. First test: one container, one test picture, look at the chosen path. [own estimate]
- If UDP fails: media over TCP 7981, then TURN over TLS. If all fail: frames by WebSocket to a small publisher on our server, or another GPU host. [own estimate]

**Cost in work** [own estimate; sizes, no days]: server, Caddy and tokens: small. Agent with our ear, core and voice: medium. Avatar worker with sync, interruption and H.264: large. Browser and switch: medium. Tests on phones, office networks and with several calls: medium.
Running cost [page: [prices](https://modal.com/pricing), [regions](https://modal.com/docs/guide/region-selection), [egress](https://modal.com/docs/guide/network-egress-billing)]: L40S $0.000553 a second (about $1.99 an hour). A narrow region such as India costs 1.75 times. Egress has 1 TiB a month included, then $0.04 a GiB.

**What could go wrong** [own estimate where no link]
- **Port 443.** LiveKit tells browsers `turns:<name>:443`, fixed in the [source](https://github.com/livekit/livekit/blob/master/pkg/service/roommanager.go) [page]. Caddy already holds 443. We need [caddy-l4](https://github.com/mholt/caddy-l4), which means a new Caddy build that also serves other sites, or a second IP address. Start without it.
- The installer of LiveKit brings its own Caddy and standard ports. Never run it on this server.
- Cold start of the GPU: the voice starts first, the face comes later.
- Pro reached 25 frames only on an RTX 5090. Modal lists no RTX 5090; the nearest is RTX PRO 6000 at $0.000942 a second (about $3.39 an hour). Test its speed first.
- Voice activity, turn detector, ear, voice and media share one processor. Measure with several calls.
- Distance between caller, server and GPU adds delay. Keep them in one part of the world.

**Could not find or open:** AVTR-1's card on Hugging Face (asks for a login; the GitHub licence files were read), memory use of AVTR-1, a clear Modal sentence on UDP from functions. The price row was read on Groq's model page, not on groq.com/pricing.

## 5. The start of the GPU at Modal: measured, and what could make it faster

Seconds from the start to the picture, one RTX PRO 6000, models and compiled code kept in the Volume (ledger of the server, 29 and 30 December 2026) [measured]:

| Start | Whole | App | Container | Unpacking | Loading | Ear and voice (beside the rest) | Warming up | Clips |
|---|---|---|---|---|---|---|---|---|
| first of all, nothing kept yet | 726 | 10 | 9 | 0 | 20 | 68 | 670 (compiling) | 0 |
| five starts after it | 185, 262, 192, 224, 235; middle 224 | 9 to 13 | 6 to 44 | 6 to 11 | 13 to 24 | 63 to 91 | 130 to 175 | 4 |

- **Warming up is two thirds of the wait and of the price.** From the next start on the server notes its two parts (`warming` and `recording`) one by one.
- A lone call of 2 minutes: 0.31 to 0.36 dollars. Six calls in a row in one container were not run.
- **Modal's memory snapshot with GPU** could keep the warmed-up state. It is marked alpha, and it works only for a deployed app, not for the way we start now (`app.run()`). How much it saves for this model is not known; it needs a test that costs money, so it waits for the owner's yes. [Modal's pages; not tried]
