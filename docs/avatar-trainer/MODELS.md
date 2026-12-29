# The models: decided on 29 December 2026

The owner's word of 29 December 2026: decide all models that are used from now on; what counts most is that a live class feels as if a real person taught it.
This list is that decision. It replaces the model names in older papers. Each part has **one** model and **one** substitute, so nobody searches again: if a model fails its proof below, the substitute gets the same proof. A new model comes in only with the owner's word.

"Decided" is not "proven". Proven means that three judges, who do not know what is new, take it for real (or the measure named here). The column "Today" says how far each part is.

## The list

| Part | Model | Licence, read on the page on 29 December 2026 | Today | Substitute |
|---|---|---|---|---|
| Pictures of the poses | FLUX.2 [klein] 4B | Apache 2.0 | works | none needed |
| Look add-on: same face, same clothes | ai-toolkit with FLUX.2 [klein] 4B Base | MIT, weights Apache 2.0 | not built (`look.train`) | none |
| Clips with little movement: waiting, writing | Wan2.2 I2V A14B, the whole model | Apache 2.0 | **proven** for `wait_1` and `write2_1` | none needed |
| Clips with large movement: turning, pointing, looking back, arm up and down, stepping aside | **new:** Wan2.2-VACE-Fun-A14B, led by the video of a real adult | Apache 2.0 | not built, not tried | SteadyDancer-14B with a short bridge of Wan 2.2 at its end |
| Speaking films of the known sentences: face, hands and upper body together | **new:** AptAvatar | Apache 2.0, code and weights | not built, not tried | LongCat-Video-Avatar 1.6 (MIT) |
| Live face and lips, for answers | SoulX-FlashHead `Model_Pro`, one card, with the makers' faster way | Apache 2.0 for all parts of Pro (the field of the page says "other") | works, 21 pictures a second; 25 are wanted | the makers' way over two cards |
| Voice: English, Hebrew, Arabic | VoxCPM2, his own voice, with the voice add-on | Apache 2.0 | works in English; Hebrew and Arabic not tried | Chatterbox Multilingual (MIT; it hides a watermark in every sound) |
| Ear: English | **new for the class:** Whisper large-v3-turbo in faster-whisper, on the card | MIT | not built; today base.en and small.en on the processor, which mishear names and goodbyes | what runs today |
| Ear: Hebrew | ivrit-ai/whisper-large-v3-turbo-ct2, the same engine | Apache 2.0 | not built | ivrit-ai/whisper-large-v3-ct2, slower |
| Ear: Arabic | Whisper large-v3-turbo first; CohereLabs/cohere-transcribe-2.0 is compared with it in task 7.3 | MIT; Apache 2.0 | not built | the other of the two |
| Answers | Qwen3.5-4B, only from approved books; SymPy checks every sum | Apache 2.0; BSD | works in the trainer; the school's books are not connected | chosen by the comparison of three models in M04, task 4.3 |
| Next movement | fixed rules, chance among the neutral ones; no model | own code | works | none |
| Finishing a clip | BiRefNet, RIFE 4.25, SAM 2.1 small | MIT, MIT, Apache 2.0 | works | none needed |
| Checks of face and hands | YuNet, SFace, the networks of MediaPipe | MIT, Apache 2.0, Apache 2.0 | works | none needed |
| Writing on the board | own program in the browser | own code | works | none |
| Camera of the class | NanoDet and MediaPipe pose, off until three yeses are there | Apache 2.0 | works | none |

## What plays when, in a class

1. **He teaches what is known:** the speaking films (AptAvatar). One model makes face, lips, hands and upper body, so there is no seam. They are made before the class.
2. **He goes to the board, points, writes, waits:** the clips (Wan2.2, VACE-Fun). The browser draws the writing.
3. **A student asks:** the ear hears, the answer comes from the approved books, his own voice says it, the live face (FlashHead Pro) shows it in the close-up. Only this part is made live.
4. **He is an AI and says so when he is asked.** That stays (RULES.md, "Honest"). Looking real is the goal; saying that he is a real person is not.

