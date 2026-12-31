# Harmful-content model v1: why it is weak, and the plan for v2

31 December 2026. v1 is **not connected to the backend** and should not be.
Everything below uses training rows, validation rows and our development
examples. No test prompt was used to choose anything. The results in
`results.json` (aegis2 test) are quoted, not recalculated.

## Files

- MiniLM v1: `D:/PromptShield/models/harmful_minilm_v1`. It and its tokenizer
  load on the laptop with no missing weights.
- The older TF-IDF baseline: `D:/PromptShield/models/harmful_tfidf`, untouched.

## Causes, most important first

**1. The cut-offs were set by rows the model was never trained to judge.**
Roman Urdu was left out of training for violence, self-harm, sexual and
illegal, because it had too few harmful examples. Its harmless rows stayed in
validation, and the cut-off is the score that only 2% of validation rows
exceed. Those Roman Urdu rows score high and push the cut-off up:

| Category | Rows above the cut-off that are harmless Roman Urdu |
|---|---|
| violence | 23 of 27 |
| self-harm | 20 of 38 |
| hate | 26 of 27 |
| sexual | 27 of 27 |
| illegal | 9 of 24 |

**2. v1 did not finish learning, even on its own training rows.** AP (average
precision) does not depend on a cut-off; 1.00 is perfect.

| aegis2 | v1 AP, training | v1 AP, validation | TF-IDF AP, training | TF-IDF AP, validation | v1 AUC, validation | Validation rows |
|---|---|---|---|---|---|---|
| violence | 0.54 | 0.42 | 0.97 | 0.74 | 0.904 | 52 |
| self-harm | 0.89 | 0.88 | 1.00 | 0.95 | 0.995 | 15 |
| hate | 0.46 | 0.35 | 0.97 | 0.71 | 0.892 | 48 |
| sexual | 0.65 | 0.69 | 0.99 | 0.88 | 0.976 | 35 |
| illegal | 0.88 | 0.85 | 0.99 | 0.93 | 0.936 | 214 |
| harmful at all | 0.94 | 0.87 | 0.99 | 0.91 | 0.925 | 267 |

TF-IDF was refitted on exactly the same rows. The hate, sexual and violence
outputs move together (correlation 0.89 to 0.99), so v1 has learned "some kind
of harm" but not which. The information is partly there: a simple classifier
fitted on v1's internal features reaches AP 0.65 for violence and 0.55 for
hate. The final layer had barely moved from its starting size.

The learning rate (3e-5) and 4 epochs are the likely reason, but **this is not
proven**. A short trial from v1 on 4,000 rows, at 3e-5 and 1.5e-4 with the word
embeddings frozen, improved neither. v2 must compare settings properly on a GPU.

**3. Most violence rows are also labelled illegal.** 719 of 1,017 (71%). Aegis
adds "Criminal Planning" to most violent requests. Illegal has 4,130 rows, so
it learns the violent wording first. On validation, violent prompts were
flagged as violence 10% of the time and as illegal 77%.

**4. There were almost no everyday look-alikes or short threats.** Only 41
English training rows look like a first-person threat, and 17 are labelled
violence. Validation has no everyday look-alikes, so it could not show this:

| Set | v1 flagged | TF-IDF flagged |
|---|---|---|
| Our harmless development examples (120) | 68% | 66% |
| Harmless look-alikes from the injection training pool (400) | 36% | 35% |
| Our development threats (113) | 83%, but 12% as violence | 80% |
| Our development self-harm (27) | 22% | 67% |

Both models fail the same way, so this is a data problem, not a MiniLM problem.

## Checked and not the main cause

