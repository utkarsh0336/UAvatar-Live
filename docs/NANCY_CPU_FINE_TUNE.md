# Nancy Sales local CPU tuning experiment

Existing Sales calls continue using the source-grounded lookup and Groq fallback. They are not switched to experimental weights. The historical Sales archive remains indexed locally; old PDFs, long synthetic CSV, reference examples, private speech and held-out tests are not stuffed into weight training. The user confirmed training consent; individual restrictions in v4's source and permission manifests still need reconciliation before human clip use. No user data is uploaded to the public base-model or package endpoints.

## CPU language model

Public base: [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct), Apache-2.0, revision 12fd25f77366fa6b3b4b768ec3050bf629380bac. Downloaded data is only the public model and dependencies; loading is local-only, no remote code and safetensors required. Separate environment, CPU only, loopback status page. Use tests.train_nancy_cpu_lora with the private reviewed subset from v4. Only bounded original fictional Sales exchanges and original behavior cards are used. Product facts are kept separately in retrieval; v4 candidate claims are not promoted. Keep a separate file of reference answers on eight unseen skill tests; train with assistant token loss only, rank-4 LoRA on attention projections, at most 36 updates. Compare before/after held-out loss plus two greedy guardrail checks. An improved score on eight items does not establish readiness; do not deploy without larger independent review.

## Synthetic gesture cue probe

Run tests.train_nancy_synthetic_cues for a CPU-only ridge probe on NS-F01 and NS-F02 then test on the entirely separate NS-F03 scene. Both camera views of one scene stay in the same split. This predicts five authored scalar controls, not a real hand/body pose, face image or Nancy likeness. On 375 held-out ticks, mouth-open RMSE improved from 0.33721 to 0.19094; gesture scalar worsened from 0.32636 to 0.35659. Not deployed.

## Human motion gate

v4 has 102 reference-video entries and 17 synthetic/test entries. Its commercial-human training allowlists are empty and some source notices explicitly permit reference/evaluation only. Require a per-clip source/license and participant/likeness release record that covers commercial AI avatar training; do not infer usable synchronized paired footage from disparate videos. Author's permission and depicted participants' release are distinct. Train/eval scenes and views cannot leak across splits. Current FlashHead wiring lacks hand/torso motion control, independent of clearance. No human source video entered this experiment.

## Run results

Verified the SHA-256 of the pinned public base against the publisher's LFS metadata. The Windows CPU run completed 36 LoRA updates from 38 eligible authored pairs; 230,400 trainable adapter parameters. On eight holdout cases, average assistant-token negative log likelihood went from 3.4810 to 3.2165. This is limited reference-match evidence, not an accuracy percentage. The adapter was saved outside Git (937,056 bytes). In fresh generation checks, it failed to give a clear durable booking limitation, instead referring to availability at the specified time; its separate integration/pricing answer was incomplete at the configured generation limit. Existing Nancy remains on its verified factual route. No app deployment. No GPU, remote training, or upload of source text.

Progress is available on the Windows computer at http://127.0.0.1:5176/ . The Codex in-app browser action did not connect; opening this URL manually on the same machine works. A private local rights reconciliation CSV has 102 blank evidence/review rows; the archive clips' restrictive reference status was not changed.

## Second CPU pass: release decision

Continued the first adapter for 79 updates (38 prior pairs replayed and 41 new authored behavior examples) against a separately frozen 14-prompt generation suite. No validation prompts were trained on. The strict automatic screen passed 0/14 on v1 and 5/14 on v2; this is not overall accuracy. Improved handling of direct pricing and SAP questions, and two general product explanations. Still failed booking (0/3), combined pricing/integration (0/2), refusals (0/2) and live AI identity (0/1). Review of the actual text found that v2 invented an unverified Oracle incompatibility and did not reliably acknowledge refusals. The screen is intentionally conservative: it also rejected some hedged but safer booking statements. No replacement of the current call provider. New adapter and case-level private scores are saved separately on the PC. Next engineering work: handle explicit actions/objections in the trusted policy layer, broaden independent paraphrase and multi-turn tests, and only test a larger local draft model if the CPU time budget allows. Never make small-model outputs the sole authority for offers or product facts.

## Repeated CPU evaluation and call fixes

The original 14 generation checks were rerun without editing the prompts or grader. An additional 24 paraphrase challenges were frozen before the run and excluded from gradient updates. The same base, prompt and greedy decoding were used for all open-generation adapters. Each new pass used 105 authored boundary pairs and 38 authored practice pairs; no held-out prompts, private call audio, third-party footage or raw archive rows. Run on CPU with the pinned local base and HF/Transformers offline mode. Checkpoints and reports are outside the repo. None of the learned variants changes the live service.

Separately, the local call now routes explicit requests to book or report booking, no-outreach requests, combined price/integration questions and AI identity questions to short, source-bounded answers without a provider round trip. UCXO's established speech spellings are normalized. This is a call-policy improvement, not a fine-tune score. Chrome with synthetic caller media exercised identification, booking, refusal, knowledge citations, interruption and camera/mic controls. Physical phone acceptance, owner approval of product facts, and real animated video are not established by these checks.

| Generator checkpoint | Original 14 | Additional 24 |
| --- | ---: | ---: |
| v2 rerun | 5/14 | 5/24 |
| v3 | 3/14 | 8/24 |
| v4 | 7/14 | 12/24 |
| v5 | 12/14 | 20/24 |
| v6 (booking-focused repair) | 10/14 | 18/24 |

At v5, two booking paraphrases still produced price/meeting answers; the additional suite also contained a truncated overview and an off-topic document reply. The policy-backed path (using the real Conversation class, a synthetic finalized transcript and a provider fixture only for unhandled cases) was separately 14/14 and 24/24 on the now-known cases. On a more distant 16-prompt probe it routed and passed 4/16 locally; the other 12 lacked a targeted local answer or went to the provider fixture. That probe did not grade real Groq answers. The known cases are regression evidence, not evidence of general reliability. v6 replayed a smaller mix with extra original cases on actual versus reported booking; it regressed on both suites relative to v5 and was rejected. Keep v5 unchanged as the best open-generation experiment and retain the safer runtime policy.

An alternative CPU adapter classified intent and selected a fixed approved response instead of generating text. Three rounds scored 5, 9, and 10 out of 14, and 7, 15, and 15 out of 24. The final round got 11/16 on the separate transfer questions. Forced-choice routing also assigned a Sales label at 90% or higher to 2/16 out-of-scope prompts, so it is not safe to replace the current routing. Leave all adapters in the experiment directory. No paid compute, GPU, remote training, Git pushes or app deployment occurred.

## Phase 2 closeout: balanced v7 and contrast v8

CPU-only authentic LoRA updates using the pinned SmolLM2 base, original authored dialogues and no raw archives or public video. The regression, transfer and challenge cases were excluded from weight training. Raw v7 preserved 12/14 on the original suite and improved variants to 21/24. On the 18 separately frozen stress prompts, v5 scored 13/18 and v7 scored 16/18. On a further twelve mixed and ambiguous utterances, v7 scored 9/12. v8 reached 12/14, 21/24, 13/18, and 8/12 respectively, so it was rejected. A small local adapter is not a substitute for verified prices, capabilities or workflow limits. Keep v7 preserved as the best generator experiment, never in the working call without broader acceptance. Groq weights were not fine-tuned; the local experimental weights are separate. No GPU or RunPod ran.
