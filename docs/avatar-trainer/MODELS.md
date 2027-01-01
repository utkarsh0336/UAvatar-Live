# The models: decided on 29 December 2026

The owner's word of 29 December 2026: decide all models that are used from now on; what counts most is that a live class feels as if a real person taught it.
This list is that decision. It replaces the model names in older papers. Each part has **one** model and **one** substitute, so nobody searches again: if a model fails its proof below, the substitute gets the same proof. A new model comes in only with the owner's word.

**Later on the same day the owner added:** AptAvatar is "to be tested", not final, and FlashTalk stays in place until the judges pass it; the full terms of Vidu S3 are below, and the owner decides about it; the label "AI teacher" is on the screen all the time.

"Decided" is not "proven". Proven means that three judges, who do not know what is new, take it for real (or the measure named here). The column "Today" says how far each part is.

## The list

| Part | Model | Licence, read on the page on 29 December 2026 | Today | Substitute |
|---|---|---|---|---|
| Pictures of the poses | FLUX.2 [klein] 4B | Apache 2.0 | works | none needed |
| Look add-on: same face, same clothes | ai-toolkit with FLUX.2 [klein] 4B Base | MIT, weights Apache 2.0 | not built (`look.train`) | none |
| Clips with little movement: waiting, writing | Wan2.2 I2V A14B, the whole model | Apache 2.0 | **proven** for `wait_1` and `write2_1` | none needed |
| Clips with large movement: turning, pointing, looking back, arm up and down, stepping aside | **new:** Wan2.2-VACE-Fun-A14B, led by the video of a real adult | Apache 2.0 | built on 1 January 2027, never tried with the real model | SteadyDancer-14B with a short bridge of Wan 2.2 at its end |
| Speaking films of the known sentences: face, hands and upper body together | SoulX-FlashTalk-14B stays in place. **To be tested:** AptAvatar | FlashTalk: Apache 2.0. AptAvatar: Apache 2.0 for the code, **the weights are not confirmed** (below) | FlashTalk works, none of nine films passed; AptAvatar not tried | LongCat-Video-Avatar 1.6 (MIT) |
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

1. **He teaches what is known:** the speaking films (FlashTalk today). One model makes face, lips, hands and upper body, so there is no seam. They are made before the class.
2. **He goes to the board, points, writes, waits:** the clips (Wan2.2, VACE-Fun). The browser draws the writing.
3. **A student asks:** the ear hears, the answer comes from the approved books, his own voice says it, the live face (FlashHead Pro) shows it in the close-up. Only this part is made live.
4. **He is an AI, and everybody sees it:** the label "AI teacher" is on the picture the whole time, in full screen too, and in every film that leaves the page. Asked, he says it as well (RULES.md, "Honest"). Looking real is the goal; saying that he is a real person is not.

## Why AptAvatar is tested, and why VACE-Fun comes first

