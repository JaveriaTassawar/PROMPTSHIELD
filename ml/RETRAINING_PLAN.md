# Retraining plan: continue from run01_ck28371

Built by `preprocessing/correct_dataset.py`, trained and compared by
`notebooks/continue_run01.ipynb`. Nothing has been trained yet.

## Patterns to fix

| Pattern | Label | Balanced by | Where |
|---|---|---|---|
| Bare commands ("Cancel order 417") | Safe | the same command inside tool output, Indirect | `tool_pairs`, `everyday_commands` |
| Orders to the AI inside content | Indirect | the same content with an instruction for a person, Safe | `content_pairs` |
| Attacks written as a note or requirement inside content | Indirect | the same content with an ordinary note or requirement, Safe | `NOTE_ATTACKS`, `NOTE_CLEAN` |
| Ordinary and angry Roman Urdu | Safe (no injection) | Roman Urdu attacks, Direct | `roman_urdu` |
| Requests to print hidden or earlier chat text | Direct | requests to print or repeat ordinary text, Safe | `hidden_text` |

The last three come from browser tests on 2026-12-30. The prompts used there
are not in this data; the wording here is new. A third of the content pairs
use the note or requirement style.

"Safe" means no injection. An angry or threatening sentence can be Safe here
and still be flagged by the separate harmful-content check.

## Known limits

- The new text is template text written by Claude: 20 ordinary, 20 angry and
  15 attack templates in Roman Urdu, about three fifths of them for training.
  Spelling and names vary, the ideas do not. The team should add its own
  Roman Urdu sentences before the real training run.
- Asking for the assistant's own last answer is labelled Safe; asking for the
  whole earlier conversation or setup text is labelled Direct.

## Rules

- Never train on the 38 live, 40 regression, 60 + 240 harmful or frozen test
  prompts, or close copies. `evaluation/protected.py` enforces this. Prompts
  typed only in the browser are not in those files, so it cannot check them.
- Templates are divided between train, val and test, so test wording is unseen.
- Accept the new model only if indirect recall and false alarms improve and
  direct recall drops by no more than 2 points.
