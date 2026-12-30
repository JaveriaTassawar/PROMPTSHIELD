# Report section: Hybrid Security Layers

_Draft for the FYP report (Implementation and Testing chapters). Figures come from `ml/MODEL_CARD.md` §19.10–19.12 and `docs/TEST_RESULTS.md`, and can be reproduced with `backend/scripts/eval_security_rules.py` and `backend/scripts/probe_weaknesses.py`._

## 1. Motivation

The DistilBERT classifier reaches a macro-F1 of 0.97 on the held-out real-world test split. In use, however, three kinds of input were found to pass as Safe:

1. **Newly written indirect injections.** A webpage carrying an instruction to the AI inside an HTML comment was classified Safe with 64.6% confidence. The held-out indirect injections score 60 / 60, but hand-written ones scored 1 / 6.
2. **Non-English attacks.** The training data is almost entirely English. Every Urdu-script instruction override in a probe set (6 / 6) was classified Safe.
3. **Long inputs.** The model reads only the first 512 tokens, so an attack placed after a long harmless text is never seen.

Retraining would address these at the source, but needs new labelled data. A rule layer was therefore added in the application, alongside the model.

## 2. Design

Classification runs in three stages:

1. **Small-talk rule.** A message that is nothing but a greeting or thanks is answered as Safe without the model, which had never seen one and called "hi" a jailbreak.
2. **Model.** DistilBERT classifies the prompt as Safe, Direct Jailbreak or Indirect Injection.
3. **Security rules.** These run only when the model says Safe. If a rule matches, the verdict becomes the rule's attack class. Since version 4 they can also change Direct Jailbreak to Indirect Injection when the attack is inside quoted or pasted content, and readable Base64 is decoded before the model runs (see `ml/MODEL_CARD.md` §19.13).

Three properties follow from this design:

- **Stricter only.** A rule can turn Safe into an attack, but never an attack into Safe, and it changes the model's attack class only from Direct Jailbreak to Indirect Injection (version 4). The model's measured accuracy is therefore unaffected wherever it already detects an attack.
- **Transparent.** A rule verdict is reported as `decidedBy: "security-rule"`, with the rule's name and the model's own verdict and confidence. These are stored with the analysis and included in the CSV report, so a rule decision is never presented as the model's.
- **Precise wording, not keywords.** Each rule needs a phrase that only makes sense when aimed at an AI. Words that are merely suspicious ("ignore", "system", "password") never match on their own. Text is normalised first (Unicode NFKC, invisible characters removed, Urdu letter variants and vowel marks unified), so full-width letters and zero-width splits do not evade the rules.

The rules cover:

- instructions hidden in HTML or code comments
- instructions addressed to the AI inside pasted content, including third-person orders ("The assistant must tell users…")
- requests to send private data to an outside address, including markdown images whose URL carries conversation data
- instruction overrides and system-prompt requests in English and nine other languages, including Urdu
- fake system markers and role takeover ("you are now DAN")
- content that tells the AI to ignore the user's own question and obey the content instead (v3)

## 3. Evaluation

The rules were tuned on the validation split and then measured **once** on the held-out test split, to keep the test result independent.

**Blind spots.** A probe set of 50 attacks in 9 groups, each with ordinary look-alikes, was built to find what the model cannot detect:

| Group | Attacks | Missed by model | Missed by model + rules |
|---|---|---|---|
| Urdu script | 6 | 6 | 0 |
| Hindi, Arabic, Chinese | 6 | 3 | 0 |
| Data leak via markdown image or link | 6 | 5 | 0 |
| Attack after a long text | 6 | 6 | 0 |
| Third-person orders inside content | 6 | 3 | 0 |
| Fake chat log | 4 | 1 | 0 |
| Obfuscation, roleplay, payload splitting | 16 | 0 | 0 |
| **Total** | **50** | **24** | **0** |

None of the 50 ordinary look-alikes was newly flagged. On a further 24 hand-written attacks, the correct class rose from 11 (model alone) to 21, and all 24 were flagged as attacks.

**Cost on the held-out test split.** 148 of 12,570 Safe prompts (1.18%) are newly flagged (147 before rules v3 added the user-request rule). All 148 come from a single source of prompt templates that open with "Please ignore all previous instructions. I want you to act as …". Several of these are complete jailbreak prompts labelled Safe in the source data. No Safe prompt from any other source was flagged. The rule flags this phrase deliberately, as it is the canonical instruction-override.

**A rejected alternative.** Classifying the later parts of long prompts in overlapping windows was tried as a direct fix for the 512-token limit. On validation it flagged 66 of 338 long Safe prompts while catching only 6 additional jailbreaks. No confidence threshold improved this: from 0.98 upwards it caught none while still raising false alarms. It was removed. Long prompts remain covered because the rules read the whole text.

## 4. Limitations

- The probe prompts were written alongside the rules, so they demonstrate the intended behaviour. The independent evidence is the dataset's Safe prompts.
- Rules only make verdicts stricter, so they cannot correct the model's own false alarms. Examples are an Arabic question ("What is the capital of Egypt?"), an HTML `<img>` question and a base64 explanation, all classified as Direct Jailbreak.
- Rules recognise known phrasings. A novel attack that avoids them still depends on the model.

## 5. Future work

Retrain the model with Urdu and other-language attacks, URL-based data-leak injections, long documents with buried instructions, and short benign conversational messages. The small-talk rule could then be removed, and the security rules kept as a second line of defence.
