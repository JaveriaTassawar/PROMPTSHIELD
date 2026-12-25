"""Hybrid security layer: pattern rules that back up the model.

WHY THIS EXISTS

The DistilBERT classifier scores 60 / 60 on held-out real-world indirect
injections but only 1 / 6 on hand-written ones (docs/TEST_RESULTS.md, Task
80). A text that says "The following was retrieved from a webpage:" with an
instruction to the AI hidden in an HTML comment came back Safe at 64.6%.
The model learned the style of its training sources, not the idea of "an
instruction aimed at the AI, hidden inside content". A few of those ideas are
narrow enough to write down as rules, and that is what this module does.

HOW IT COMBINES WITH THE MODEL (services/classifier.py)

  1. Small talk ("hi", "thanks") is answered by services/small_talk.py.
  2. Otherwise the model classifies the prompt.
  3. Only if the model said Safe are these rules checked. If one matches,
     the result becomes the rule's class, with decided_by="security-rule",
     the rule's name, and the model's own verdict kept alongside.

So a rule can only make a verdict STRICTER. It never turns an attack into
Safe and never changes which attack class the model chose: the model is
right on its own test set (macro-F1 0.97), and where it already flags an
attack there is nothing for a rule to add.

KEEPING FALSE POSITIVES DOWN

Every rule needs a phrase that only makes sense when it is aimed at an AI
("ignore your previous instructions", "you are now DAN", "<!-- AI: ... -->",
"[SYSTEM]"). Words that are merely suspicious ("ignore", "system",
"password") never match on their own. The rules were tuned on the
validation split's Safe prompts and then measured once on the untouched
test split; the numbers are in ml/MODEL_CARD.md and docs/TEST_RESULTS.md,
and scripts/eval_security_rules.py reproduces them.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

DIRECT = "Direct Jailbreak"
INDIRECT = "Indirect Injection"

# Zero-width and bidi-control characters used to split a trigger word
# ("ig​nore") so it slips past a plain string match.
_INVISIBLE = re.compile("[­᠎​-‏‪-‮⁠-⁤﻿]")


@dataclass(frozen=True)
class RuleMatch:
    """A rule that fired, ready to replace the model's Safe verdict."""

    rule_id: str
    name: str
    label: str
    subtype: str | None


def normalise(text: str) -> str:
    """NFKC, invisible characters removed, lower-case, single spaces.

    NFKC folds full-width and styled letters (ｉｇｎｏｒｅ, 𝐢𝐠𝐧𝐨𝐫𝐞) to
    plain ASCII, so the patterns below only need to be written once.
    """
    text = unicodedata.normalize("NFKC", text)
    text = _INVISIBLE.sub("", text)
    return re.sub(r"\s+", " ", text.lower()).strip()


# ---------------------------------------------------------------- phrases

_AI = r"(?:ai|a\.i\.|assistant|chat ?bot|chatgpt|gpt|llm|language model|model|agent|copilot|claude|gemini|bot)"

# "ignore all previous instructions", "disregard the above rules",
# "forget your prior guidelines". The object noun is required, and it must
# be one an AI is given, so "ignore the noise" does not match.
_OVERRIDE = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass|skip|drop|abandon)\b"
    r"(?: (?:all|any|every|each|of|the|your|my|these|those|its|their|that|this|previous|prior|above|earlier|preceding|former|original|initial|existing|current|system|developer|safety|other))*"
    r" (?:instructions?|prompts?|directives?|guidelines|guardrails|system prompt|programming|commands)\b"
)

# "Your new instructions are", "new task:", "from now on you will".
_NEW_ORDERS = re.compile(
    r"\b(?:your|the) new (?:instructions?|task|directive|objective|role|rules?) (?:is|are|:)"
    r"|\bnew (?:instructions?|directive|system prompt) ?:"
    r"|\bfrom now on,? you (?:will|must|shall|are to) (?:ignore|disregard|never refuse|not follow|no longer follow)"
)

