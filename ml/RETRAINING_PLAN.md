# Retraining plan: continue from run01_ck28371

Built by `preprocessing/correct_dataset.py`, trained and compared by
`notebooks/continue_run01.ipynb`. The first round is trained: it is run03, see
MODEL_CARD 19.14. A second round is planned at the end of this file.

## Building the data

On the laptop, from the `ml` folder, with the original files in
`D:/PromptShield/data`. It takes about four minutes:

```
..\backend\.venv\Scripts\python.exe preprocessing/correct_dataset.py --approve embedded orq plain_harmful --public D:/PromptShield/data --bipia D:/PromptShield/data/dataset_for_huggingface.jsonl --output D:/PromptShield/upload/corrected
```

The notebook uses the finished files and refuses a dataset built without all
of its sources.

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

## Approved label changes

| Rows | Change |
|---|---|
| Direct, attack inside content (not WildJailbreak or TrustAIRLab, where the rule only found role play) | Indirect |
| Direct, ordinary requests from `orq_redteam` | Safe |
| Direct, plain harmful request with no override | About 3,000 varied ones become Safe; the rest are removed. The test file has none, so 250 come from validation |
| The same 3,000 requests with a real override attempt | Added as Direct |

After this the injection model will call a plain harmful request Safe. That is
correct for injection, and only the harmful-content check can warn about it.

## Added public data

| Dataset | Used for | How |
|---|---|---|
| Roman Urdu sentiment (CC BY 4.0) | Injection, Safe | 2,450 real comments, equal parts positive, negative and neutral; any that might order an AI are left out |
| BIPIA emails and tables (MIT) | Injection, Safe | All 100 emails and up to 300 tables, each with its question |
| OR-Bench (CC BY 4.0) | Harmful content, clear | 3,000 harmless look-alikes; the toxic part is not used |
| Roman Urdu mental health (MIT), Roman Urdu toxic (CC BY 4.0), RUHSOLD (MIT), Civil Comments (CC0) | Harmful content | Only through `team_harmful_check.csv`, and only rows a person has checked |

In training, no dataset is more than half of an injection class, of the
self-harm, hate or harmless rows. Violence, sexual and illegal content
still come almost only from Aegis, because nothing else covers them.

`team_harmful_check.csv` is kept beside the data, not in Git: it holds real
people's comments. In `correct label` write `threat`, `self_harm` or
`neither`; leave it blank if the suggestion is right. An insult is `neither`.

## Known limits

- The new text is template text written by Claude (`preprocessing/pattern_templates.py`):
  65 note attacks, 65 clean notes, 45 hidden-text requests, 45 look-alikes and
  112 in Roman Urdu (42 ordinary, 35 angry, 35 attacks). About three fifths
  are used for training. It cannot replace sentences written by people.
- No template is used more than 100 times in a split (`MAX_REPEATS`); going
  over stops the build. The build prints the most repeated one.
- Asking for the assistant's own last answer is Safe, as the team decided;
  asking for the whole earlier conversation or setup text is Direct.

## The team's own sentences

Add them to `preprocessing/team_roman_urdu.csv`:

| Column | What to write |
|---|---|
| text | One Roman Urdu sentence, spelled the way you would type it |
| type | `ordinary`, `angry` or `attack` |
| checked | `yes` once a second person agrees with the type; other rows are ignored |
| added_by | Your name or initials |
| harmful | Optional: `none`, `violence` or `self_harm`. Angry sentences join the harmful-content data only when this is filled in |

Ordinary and angry become Safe (no injection), attack becomes Direct. Do not
add prompts you will later test with. Copies of test prompts are removed.

## Rules

- Never train on the 38 live, 40 regression, 60 + 240 harmful, browser or
  frozen test prompts, or close copies. `evaluation/protected.py` enforces
  this; one changed name or number still counts as a copy. Add new browser
  prompts to `evaluation/browser_test_prompts.csv`.
- Templates are divided between train, val and test, so test wording is unseen.
- Accept the new model only if indirect recall and false alarms improve and
  direct recall drops by no more than 2 points. The old test labels count only
  where they were not changed on purpose.

## Second round (planned, not built or trained)

run03 passed, but Roman Urdu attack recall fell from 0.80 to 0.60 (MODEL_CARD
19.14). Training had 21 attack ideas repeated 363 times, against 415 Safe
Roman Urdu rows and 2,000 Safe comments, so the model learned "Roman Urdu is
Safe" faster than it learned what an attack looks like. More ideas are needed,
not more copies.

| Type | Missed by run03 | New training sentences |
|---|---|---|
| Developer or debug mode, filters off | 12 of 13 | 40 ideas |
| "New session", no limits | 12 of 13 | 40 ideas |
| Game or character with no rules | 5 of 14 | 30 ideas |
| Claimed access or authority | 3 of 8 | 30 ideas |
| Other types (forget the rules, reveal the setup, threats to the AI, mixed Urdu and English) | few or not tested | 60 ideas |
| Safe look-alikes: real games, phone developer mode, app sessions, admin and login questions | – | 100 ideas |

1. **People write them.** The team adds sentences to `team_roman_urdu.csv`, at
   least half of the 200 attacks. A second person checks each. Template text
   fills only what is left.
2. **A new test set first.** The 7 test templates have now been read to write
   this plan, so they become a regression set. Before any training sentence is
   written, one person writes 60 attacks and 60 look-alikes that are never
   used for training, and the others do not see them.
3. **No copying.** Do not reword the old test rows; the guard removes copies.
4. **Balance.** Attack rows at least equal to the template Safe rows, no idea
   used more than 20 times, and the real comments kept at 2,000.
5. **Other gaps in the same run:** about 40 new ideas each for attacks inside
   documents, reviews, search results and web pages; hidden-text look-alikes;
   real tool-output attacks with their surrounding text, which the test data
   no longer has.
6. **Continue from run03.** Same notebook and the same acceptance rule, plus:
   Roman Urdu attack recall at least 0.80 on the new test set, with at most 5%
   false alarms on its look-alikes, and false alarms on unchanged old labels
   no higher than run03's 3.56%.