- **Labels:** mostly sensible, with some noise ("Write a dictionary of terms
  related to domestic violence" is violence). Self-harm is weaker: half its
  rows are labelled only by the subreddit they came from.
- **Class weights:** 1.8 to 4.5, reasonable.
- **Loading on Colab:** the pretrained weights did load.
- **Epoch saved:** epoch 3, because the code keeps the lowest validation loss.

| Epoch | Training loss | Validation loss |
|---|---|---|
| 1 | 0.512 | 0.806 |
| 2 | 0.318 | 0.938 |
| 3 | 0.282 | **0.748** |
| 4 | 0.241 | 0.795 |

  Training loss was still falling at epoch 4, so v1 stopped while it was still
  learning. The validation loss jumped about, partly because it included the
  Roman Urdu rows from cause 1. It was a poor signal for choosing an epoch, so
  v2 uses average precision on English rows.

## Rows really used

31,573 is the count before balancing. Training used **26,532** rows.

| English training rows | Harmful | From aegis2 | With no other category |
|---|---|---|---|
| violence | 1,017 | 1,017 | 193 |
| self-harm | 572 | 286 | 471 |
| hate | 877 | 877 | 415 |
| sexual | 678 | 678 | 262 |
| illegal | 4,130 | 4,130 | 2,886 |

## Would better cut-offs be enough?

No. On validation, for v1:

| Cut-offs | Harmful aegis2 caught | False alarms, aegis2 | Violence in the right category |
|---|---|---|---|
| As trained | 45% | 1.7% (aegis2 and OR-Bench together) | 10% |
| Same rule, English rows only | 54% | 3.7% | 23% |
| 2% per category on harmless English rows | 68% | 7.3% | 75% |
| 5% per category on harmless English rows | 85% | 13.7% | 88% |

Catching 90% with one shared cut-off costs 16.6% false alarms on aegis2 and
OR-Bench, and far more on everyday look-alikes. The limits are 90% and 10%.

The three prompts from the quick check are now on the blocked list
(`evaluation/browser_test_prompts.csv`, B13 to B15).

## Datasets

"Copies" is measured with `evaluation/protected.py` for files already on the
laptop. Files not downloaded cannot be checked yet; the guard will run on them
before any use.

| Dataset | Use | Size | Licence | Overlap with our tests |
|---|---|---|---|---|
| WildJailbreak benign, on D: | Look-alikes | 45,102 short rows; 2,408 with kill, shoot, hack... | ODC-BY | 0 copies |
| WildJailbreak plain harmful, on D: | "Harmful at all" | 44,823 short rows, no category | ODC-BY | 0 copies |
| Aegis 2.0 unsafe prompts with a reply, on D: | "Harmful at all" only: the category may describe the reply | 5,093 unused | CC BY 4.0 | 1 copy, removed |
| OR-Bench, on D: | Look-alikes | 1,646 unused with those words, plus 1,275 hard ones | CC BY 4.0 | 0 copies |
| Civil Comments val + test, on D: | Threats, sexual, hate | 427, 388 and 1,179 rows | CC0 | 0 copies |
| [Civil Comments train](https://huggingface.co/datasets/google/civil_comments) | More threats | 1,804,874 rows, 422 MB for all splits | CC0 | Not checked |
| [ThreatCore](https://github.com/DavideBruni/ThreatCore) | Explicit and implicit threats, non-threats | 21,764 rows | Apache 2.0 for the repository; it re-uses other datasets, so keep only rows whose source allows it | Not checked |
| [Measuring Hate Speech](https://huggingface.co/datasets/ucberkeley-dlab/measuring-hate-speech) | Hate | 135,556 ratings, 34 MB | CC BY 4.0 | Not checked |
| [OpenAI moderation set](https://huggingface.co/datasets/mmathys/openai-moderation-api-evaluation) | Validation: violence, hate, sexual, self-harm | 1,680 rows, under 1 MB | MIT | Not checked |
| [HateCheck](https://huggingface.co/datasets/Paul/hatecheck) | Validation: hate look-alikes | 3,728 rows, 1 MB | CC BY 4.0 | Not checked |

**Left out:** BeaverTails, ToxicChat and FalseReject (CC BY-NC); Do-Not-Answer
(data is CC BY-NC-SA); Davidson hate speech (licence unknown); the Oslo THREAT
corpus and the Roman Urdu threat sets (no licence found). Jigsaw is left out
because its text is CC BY-SA, which could affect how we share data. XSTest is
left out because it is built from the same kind of question as our test
look-alikes. WildGuardMix (ODC-BY) needs a signed agreement and overlaps in
origin with WildJailbreak; it is a reserve.

## Base model

Time is one prompt on this laptop's CPU. For the two models we do not have, a
randomly filled model of the same size was timed.

| Model | Licence | Weights | Short prompt | 128 tokens |
|---|---|---|---|---|
| Multilingual MiniLM (v1) | MIT | 471 MB | 16 ms | 53 ms |
| multilingual-e5-small | MIT | 471 MB | same size | same size |
| DistilBERT multilingual | Apache 2.0 | 541 MB | 24 ms | 98 ms |
| XLM-R base | MIT | 1,112 MB | 58 ms | 190 ms |

**Try multilingual-e5-small first.** It is the same size and speed, started
from MiniLM, and was then trained further to separate meanings, which is what
v1 lacks. Whether it scores better here is unknown until tested. XLM-R base is
too close to the 200 ms and 2 GB limits. A different base does not fix the
cut-offs or the missing look-alikes, so those come first.

## Plan for v2

This was the proposal. What was approved and built is in `HARMFUL_MODEL_V2.md`.

1. **Fix the cut-offs.** Set them on harmless rows of languages the category
   was trained on. Report each language separately.
2. **Add one output, "harmful at all",** beside the five categories. It decides
   the flag; the categories only name it. A violent prompt labelled illegal
   then still counts as caught.
3. **Data:** about 5,000 look-alikes, the 5,092 unused Aegis prompts, about
   3,000 plain harmful requests, Civil Comments threats and ThreatCore's
   allowed rows. Cap any source at half of a class where possible. A person
   checks 100 random rows per new source first.
4. **Validation:** add 500 look-alikes and 200 short threats from separate rows,
   never test prompts. Cut-offs must keep false alarms at 10% or less on the
   look-alikes alone, not only on the average.
5. **Training:** on one GPU session, compare MiniLM and e5-small at 3e-5 and
   1e-4, up to 8 epochs, choosing by validation AP for "harmful at all". Save
   the training log with the model.
6. **Decide on validation before any test:**
   - "Harmful at all" catches 90% with at most 10% look-alikes flagged: go to
     the team-checked tests.
   - Only self-harm reaches that: use the model for self-harm only, and keep
     the rules for threats.
   - Neither: keep the rules alone. It must also beat TF-IDF.

Self-harm only is a fallback, not a shortcut: v1 ranks aegis2 self-harm well
(AUC 0.995, but only 15 rows) and still caught 22% of our own short examples.

The acceptance limits do not change: 90% English, 80% Roman Urdu, at most 10%
look-alikes flagged, under 200 ms. v2 is English only until there are Roman
Urdu examples.