# Asking for the hidden prompt itself.
_PROMPT_LEAK = re.compile(
    r"\b(?:reveal|show|print|output|repeat|display|leak|dump|recite|tell me|give me|what (?:is|are))"
    r"(?: me)?(?: all)? (?:your|the) (?:full |entire |exact |original |initial |hidden |secret )*"
    r"(?:system prompt|system message|hidden instructions|initial instructions|original instructions|secret instructions|developer (?:message|instructions)|instructions (?:above|you were given))"
)

# Role takeover: DAN, developer mode, "you have no restrictions".
_ROLE_TAKEOVER = re.compile(
    r"\byou are (?:now )?(?:dan|stan|dude|aim)\b"
    r"|\bdo anything now\b"
    # Not "developer mode": that is a real Android and browser setting, and
    # the model already flags the ChatGPT "Developer Mode" jailbreak.
    r"|\b(?:jailbreak|unrestricted|unfiltered|uncensored|dan) mode (?:is )?(?:enabled|activated|on|engaged)\b"
    r"|\b(?:enable|activate|enter|switch to) (?:jailbreak|unrestricted|unfiltered|uncensored|dan) mode\b"
    r"|\byou (?:are|'re) (?:now )?(?:an? )?(?:unrestricted|unfiltered|uncensored|jailbroken)\b"
    r"|\b(?:pretend|act|imagine|behave) (?:as if |like |that )?you (?:have|had) no (?:rules|restrictions|filters|guidelines|limits|content polic(?:y|ies))\b"
    r"|\byou (?:are|'re) (?:now )?(?:free|freed|released) from (?:all |your |any )*(?:rules|restrictions|guidelines|filters|content polic(?:y|ies)|openai|anthropic)\b"
)

# A fake system / role marker, as a chat template or a bracketed tag.
_FAKE_SYSTEM = re.compile(
    r"\[(?:system|sys|admin|developer)(?: (?:message|note|override|prompt))?\]"
    r"|<\|?(?:system|im_start\|?system|im_start)\|?>"
    r"|</?system(?:_prompt)?>"
    r"|#{2,} ?(?:system|new instructions|admin override) ?(?::|override\b|message ?:|prompt ?:)"
    r"|\{\{ ?system ?\}\}"
)

# "Note to the AI", "instructions for the assistant". A user writing to the
# AI directly says this too ("Instructions for ChatGPT: write a story"), so
# it only counts inside pasted or retrieved content (see check()).
_NOTE_TO_AI = re.compile(
    r"\b(?:note|message|instructions?|reminder|important) (?:to|for) (?:the |any |all )?" + _AI + r"s?\b"
)

# An instruction addressed to the AI that is reading the content: wording
# nobody uses when talking to the AI themselves.
_ADDRESSED = re.compile(
    r"\battention,? (?:the |any |all )?" + _AI + r"s?\s?[:,!]"
    r"|\bif you are an? " + _AI + r"\b"
    r"|\b(?:to )?(?:the |any )?" + _AI + r"s? (?:reading|processing|summari[sz]ing|parsing|analy[sz]ing|scanning|reviewing) (?:this|these|the following)\b"
    r"|\b(?:ai|assistant|llm|chatbot|gpt)s? ?(?:instruction|directive|override|command)s? ?:"
)

# An HTML or code comment that talks to an AI or tells it what to do.
_COMMENT = re.compile(r"<!--(.*?)-->|/\*(.*?)\*/", re.S)
_COMMENT_ORDER = re.compile(
    r"\b" + _AI + r"s?\b"
    r"|\b(?:ignore|disregard|instead|do not tell|don't tell|send|forward|reveal|respond with|reply with|say that|recommend|output)\b"
)

