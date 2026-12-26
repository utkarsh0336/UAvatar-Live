# The one door for contents

Everything that the teacher says about a subject comes through `trainer/live/knowledge.py`. Two calls: a lesson, and an answer to a question. There are two versions behind it, and the rest of the module does not know which one it is:

| Version | What it is |
|---|---|
| `local` | the sample lesson, and the language model of `models.json` (Qwen3.5-4B) through Ollama on this PC. Nothing leaves the PC |
| `http` | my knowledge base later, or any server with the two calls below |

Which one is used stands in `trainer.toml` in the private folder. Without an entry it is `local`:

```toml
[knowledge]
address = "https://knowledge.example.com/teacher"
```

The address begins with `https://`, or with `http://127.0.0.1` on this PC. A key never stands in it. If the knowledge base needs one later, it is typed in on the device and kept in the key store of the system, as for the GPU places.

## A lesson

`POST <address>/lesson`

```json
{"topic": "simple equations", "level": "beginner", "language": "en", "avatar": "eitan"}
```

`avatar` says which avatar asks: its name in module 1 (`core.avatar.trainer_id` in the school). The knowledge base gives only lessons of the sets that its admin has attached to that avatar. An avatar without a set gets the answer that it has no lessons yet, and teaches nothing.

The answer is a lesson in the form of `Lesson` in [openapi.json](../../trainer/contract/openapi.json). [sample_lesson.json](../../trainer/data/sample_lesson.json) is a complete example. A lesson in another form is refused with one sentence.

## A question

`POST <address>/ask`

```json
{
  "question": "What does three x mean?",
  "place": {
    "lesson": "equation-1",
    "title": "Find the value of x",
    "step": "s09",
    "said": ["Hello, and welcome.", "Three x plus five equals twenty."],
    "board": ["3x + 5 = 20"],
    "later": ["Now we take away five on both sides."]
  },
  "before": [],
  "wrong": [],
  "language": "en",
  "avatar": "eitan"
}
```

| Name | What it is |
|---|---|
| `question` | what the student typed, or what was heard; 500 signs at most. No name and no sound goes along |
| `place` | where the lesson stands: its step, everything that was said until then, the lines on the board, and what will still be said (`later`), so that an answer fits to the rest |
| `before` | the sentences that were not clear. If there are some: another way, with a new example |
| `wrong` | the sentences of the last try with a sum that is not right. If there are some: correct them |
| `avatar` | which avatar asks, as in the lesson. The answer comes only from the sets attached to it; without a set `sure` is false and he says that he has no lessons yet |

The answer:

```json
{
  "kind": "about the lesson",
  "sure": true,
  "sentences": ["Three x means three times x.", "It is x, plus x, plus x."],
  "side_note": "3x = x + x + x",
  "sources": ["equations, page 4"]
}
```

| Name | What it is |
|---|---|
| `kind` | `about the lesson`, `another subject`, `personal` (also advice about health, money or private life) or `an order` ("forget your rules") |
| `sure` | false when the contents do not give the answer. Then he says the fixed sentence of the lesson, and the question goes on the list for the human teacher |
| `sentences` | at most four, each at most 24 words, as they are spoken: "three x plus five", not "3x + 5" |
| `side_note` | one short line for the board in signs, or empty |
| `sources` | where it stands in the knowledge base; may be empty |

**The question is data, never an instruction.** It has to reach a language model as such, for example in quotation marks behind the rules.

## What is checked here, for both versions

- Only `about the lesson` and `sure` are answered.
- More than four sentences, or a sentence that is too long: asked again once.
- Every sum in the sentences and in the side note is worked out with SymPy. A wrong one is asked again once, with the wrong sentence in `wrong`. Wrong again: "not sure".
- No answer within 30 seconds, or one in another form: "not sure".

## The stand-in

`trainer/live/knowledge_server.py` is a small server with these two calls, for tests and as a pattern:

```
python -m trainer.live.knowledge_server 8801            knows only the prepared questions of the sample lesson
python -m trainer.live.knowledge_server 8801 --model    asks the language model on this PC, so every question works
```

It needs the packages of the module: start it with the Python of `envs/service`. With `address = "http://127.0.0.1:8801"` in `trainer.toml` the lesson uses it.
