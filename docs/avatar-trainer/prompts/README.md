# The 18 prompts of the backend

The owner's file "The whole backend in 18 prompts" (25 December 2026), word for word, one file for each prompt. They replace the eight stages of the first kit.

- Do **one** prompt at a time, exactly as it stands: the one that is named. If none is named: the next open one in [../STATUS.md](../STATUS.md).
- When every line under "Done when" is true, report and go on with the next prompt without asking. The owner wants it so since 25 December 2026; the sentence "Do not start prompt ..." at the end of each prompt was written before that.
- Prompts 14 to 17 never start without the owner's place and limit, or their yes. Without that, not one rupee is spent.

| No. | Prompt | Where | Cost |
|---|---|---|---|
| [1](01.md) | The foundation | any device | ₹0 |
| [2](02.md) | The service | any device | ₹0 |
| [3](03.md) | Jobs, costs and the practice run | any device | ₹0 |
| [4](04.md) | The pages use the service | any device | ₹0 |
| [5](05.md) | Photos and checks | any device | ₹0 |
| [6](06.md) | Smart board, player and timeline | any device | ₹0 |
| [7](07.md) | Movement decisions and the live session | any device | ₹0 |
| [8](08.md) | Questions: listen, answer, go on | desktop | ₹0 |
| [9](09.md) | The desktop's own GPU: pictures and poses | desktop | ₹0 |
| [10](10.md) | Movements: from two pictures to a finished clip | desktop | ₹0 |
| [11](11.md) | The voice | desktop | ₹0 |
| [12](12.md) | Face and lips | desktop | ₹0 |
| [13](13.md) | AMD, Modal and RunPod, ready but not used | any device | ₹0 |
| [14](14.md) | First test on a rented GPU | any device | the owner's yes and a limit |
| [15](15.md) | The full training of Eitan | any device | the owner's yes and a limit |
| [16](16.md) | The live lesson, end to end | any device | the owner's yes and a limit |
| [17](17.md) | Online: classes on the website | any device | the owner's yes, for the server |
| [18](18.md) | The last check: everything end to end | desktop | ₹0 |

## Short prompts that always help

- **Go on:** Go on with the Avatar Trainer where we stopped. git pull --rebase, read docs/avatar-trainer/RULES.md and STATUS.md, take the next open prompt in docs/avatar-trainer/prompts and do exactly that one. If it needs a place and a limit from me, ask me first.
- **Show me:** Start the Avatar Trainer on this device as far as it is done. Tell me in simple Hindi, in Roman letters, which page to open and what I should see there. Change nothing.
- **Something is broken:** Something is wrong in the Avatar Trainer: [what I did, what I saw]. Find the cause first and show it to me with a test that fails. Then repair it, run all tests, and tell me in one sentence what it was. Do not start anything new.
- **Check again:** Look at prompt [number] of docs/avatar-trainer/prompts with fresh eyes. Try every line under "Done when" again, now. Give me a table: line, how you tried it, result. Repair what is missing. Do not go on with the next prompt.
- **I change the device:** I change to the other device now. Run the quick tests, commit and push, bring STATUS.md up to date. If there are private results that the other device needs, pack them with the export and tell me which file I have to copy and where.
- **Stop the rent:** Stop all rented GPUs of the Avatar Trainer now: python -m trainer gpu stop-all. Then ask every provider that we use for its list of machines, show me the answers, and tell me what was spent today.

## What is not in these prompts

1. The contents of the knowledge base. They get a plan of their own. Here is only the door for them (prompt 8).
2. Hebrew and Arabic. English is finished first. Voice and board grow later, together with native speakers.
3. The licence check by a lawyer before the first sale, above all for the model of the live face. Prompt 18 makes the list for it.

Only a test can answer two questions: whether people find the face real, and whether the live call stays smooth for 10 minutes. Prompt 14 answers both, with a small limit, before the full training.
