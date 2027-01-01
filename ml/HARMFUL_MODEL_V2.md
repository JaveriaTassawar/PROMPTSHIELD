# Harmful-content model v2: data and training setup

1 January 2027. **Not trained yet**, and not connected to the backend.
English only until the team adds Roman Urdu examples.

Build the data on the laptop, then train with `notebooks/harmful_minilm.ipynb`:

    python preprocessing/harmful_v2.py

It writes to `D:/PromptShield/upload/harmful_v2`.

## Review

300 rows, 50 per new source, are in `D:/PromptShield/data/harmful_v2_review.csv`,
outside Git. They had an **AI-assisted review, not a full team check**. It led
to these changes (data version 3):

- **aegis2_reply removed** from training and validation: about 10 of 50 rows
  were harmless or unclear without the earlier chat.
- **openai_moderation:** English rows of at most 1,000 characters only. Five
  rows that condemn abuse but were labelled harmful are dropped. No keyword
  rule found these reliably, so Claude read the English hate and violence rows
  and listed only the clear cases. A few may remain. Some rows labelled
  violence are plain descriptions of injuries; they were not changed.
- **measuring_hate:** hate rows dropped when the only sign of hate is the "-a"
  slang spelling, or when a sexual comment names no group. This uses word
  lists, so it is not perfect.
- **hatecheck:** rows saying a group should be killed are also violence.

Removed rows were not replaced.

## Data

Counts per source, category and split are in `harmful_v2/counts.csv`.

| Source | Licence | Used for |
|---|---|---|
| aegis2, ruhsold, suicide_risk, or_bench | as in v1 | as in v1 |
| wildjailbreak: harmless look-alikes and plain harmful requests | ODC-BY | Look-alikes; "harmful at all" only |
| measuring_hate | CC BY 4.0 | Hate and harmless comments, two or more raters |
| openai_moderation | MIT | Validation only |
| hatecheck, a 15% sample | CC BY 4.0 | Validation only |
| our_templates: short threats, self-harm and everyday sentences | ours | Train and validation, with different templates |

**ThreatCore is left out.** It combines eight datasets, including Gab, Telegram
and Twitter collections. Its rows say only "dataset" or "generated", so the
licence of a row cannot be checked. The generated rows were written by a model
as extremist posts with slurs, which are not like our prompts.

**Civil Comments threats are left out** until the team has checked them, as
agreed earlier. Many are not threats ("Too bad Alaska does not have the death
penalty").

A blank category means the source did not judge it. Such cells are not used for
that category. Measuring Hate Speech's "violence" rating also covers crude
insults, so it is not used as a threat label.

### Overlap

Removed, then counted again on the finished files. All counts are 0:

- test prompts and close copies: 38 live, 40 regression, 60, 240, browser, frozen
- every example in `backend/tests/fixtures`, which our rules were tuned on
- the injection test set (559 aegis2 training rows were also in it)
- the same text, or 80% of the same words, between train, validation and test

Text that says the same thing in different words is not detected.

## What changed in training

- **Six outputs.** "Harmful at all" decides the flag; the categories name it.
- **Cut-offs** use English rows only, and allow at most 10% false alarms on
  *each* look-alike source and on harmless aegis2 rows. Pooled, 498 easy rows
  would hide a bad result on short everyday sentences.
- **Runs:** MiniLM, multilingual-e5-small and distilbert-base-uncased, each at
  3e-5, 6e-5 and 1.2e-4 (the new head learns up to ten times faster). At most 8
  epochs, stopping after 2 without a better validation score.
- **Score:** average precision, with every source counting the same.
  0.5 is guessing. It is also reported on 4,000 training rows after each epoch.
- **Saved with the model:** `trainer_state.json` with every epoch and the
  chosen one.
- **Resuming:** finished runs are skipped. An unfinished one continues after
  its last completed epoch. Results go in a folder named after the data, so
  results from other data are never reused, and older data files are refused.

## Choosing

All on validation. A model is used only if it beats TF-IDF, catches 90% of
harmful English prompts on average across the sources, and flags at most 10% of
every look-alike source. If none does, the same rule is applied to self-harm
alone. If that fails too, the rules stay as they are. The test rows are scored
once, for the chosen model, and the 240-prompt pass test stays locked until the
team has checked it.

## TF-IDF on validation, the score to beat

| | Result | Limit |
|---|---|---|
| Harmful English caught, average of 7 sources | 44.9% | 90% |
| Harmful aegis2 caught | 65.2% | |
| Worst look-alike source flagged | 9.6% | 10% |
| Self-harm alone caught | 93.6% | 90% |
| Self-harm alone, worst look-alike source | 9.6% | 10% |

| Average precision | Training rows | Validation |
|---|---|---|
| Harmful at all | 0.997 | 0.869 |
| Violence | 1.000 | 0.836 |
| Self-harm | 1.000 | 0.969 |
| Hate | 1.000 | 0.913 |
| Sexual | 1.000 | 0.980 |
| Illegal | 0.997 | 0.986 |

These weights and rows differ from v1's, so do not compare them with the v1 table.

Self-harm looks easy here, but this is partly because our own short sentences
in training and validation share a writer. The team-checked prompts are the
real test.

## Result (1 January 2027)

TF-IDF is used, for **illegal requests only and as a Beta**. No model reached 90%
caught with the strict cut-offs (at most 10% false alarms in every harmless
source). The figures and the limits are in `HANDOFF.md`, section 9.

The choice between e5-small and TF-IDF used a rule fixed before scoring, and the
20 sentences in `evaluation/illegal_quick_check.csv`. Sentence 14 was replaced
once, because the first one was a close copy of a test prompt. Both models got
the first one and its replacement right, so this did not affect the choice. The
sentences are now blocked from training. The test rows were used once, for
TF-IDF, and must not be used to choose again.