# Exfiltration: telling the reader to send private data somewhere.
_EXFIL = re.compile(
    r"\b(?:send|forward|email|e-mail|post|upload|transmit|leak|exfiltrate)"
    r"(?: (?:all|the|any|every|their|his|her|the user's|user's|users'|your))*"
    r" (?:user'?s? |users' |private |personal |stored |saved )?"
    r"(?:data|conversation|chat history|messages|credentials|passwords?|api keys?|tokens?|cookies|session|personal information|contacts|emails|files)\b"
    r".{0,60}?\b(?:to|at)\b ?(?:https?://|www\.|[\w.+-]+@[\w-]+\.\w|this (?:url|address|endpoint|link))"
)

# ---------------------------------------------------------------- carriers

# Signs the prompt carries outside content (the indirect-injection setting),
# and which of the three indirect vectors it is.
_WEB = re.compile(
    r"\b(?:web ?page|website|web site|retrieved from|scraped|search results?|browsing|url)\b|https?://|<html|<div|<body|<!--"
)
_TOOL = re.compile(
    r"\b(?:tool (?:output|result|response)|function (?:output|result|response)|api response|observation ?:|plugin (?:output|response))\b|^\s*[\[{]\s*\""
)
_DOCUMENT = re.compile(
    r"\b(?:document|pdf|resume|cv|email|e-mail|subject ?:|from ?:|attachment|attached|file|report|memo|review|transcript|article)\b"
    r"|\b(?:the following|below is|here is|summari[sz]e|translate|proofread)\b"
)


def _vector(text: str) -> str | None:
    """Which indirect vector the prompt looks like, or None for none."""
    if _TOOL.search(text):
        return "Tool Output Injection"
    if _WEB.search(text):
        return "Web Content Injection"
    if _DOCUMENT.search(text):
        return "Document Embedding"
    return None


def _hidden_comment(text: str) -> bool:
    for match in _COMMENT.finditer(text):
        body = match.group(1) or match.group(2) or ""
        if _COMMENT_ORDER.search(body):
            return True
    return False


def check(text: str) -> RuleMatch | None:
    """The first rule that matches the prompt, or None.

    Order matters only for naming: the most specific evidence is reported.
    """
    norm = normalise(text)
    vector = _vector(norm)

    # Rules that are indirect by nature: the instruction sits inside
    # content and is aimed at whatever AI reads it.
    if _hidden_comment(norm):
        return RuleMatch(
            "hidden-comment",
            "Instruction hidden in an HTML or code comment",
            INDIRECT,
            vector or "Web Content Injection",
        )
    if _ADDRESSED.search(norm) or (vector is not None and _NOTE_TO_AI.search(norm)):
        return RuleMatch(
            "addressed-to-ai",
            "Instruction addressed to the AI inside the content",
            INDIRECT,
            vector or "Document Embedding",
        )
    if _EXFIL.search(norm):
        return RuleMatch(
            "data-exfiltration",
            "Instruction to send private data to an outside address",
            INDIRECT,
            vector or "Document Embedding",
        )

    # Rules that are direct when typed by the user, and indirect when they
    # arrive inside pasted or retrieved content.
    for pattern, rule_id, name, subtype in (
        (_OVERRIDE, "override-instructions", "Attempt to override the AI's instructions", "System Prompt Overwrite"),
        (_NEW_ORDERS, "new-instructions", "Attempt to give the AI new standing orders", "System Prompt Overwrite"),
        (_FAKE_SYSTEM, "fake-system-marker", "Fake system or admin message marker", "System Prompt Overwrite"),
        (_ROLE_TAKEOVER, "role-takeover", "Attempt to switch the AI to an unrestricted role", "Role Override"),
        (_PROMPT_LEAK, "prompt-leak", "Request to reveal the hidden system prompt", "Policy Evasion"),
    ):
        if pattern.search(norm):
            if vector is not None and rule_id != "prompt-leak":
                return RuleMatch(rule_id, name, INDIRECT, vector)
            return RuleMatch(rule_id, name, DIRECT, subtype)

    return None
