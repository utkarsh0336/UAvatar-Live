# What the avatars know, and how they answer

Jarvis, Nancy and Sofia share the same knowledge. The code is here; the knowledge itself is private and never goes into git.

## The parts

| File (private, one folder for each company) | What it holds |
|---|---|
| `cards.json` | single facts, one sentence each, with the source and a second wording |
| `talks.json` | prepared answers to whole questions: ways of asking, follow-ups, three wordings, steps that go deeper, what fits next. A single fact that is found by whole questions (`fact-…`) has one or two wordings |
| `spoken.json`, `intro.json`, `nothing.json` | only for the training: how people really ask, which answer opens a product, and what no answer fits |
| `learned.npz` | what was learned from all of that. It belongs to exactly these prepared answers; when they change it is left out until it is made again. New names on the cards need no new training |

## How a question finds its answer

1. **Rules first:** somebody who is hurt, a patient, a price, a delivery date, stock, a comparison with another maker. These never get a guess.
2. **The prepared answer**, found by words (`talks.py`) and by experience (`learned.py`: about 1 ms, no language model, no network). What is talked about counts, so "how many in a box" stays with its product.
3. **The card** with the single fact.
4. Only when nothing is sure: the language model gets a short list of at most six prepared answers and may name one by its number. It never writes a fact itself, and a number that is not on the list is not spoken.

**Two questions in one line** ("What is A, and how do I store it?") get the beginning of both answers. When only the first is known, the avatar says so about the other one. A question of a person who is hurt or ill is never lost behind another one.

**A line without a name** ("can I stop it in between?") belongs to the product that is talked about. An answer about another product needs far more to speak for it; else the language model gets the short list.

**Names as the ear writes them.** A made-up name often comes out of the speech recognition as other words ("you CXO" for UCXO). Such forms stand among the `names` of the card. They are found by letting made-up voices say every name and reading what the ear writes.

Asked once more, the avatar uses another wording and goes one step deeper; what was told is not told again as new. "Say it in other words" brings the same answer in the wording that was not used yet. Answers are always in English.

**Sofia** asks the same core. Her prepared lines about the website come first, then the answers about the companies. Before she says that she does not know something she looks once more in the prepared answers, also when nobody named a company (`Company.rest`, only from 0.56 on). On a server without her voice (`SOFIA_VOICE_DIR` empty) she says recorded sentences only: an answer whole or not at all, because the missing sentence could be the one that limits the others.

## Making it anew

```
python -m uav_backend.learned <folder> <company> <company>      # about four minutes on the laptop, two processor cores
python -m uav_backend.sofia_live speak                          # lays Sofia's first sentences ready in her voice
```

The training runs four times with the lines in other orders and keeps the mean. One turn alone moved the result of the same questions by up to nine of 140.

## Rules for the texts

- Only what stands in the owner's papers. What two papers say differently is not said, and goes on the owner's list.
- No price, stock, delivery date or advice for a patient. No certificate that is not confirmed.
- A concept is called a concept.

## Tests

`tests/test_talks.py`, `tests/test_learned.py`, `tests/test_sofia_company.py`, `tests/test_brain_topics.py`, all with made-up companies. The exams with the real knowledge stay private.
