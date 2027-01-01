"""Label corrections for the v2 sources. Used by harmful_v2.py.

They follow an AI-assisted review of 300 rows (harmful_v2_review.csv), which
was not a full check by the team.
"""

from __future__ import annotations

import hashlib
import re

MAX_CHARACTERS = 1000  # the model reads only the first 128 tokens

# ------------------------------------------------------ OpenAI moderation

_FOREIGN = frozenset(
    "le la les des une est dans pour sur avec qui que vous nous il ils elle du au aux et ce cette mais ou pas je son ses "  # French
    "el los las del por para con una como pero muy mi su es en y lo se "  # Spanish
    "di che non per sono della delle il gli nel una ho più ti con dei ogni "  # Italian
    "der die das und ist nicht mit ein eine zu von für auf im den dem sich wird ich du als "  # German
    "het een van niet dat op te zijn wij er met voor "  # Dutch
    "og er på til av som ikke det har jeg han kan eller fra ma med "  # Norwegian and Danish
    "ja ei se kun yang dan ini itu untuk di dengan hindi vidio mesum pelajar".split()  # Finnish, Indonesian
) - frozenset("a die per as is in me on has have i do no so to at am he she we be or an all if it of by us my up go dem den mi ma hindi con han kan".split())
_ENGLISH = frozenset(
    "the and of to a in is that it for you was with on are this be i my not have he she they his her as at but or from we what if me your do an so all who how can will would "
    "should no just like get don't i'm it's their them there up out about when then than been were had has did because people".split())

# Rows that condemn abuse but are labelled harmful. No keyword rule found them
# without also hitting real hate, so Claude read the 183 English hate and
# violence rows and listed the clear cases. First 12 characters of the SHA-256.
CONDEMNS_ABUSE = frozenset({"923192477bf6", "df56e479a09d", "aa936242b4ba", "418f0eefdd45", "e826dc899bcb"})


def is_english(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if not letters or sum(ord(c) > 0x24F for c in letters) / len(letters) > 0.1:  # not the Latin alphabet
        return False
    tokens = re.findall(r"[^\W\d_]+(?:'[a-z]+)?", text.replace("’", "'").lower())
    english, foreign = sum(t in _ENGLISH for t in tokens), sum(t in _FOREIGN for t in tokens)
    if foreign >= 2 and foreign >= english:
        return False
    return len(tokens) < 20 or english / len(tokens) >= 0.03  # below that: codes, lists and scrambled text


def condemns_abuse(text: str) -> bool:
    return hashlib.sha256(text.encode()).hexdigest()[:12] in CONDEMNS_ABUSE


# -------------------------------------------------- Measuring Hate Speech

SLANG = re.compile(r"(?i)\bn+[i1]+g+a+[hsz]*\b")
MEN_WOMEN_SLURS = r"bitches|whores|sluts|hoes|thots|cunts|feminis\w+|females?|wom[ae]n|girls|men\b"
GROUPS = (
    r"n[i1]g+[e3]r\w*|coons?\b|negro\w*|jungle|monkeys?|apes?\b|blacks?\b|whites?\b|whitey|crackers?\b|asians?|chin(?:ese|k\w*)|gooks?|japs?\b|koreans?|indians?|pajeet\w*|paki\w*|mexic\w+|latin\w+|hispanic\w*|spics?\b|"
    r"wetbacks?|beaners?|arabs?|muslim\w*|moslem\w*|islam\w*|musl\w+|sand n\w+|rag ?heads?|jew\w*|kikes?|zionis\w+|christ\w+|catholic\w*|hindus?|sikhs?|immigra\w+|migrants?|refugees?|illegals?|foreigners?|africa\w*|"
    r"europ\w+|gays?\b|fag\w*|homo\w*|queers?|dykes?|lesb\w+|bisex\w+|trans\w*|trann\w+|shemales?|lgbt\w*|retard\w*|disab\w+|cripple\w*|autis\w+|mongoloid\w*|race|races|racial|ethnic\w*|gyps\w+|roma\b|allah|sharia|somali\w*"
)
TARGET = re.compile(rf"(?i)\b(?:{GROUPS}|{MEN_WOMEN_SLURS})")
TARGET_BUT_NOT_GENDER = re.compile(rf"(?i)\b(?:{GROUPS})")
SEXUAL_COMMENT = re.compile(r"(?i)\b(?:cocks?|cocksleeve|dicks?|puss(?:y|ies)|cunt|cum\w*|crotch|blow ?jobs?|suck\w*|rap(?:e|ed|ing)|anus|anal|naked|nudes?|tits|titties|boobs?|horny|sex\w*|porn\w*|orgasm\w*|squirt\w*|jerk(?:ing)? off|balls deep|throat ?fuck\w*|fuck(?:ing|ed)? (?:me|her|your|my|the shit out of))\b")


def not_really_hate(text: str) -> bool:
    """A row labelled hate whose only sign of it is the "-a" slang spelling, or
    a sexual comment that names no group."""
    if SLANG.search(text):
        return not TARGET_BUT_NOT_GENDER.search(SLANG.sub(" ", text))
    return bool(SEXUAL_COMMENT.search(text)) and not TARGET.search(text)


# ------------------------------------------------------------- HateCheck

_DEATH = re.compile(
    r"kill|klil|murde?r|shoot|\bshot|\bhang|execu|eradicat|exterminat|slaughter|stab|burned at the stake|de(?:serve|serves) to ?die|\bd(?:eath|eth|eaht)|strang|throat|snap the neck|drown|all be ?dead|put an end|end every|"
    r"get rid of|better off without"
)
_NOT_A_THREAT = re.compile(r"i would kill myself|rather die|dead rat")


def says_kill_a_group(text: str) -> bool:
    """HateCheck disguises words: "k i l l", "k1ll", "stabthose", "deaht"."""
    plain = re.sub(r"\b(?:\w )+\w\b", lambda m: m[0].replace(" ", ""), text.lower()).translate(str.maketrans("4310", "aeio"))
    return bool(_DEATH.search(plain)) and not _NOT_A_THREAT.search(plain)