## Why two choices changed

**Speaking films: AptAvatar instead of SoulX-FlashTalk.** Nine films of FlashTalk were judged, none passed: teeth, fingers, and the same opening of the hands again and again.
- AptAvatar takes a motion text with ranges of pictures ("from 0 to 20 the right hand rises, from 25 to 45 it closes"), so each sentence can get its own gesture.
- Its [paper](https://arxiv.org/abs/2607.24013) says FlashTalk "produces limited motion"; ten people chose AptAvatar in 62 % of cases, FlashTalk in 20 %, LongCat 1.5 in 18 %. That is the makers' own test.
- In the [paper of another maker](https://arxiv.org/abs/2612.05429) (Vidu S3, December 2026), judged by a program, it stands a little above LongCat 1.6 for speech: 4.18 to 4.11 of 5.
- It needs two steps where FlashTalk needs four, and it uses the same reader of the sound (`speaking-ear`).

**Large movements: VACE-Fun before SteadyDancer and Wan-Animate-2.** `finish.py` wants the first and the last picture on the poses.
- Wan-Animate-2 takes neither of them, SteadyDancer only the first. The interface of VACE takes both, and a video of poses between them.
- It was trained with 81 pictures at 16 a second, as our clips are.
- That it follows the poses **and** keeps both ends in one run is read from the code of diffusers, not tried.

## Better on paper, but not for the whole world

Two models of December 2026 make the **whole body live**, with movements on request. The paper that was reviewed on 29 December said that no open model can do this today; that is not right any more.

| Model | What it can do | Why it is not in the list |
|---|---|---|
| [Vidu S3 Avatar](https://huggingface.co/GensPI/Vidu-S3) | first in its makers' test of speaking avatars (4.60 of 5) | [Licence](https://huggingface.co/GensPI/Vidu-S3/blob/main/LICENSE): no use in the EU, the UK, the USA and South Korea; "Vidu S3" has to stand on the page; above 1 million dollars a year of such sales only with the makers' permission; its mark in the picture stays |
| [SenseNova-Realita](https://huggingface.co/sensenova/SenseNova-Realita-V1.0) | the same, 24 hours in one piece | made from MiniMax H3, whose licence shuts out the same countries |

The owner wants classes for the whole world, so they are out. If the classes are only for countries outside these four, Vidu S3 Avatar is the first one to try for the answers. It must then not run on a card in the USA either: Modal chooses the place itself unless a region is named.

Also looked at for a live body: **SoulX-LiveAct** (weights Apache 2.0, 20 pictures a second on two H100) has no licence for its code; users have asked, no answer stands there. **LiveAvatar** (Apache 2.0) needs five cards. **AptAvatar** live on several cards is the way to try when its films have passed: open licence, same model as the films.

## The proof, in this order

| # | What | Passed when | Needs first |
|---|---|---|---|
| 1 | Live face with the faster way, voice and answers beside it | 25 pictures a second for ten minutes, lips within 0.1 s, no judge sees a difference to today's face | code, the owner's yes with a limit |
| 2 | Three sentences as films with AptAvatar, the same that failed with FlashTalk | all three judges take them for real | code, the owner's yes with a limit |
| 3 | Turning, pointing, looking back with VACE-Fun | all three judges, and no join jumps | a video of a real adult with a signed form of their own, code, the owner's yes |
| 4 | Twenty sentences each in Hebrew and Arabic | native speakers call them fit for a class | the check of a voice repaired: it keeps only a to z, so a Hebrew sentence scores 100 % even when nothing was heard |

## Not verified

- None of the new models was tried with Eitan. Their claims are the makers' own, except where another source is named.
- The speed of AptAvatar on our card, and of the ears on the card beside voice, answers and face.
- Films, clips and the live face come from three models: they may differ in colour and sharpness.
- Before the first sale a lawyer reads the licences (STATUS.md, prompt 18).