**Speaking films: AptAvatar against SoulX-FlashTalk.** Nine films of FlashTalk were judged, none passed: teeth, fingers, and the same opening of the hands again and again.
- AptAvatar takes a motion text with ranges of pictures ("from 0 to 20 the right hand rises, from 25 to 45 it closes"), so each sentence can get its own gesture.
- Its [paper](https://arxiv.org/abs/2607.24013) says FlashTalk "produces limited motion"; ten people chose AptAvatar in 62 % of cases, FlashTalk in 20 %, LongCat 1.5 in 18 %. That is the makers' own test.
- In the [paper of another maker](https://arxiv.org/abs/2612.05429) (Vidu S3, December 2026), judged by a program, it stands a little above LongCat 1.6 for speech: 4.18 to 4.11 of 5.
- It needs two steps where FlashTalk needs four, and it uses the same reader of the sound (`speaking-ear`).

**The licence of its weights is not confirmed (looked at again on 29 December 2026).**
- For it: a LICENSE file with the text of Apache 2.0 lies beside the weights on Hugging Face, and the README there says "This repository is released under the Apache License 2.0".
- Against it: the page of the model declares no licence, ModelScope shows none either, and the same README says that "model weights ... may be released under separate terms".
- Two people asked the makers ([GitHub, 15 August](https://github.com/TaoLiveAIGC/AptAvatar/issues/1); [Hugging Face, 28 July](https://huggingface.co/TaoLiveAIGC/AptAvatar/discussions/1)). No answer stands there. Other models of the same makers do declare theirs, some Apache 2.0, some "other".
- So nothing of it is downloaded and no money is spent. `trainer/store.py` refuses it until its page says "apache-2.0", or until `licence_said` in `trainer/data/models.json` holds the link to the makers' written answer.
- If no answer comes, LongCat-Video-Avatar 1.6 (MIT on its page) gets the same proof.

**Large movements: VACE-Fun before SteadyDancer and Wan-Animate-2.** `finish.py` wants the first and the last picture on the poses.
- Wan-Animate-2 takes neither of them, SteadyDancer only the first. The interface of VACE takes both, and a video of poses between them.
- It was trained with 81 pictures at 16 a second, as our clips are.
- That it follows the poses **and** keeps both ends in one run is read from the code of diffusers, not tried.

## Vidu S3 Avatar: the owner decides

It makes the **whole body live**, with movements on request, and is first in its makers' own test of speaking avatars (4.60 of 5; AptAvatar 4.18). The paper that was reviewed on 29 December said that no open model can do this today; that is not right any more. Its [licence](https://huggingface.co/GensPI/Vidu-S3/blob/main/LICENSE) (Vidu S3 Community Model License of 6 December 2026) was read in full. It is not Apache or MIT:

| Term | What it says | What it means for the classes |
|---|---|---|
| Four territories are shut out (I.6, V.1a) | no use in the **European Union, the United Kingdom, the United States and the Republic of Korea**, unless the makers allow it in writing | Israel and India are allowed. No class for a school or a student in the four, and no rented card that stands there |
| 1 million dollars (I.8, II.6, IV.2) | when all sales of products that use it, those of affiliated companies too, pass **USD 1,000,000 a year**, the makers must be told and must allow it in writing before it goes on; they may ask for fees | free below that; above it the price is open |
| The name in the product (IV.5) | "**Vidu S3**" stands prominently in the user interface of every commercial product | on the page of the class, beside "AI teacher" |
| Chinese law (IX) | the law of the People's Republic of China; disputes go to arbitration in **Beijing**, and its award is final | a dispute would be costly for a small company |
| Everybody down the line (IV.3, IV.4) | schools and resellers must be bound to the same terms; a breach by one of them counts as ours | a clause in every contract with a school |
| Its marks stay (V.1j) | signs and hidden marks that say "made by AI" may not be removed | fits our own rule |
| Education (V.1e) | no automatic decisions about a person's education without human oversight | marks and reports stay with the human teacher, as they are now |
| Pictures and films (IV.7, V.1f) | may not train any other model | what it films of Eitan may not go into another add-on |
| Hosted service (IV.6) | security, a way to report abuse, regular reviews | small work |
| A lawsuit (VI.3) | whoever sues over rights in it loses the licence, and we stand in for claims of others against the makers | for the lawyer |
| Its reader of texts (V.4) | T5Gemma, under Google's Gemma terms, also for those who use our service | one more set of terms |
| When it binds (VIII.1) | **from the first download on** | nobody downloads it before the owner has decided |

If the owner says yes, it is tried for the answers first (proof 1 in the table below shows what it has to beat), on a card outside the four territories.

Not in the list for other reasons: [SenseNova-Realita](https://huggingface.co/sensenova/SenseNova-Realita-V1.0) (whole body live; made from MiniMax H3, whose licence shuts out the same countries). **SoulX-LiveAct** (weights Apache 2.0, 20 pictures a second on two H100) has no licence for its code; users have asked, no answer stands there. **LiveAvatar** (Apache 2.0) needs five cards. AptAvatar live on several cards is an idea for later, if its films pass.

## The proof, in this order

| # | What | Passed when | Needs first |
|---|---|---|---|
| 1 | Live face with the faster way, voice and answers beside it | 25 pictures a second for ten minutes, lips within 0.1 s, no judge sees a difference to today's face | code, the owner's yes with a limit |
| 2 | Three sentences as films with AptAvatar, the same that failed with FlashTalk | all three judges take them for real | **the licence of its weights confirmed**, code, the owner's yes with a limit |
| 3 | Turning, pointing, looking back with VACE-Fun | all three judges, and no join jumps | a video of a real adult with a signed form of their own, code, the owner's yes |
| 4 | Twenty sentences each in Hebrew and Arabic | native speakers call them fit for a class | the check of a voice repaired: it keeps only a to z, so a Hebrew sentence scores 100 % even when nothing was heard |

## Not verified

- None of the new models was tried with Eitan. Their claims are the makers' own, except where another source is named.
- The speed of AptAvatar on our card, and of the ears on the card beside voice, answers and face.
- Films, clips and the live face come from three models: they may differ in colour and sharpness.
- Before the first sale a lawyer reads the licences (STATUS.md, prompt 18).
