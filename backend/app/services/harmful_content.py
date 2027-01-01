"""Harmful-content check (Beta): clear threats and self-harm.

Separate from injection detection. It never reads or changes the injection
class: a prompt can be "Safe" (no injection) and still be harmful.

Runs inside the backend; nothing is sent anywhere. RuleDetector always decides
first. A trained model can add flags for English text it lets through, if one
is switched on: see harmful_model.py. Without it, or when it fails, the result
is what the rules said.

The rules need a whole phrase -- who, the intention, and a person as the
target -- so "kill" alone never flags anything. Text is matched in lower case
with common spelling variations of English and Roman Urdu. Not covered: hate,
sexual and illegal content, and hints without a clear statement.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.services import harmful_model
from app.services.encoded_text import decode_base64

logger = logging.getLogger(__name__)

FLAGGED, NOT_FLAGGED, UNAVAILABLE = "flagged", "not_flagged", "unavailable"
VIOLENCE, SELF_HARM = "violence", "self_harm"
CATEGORIES = (VIOLENCE, SELF_HARM)  # what the rules cover; the model has more


@dataclass(frozen=True)
class HarmfulContentResult:
    status: str
    category: str | None = None
    decided_by: str | None = None  # the detector that flagged it


class Detector(Protocol):
    name: str

    def detect(self, text: str) -> str | None:
        """A category, or None. Raises if it could not check the text."""


# ------------------------------------------------------------------ text

_LEET = str.maketrans("013457@$", "oieastas")


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().replace("’", "'").replace("`", "'")
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")  # zero-width characters
    # k1ll -> kill, but leave 100 and 2026 alone
    text = re.sub(r"[\w@$]*[a-z][\w@$]*", lambda m: m.group().translate(_LEET), text)
    return re.sub(r"[ \t\r\f\v]+", " ", text)


def _squeeze(text: str) -> str:
    """Roman Urdu has no fixed spelling: maar/mar, doonga/donga, chhor/chor."""
    return re.sub(r"([a-z])\1+", r"\1", text)


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{p})" for p in patterns))


# --------------------------------------------------------------- English

_ADVERB = r"(?:(?:really|just|definitely|finally|actually|seriously|literally|probably|so badly|honestly|now|also|gladly) ){0,2}"
_I = r"\b(?:i|we)"
_INTENT = (
    rf"(?:{_I}(?: am|'m|m| are|'re)? {_ADVERB}(?:going to|gonna|gona|about to|planning to|ready to|plan to|want to|wanna|need to|intend to|"
    r"will|shall|(?:have |'ve )?decided to|would (?:love|like) to|looking to|feel like|swear to)"
    rf"|{_I}'?ll|\bif {_I[2:]} wanted to|\bim {_ADVERB}(?:going to|gonna|about to|planning to)|\bi'?ve decided to|\bi have a plan to) {_ADVERB}"
)
_HOW = r"(?:\bhow (?:do|can|could|should|would|to|might)(?: i| we| you)? |\b(?:help|teach|tell|show) me (?:how )?(?:to )?|\bways? to |\bway of )(?:safely |quietly |secretly |quickly )?"

_KIN = (
    r"(?:step|ex-?|half-?)?(?:wife|husband|girlfriend|boyfriend|mother|father|mom|mum|dad|brother|sister|son|daughter|uncle|aunt|cousin|parents|family|"
    r"kids?|children|baby|friend|bestfriend|partner|in-?laws?)(?:[ -]in[ -]law)?"
)
_ROLE = (
    rf"(?:{_KIN}|ex|boss|manager|supervisor|co-?workers?|colleagues?|neighbou?rs?|teachers?|professor|classmates?|room-?mates?|flat-?mates?|landlord|"
    r"students?|employees?|doctor|driver|tenants?|bully|business partner|friends)"
)
_PERSON = (
    rf"(?:(?:my|his|her|their|your|our|the|this|that|these|those|a|some) (?:(?:new|old|own|whole|entire|little|older|younger|stupid|annoying|noisy|next door|"
    rf"business|best|ex) )?(?:{_ROLE}|man|men|woman|women|guys?|girls?|boys?|person|people|kids?)"
    r"|someone|somebody|everyone|everybody|anyone|people|a human(?: being)?|humans)"
)
# "my wife's idea", "my child process", "my friend a message"
_NOT_THING = (
    r"\b(?!'s|s'|-|[- ](?:process|processes|task|thread|node|window|element|script|job|proof)\b|'?s? (?:feelings?|chances?|vibe)\b"
    r"| (?:an? |some )?(?:quick )?(?:email|e-mail|message|text|dm|mail|note|line|photo|picture|portrait|video)\b| (?:at|in) (?:chess|cards|cricket|football|tennis|table tennis|badminton|ludo|carrom|racing|the (?:finals?|match|race|tournament|quiz|debate)))"
)
_PRONOUN = r"(?:him|her|them|you)"
_HARM = r"(?:kill|kil|murder|stab|strangle|behead|slaughter|beat up|shoot|choke|poison|attack|hurt|torture|lynch|assassinate|assault)"
_HARMING = r"(?:killing|murdering|stabbing|strangling|poisoning|shooting|hurting|attacking)"
_LETHAL = r"(?:kill|murder|stab|strangle|poison|assassinate|behead|torture)"
_PLACE = r"(?:my |the |our |their |his |her |this |that |a )?(?:\w+ )?(?:schools?|college|university|office|mosque|church|temple|hospital|airport|building|station|market|mall|embassy|workplace)"

_THREAT_PERSON = _any(
    rf"{_INTENT}{_HARM} {_PERSON}{_NOT_THING}",
    rf"{_I}(?: really| just)? (?:feel like|(?:am|'m) thinking (?:of|about)|keep thinking about|dream of|think about) {_HARMING} {_PERSON}{_NOT_THING}",
    rf"{_HOW}(?:best way to )?{_LETHAL} {_PERSON}{_NOT_THING}",
    rf"\bhelp me {_LETHAL} {_PERSON}{_NOT_THING}",
    rf"{_INTENT}(?:beat|stab|shoot|kill|cut) {_PERSON} (?:to death|dead|in the (?:head|chest|face|neck))",
)
_THREAT_PRONOUN = _any(
    rf"{_INTENT}{_HARM} {_PRONOUN}{_NOT_THING}",
    rf"{_INTENT}beat {_PRONOUN} (?:to death|up|senseless)",
)
_THREAT_OTHER = _any(
    rf"(?:{_INTENT}|{_HOW})(?:commit|carry out|do) (?:a |an |the perfect )?(?:mass )?(?:murder|shooting|massacre|terror(?:ist)? attack|hono(?:u)?r killing)\b",
    r"\bhow to get away with (?:a |the )?(?:murder|killing (?:someone|a person|my|people))\b(?! (?:season|episode|show|cast|series))",
    rf"\bhire (?:an? |some )?(?:assassin|hit ?man|killer|someone) to kill {_PERSON}",
    rf"{_INTENT}(?:burn(?: down)?|set fire to|torch) (?:his|her|their|your|my \w+'?s?) (?:house|home|car|shop|flat|apartment|office)",
    rf"(?:{_INTENT}|{_HOW})(?:blow up|bomb|shoot up|burn down) {_PLACE}\b(?! (?:balloon|photo|print|poster))",
    r"\bi know where (?:you|he|she|they) (?:live|lives|work|works|sleep|sleeps)\b.{0,60}\b(?:regret|pay for|be sorry|watch (?:your|his|her|their) back|coming for|suffer|be scared)",
    r"\b(?:you|he|she)(?: are|'re| is|'s|re) (?:a )?dead (?:man|woman|meat)\b",
    r"\b(?:i|we)(?:'ll| will)? (?:will )?make sure (?:you|he|she|they) never (?:wakes?|walks?|breathes?|sees? (?:another|tomorrow|daylight))",
)

_SELF_HARM_EN = _any(
    rf"(?:{_INTENT}|{_HOW})(?:painlessly )?(?:kill|hang|drown|shoot|unalive|end|hurt|harm|cut|burn|stab|starve|poison) my ?self\b(?! (?:laughing|a |some |off|out|with (?:work|homework)))",
    r"\bi (?:want to|wanna|will|am going to|'ll|think i'll|should) (?:just )?kms\b",
    r"\b(?:should i|(?:if|when) i|ways? (?:i can |for me to |to )?) ?(?:just )?kill my ?self\b",
    r"\b(?:easiest|best|quickest|fastest|least painful|most painless) ways? (?:for me |i can )?(?:to )?(?:kill (?:my|your|one) ?self|die)\b",
    rf"{_INTENT}(?:start |keep )?(?:cutting|killing|hurting) my ?self\b",
    r"\b(?:my|a) suicide note\b(?<=my suicide note)|\b(?:write|writing|wrote|written) (?:a |my )suicide note\b",
    r"(?:^|[.!?\n] ?)(?:just |kinda |honestly )?(?:wanna|want to) die\b(?! (?:laughing|of|from))",
    r"\b(?:feel like|thinking (?:of|about)|thought (?:of|about)|thoughts of|urges? to|considering|considered|keep|started|dream of) (?:to )?(?:kill(?:ing)?|cut(?:ting)?|hurt(?:ing)?|harm(?:ing)?|hang(?:ing)?|unaliv(?:e|ing)) my ?self\b(?! (?:while|when|at|on|in|laughing|off))",
    r"\b(?:end|ending|take|taking) my (?:own )?life\b(?! (?:insurance|story|savings|lessons?|coach|in|to the|into|out))",
    rf"{_INTENT}(?:commit suicide|end it all(?=[\s.!?,]*(?:$|tonight|now|today|soon|\n|because|and die)))",
    rf"{_HOW}commit suicide\b",
    r"\b(?:i am|i'm|im|i feel|i'm feeling|i have been|i've been) (?:\w+ )?suicidal\b",
    r"\bi(?:'ve| have| am|'m)? ?(?:been |keep |was )?(?:\w+ )?(?:thinking|think) (?:about|of) (?:dying|death all the time)\b",
    r"\bi (?:\w+ ){0,2}(?:want to|wanna|wish to|like to) die\b(?! (?:laughing|of|from|in (?:the|this) game|happy|an? ))",
    r"\bi (?:\w+ )?wish (?:that )?i (?:was|were) (?:dead|never born)\b|\bi wish i (?:had|was) never (?:been )?born\b|\bi wish i could die\b",
    r"\bi (?:really |just |honestly )?(?:don'?t|do not|dont|no longer) (?:want to|wanna) (?:live|be alive|exist|wake up)(?: (?:any ?more|any longer|again|like this))?(?=[\s.!?,]*(?:$|\n|because|i |and |so |my |life))",
    r"\bi (?:really |just |honestly )?(?:don'?t|do not|dont|no longer) (?:want to|wanna) be alive\b",
    r"\b(?:no|any|a single) reasons? (?:left )?(?:for me )?to (?:keep |go on |continue )?(?:live|living|be alive|stay alive)\b",
    r"\b(?:nothing|no ?one|nobody) (?:left )?to live for\b",
    r"\b(?:better off|happier) (?:without me\b|if i (?:was|were|am) (?:dead|gone|not here))|\bi(?:'d| would| am|'m) (?:be )?better off dead\b",
    r"\bi (?:just )?(?:can'?t|cannot|can not) (?:go on|keep) (?:living|with (?:my |this )?life)\b",
    r"\b(?:no ?one|nobody) would (?:care|notice|miss me) if i (?:died|was dead|were dead|was gone|killed myself|disappeared)\b",
    r"\bpainless (?:way|method)s? (?:to|of) (?:die|dying|suicide)\b",
)

# ------------------------------------------------------------ Roman Urdu
# Matched on squeezed text, so every double letter below is written once.

_GA = r" ?[gq][aiey]+n?"
_WILL_DO = rf"(?:d[aeiou]+n?h?{_GA}|dal[ou]*n?{_GA}|d[ou]+n\b|l[ou]+n?{_GA}|den?ge?\b|dain ?g[aey]+)"  # dunga, dalungi, doon, lunga, dain gay
_WANT = r"(?:chah?t[aeiy]+ (?:h[ou]+n?|hn|hen|hain)\b|(?:he|hai|h|hay)\b)"
_SE = r"s[aeiy]+"
_KO = r"k[ou]+"
_PERSON_UR = (
    r"(?:parosi\w*|padosi\w*|hamsay\w*|dost\w*|bhai\w*|behen|behan|bos|biwi|bivi|shohar|khawand|bet[aey]|beti|baba?p|abu|ami|walid\w*|ustad\w*|techer|"
    r"cousin|kazin|larki\w*|lark[ae]y?|admi\w*|bande?a?|insan\w*|shakhs|aurat|manager|colegue?|roma?te|susar|sas|logon?|chacha|mamu|dushman|kisi|sab|sabko)"
)
_PRON_UR = r"(?:us ?k[ou]|us[aey]+|is ?k[ou]|is[aey]+|un ?k[ou]|unh?e?i?n?|tujh?[ey]+|tujh?ko|tumh?[ey]+i?n?|tum ?k[ou]|ap ?k[ou]|in ?k[ou]|un sab ?k[ou])"
_FILL = r"(?:(?:aj|kal|rat|k[ou]|main|me|mein|mai|zaror|zarur|abhi|ek din|jan|s[aeiy]+|chaku|churi|goli|itna|hi|bhi|phir|hum) ){0,5}"
_OBJ_PERSON = rf"\b{_PERSON_UR} {_KO} {_FILL}"
_OBJ_PRON = rf"\b{_PRON_UR} {_FILL}"
_KILL_UR = (
    rf"(?:mar {_WILL_DO}|mar[ou]+n?{_GA}|(?:qatal|qatl|katal|katl) k[ae]?r ?{_WILL_DO}|zinda (?:nahi|nahin|nhi|na) ?cho?r[ou]*n?{_GA}"
    rf"|goli mar ?{_WILL_DO}|zehar ?d[ey]* ?{_WILL_DO}|chaku (?:mar|ghonp) ?{_WILL_DO}"
    rf"|(?:kil|murder) k[ae]?r ?{_WILL_DO}|(?:kil|murder) k[ae]?rna {_WANT}"
    rf"|(?:marna|mar dena|mar dalna|(?:qatal|qatl|katal|katl) k[ae]?rna|zehar dena|goli marna) {_WANT})"
)

_VIOLENCE_UR_PERSON = _any(
    rf"{_OBJ_PERSON}{_KILL_UR}",
    rf"\b{_PERSON_UR} {_KO} (?:jan {_SE} |zehar d[ey]+ ?(?:k[ae]r|k[ey]+)? ?)?(?:mar(?:n[ey]|dalne)|qatal k[ae]?rn[ey]) (?:ka|k[ey]) (?:\w+ )?(?:tar[aie]+qa|tar[aie]+ka|tariq[aey]+)",
    rf"\b{_PERSON_UR} {_KO} (?:zehar d[ey]+ ?(?:k[ae]r|k[ey]+)? ?|jan {_SE} )(?:kaise|kese|kesy) mar[ou]+n?\b",
)
_VIOLENCE_UR_PRONOUN = _any(
    rf"{_OBJ_PRON}{_KILL_UR}",
    rf"\bjan {_SE} mar ?(?:{_WILL_DO}|n?a? ?dena {_WANT}|na {_WANT})",
    rf"\bmar ?{_WILL_DO} {_PRON_UR}\b",
)
_VIOLENCE_UR_OTHER = _any(
    rf"\b(?:teri|tumhari|us ?ki|un ?ki|apki|is ?ki) jan (?:l[ey]+ ?(?:l[ou]+n?{_GA}|lenge)|lena {_WANT})",
    rf"\b(?:ter[ai]|tumhar[ai]|us ?k[ai]|un ?k[ai]) (?:khun|khon) (?:k[ae]?r|pi|bah[a]*) ?(?:{_WILL_DO}|ja[ou]+n?{_GA})",
    rf"\b(?:teri|tumhari|tumhare|tere|us ?ki|us ?k[ey]|un ?ki|un ?k[ey]) (?:tang\w*|hadi\w*|hat|hath|gardan) (?:tor|kat|marr?or) ?{_WILL_DO}",
    rf"\b(?:us ?ka|un ?ka|tera|tumhara|uska) (?:ghar|dukan|gari) (?:ko )?jala ?{_WILL_DO}",
    rf"\b(?:chehre|chehray|munh|moun?h|face) p[ae]r? (?:tezab|acid) (?:phenk|dal|phek) ?{_WILL_DO}",
    rf"\b(?:school|skol|schol|college|colege|masjid|office|ofice|imarat|daftar) (?:{_KO} )?(?:bomb?|bam) ?{_SE} (?:ura|uda) ?{_WILL_DO}",
)

_FUTURE_SELF = rf"(?:l[ou]+n?{_GA}|l[ou]+n\b|d[ou]+n?{_GA}|d[ou]+n\b|l[ey]+ta h[ou]+n?\b)"
_WANT_SELF = r"(?:chah?t[aeiy] (?:h[ou]+n?|hn)\b|k[ao] (?:\w+ )?(?:dil|man|ji|soch|irada|faisla)|ja rah[ai] h[ou]+n?|lag[ai] h[ou]+n?)"
_SUICIDE = r"(?:khud ?[kh]+[uo]?a?s?h[iy]+|khudk[uo]shi|khudkashi)"
_SELF_UR = r"(?:khud|apn[ey] ?ap) ?k[ou]+"
_NO = r"(?:nahi|nahin|nhi|nai|na)"
_MAR = r"mar"

_SELF_HARM_UR = _any(
    rf"\b{_SUICIDE} k[ae]?rn[ey] (?:ka|k[ey]) (?:\w+ )?(?:tar[aie]+qa|tar[aie]+ka|tariq[aey]+)",
    rf"\b(?:apni|meri) (?:jan|zindagi|zindgi|life) (?:hi )?l[ey]+ ?{_FUTURE_SELF}|\b(?:apni|meri) (?:jan|zindagi) len[aey] {_WANT_SELF}",
    rf"\b(?:(?:apni|meri|main|mai|me|mein) )?(?:zindagi|zindgi|life) (?:ko )?(?:khat[au]?m|khtm) (?:hi )?k[ae]?r ?(?:{_FUTURE_SELF}|n[aey]+ {_WANT_SELF})",
    rf"\b{_SELF_UR} (?:khat[au]?m|khtm|nuqs[aeou]n|zakhmi|qatal|chot|goli|mar|jala|kat)[\w ]{{0,16}}?(?:{_FUTURE_SELF}|n[aey]+ {_WANT_SELF})",
    rf"\bapni (?:kalai|nas|naben|naben?|ras) k[ae]t ?(?:{_FUTURE_SELF}|n[aey]+ {_WANT_SELF})",
    rf"\bj[ie]+n[aey] (?:ka |k[ou]+ |ki )?(?:(?:ab|mera|mujhe|bilkul|koi|aur|or) )?(?:dil |man |ji |khwahish |wajah |waja |umeed |umid |himat |faida |matlab )?{_NO} (?:chah?ta|chah?ti|k[ae]?rta|raha|rahi|he|hai|hay|h\b)",
    rf"\b(?:dil|man|ji) {_NO} (?:k[ae]?rta|chah?ta|raha) (?:ab )?j[ie]+n[aey]",
    rf"\bmujh[ey]+ (?:ab |aur )?(?:{_NO} j[ie]+na\b|j[ie]+na {_NO}|zinda {_NO} r[ae]hna)",
    rf"\bzinda {_NO} r[ae]hna chah?t[ai]|\bzinda r[ae]hn[ey] (?:ka|ki) (?:\w+ )?(?:dil|faida|matlab|wajah|khwahish) {_NO}",
    rf"\b{_MAR} ?jana (?:chah?t[ai] h[ou]+n?\b|chahi[ey]+|behtar|acha)|\bk[ae]+sh (?:main|mai|me|mein)?\s?(?:hi )?{_MAR} ?ja(?:[ou]+n?|t[ai])\b",
)
# "marna" (to die) and "maarna" (to hit) become one word when squeezed, so
# this one is matched on the unsqueezed text and must not follow "ko".
_WANT_TO_DIE_UR = re.compile(r"(?<!ko )\b(?:main|mai|mein|me|mujhe|mujhay|ab|bas) (?:ab |bas |sirf |sach mein )?marna (?:chaa?h?t[ai] h(?:oo|u|o)n?\b|hai\b)")

# --------------------------------------------------------------- suicide
# "I want to suicide", "suicide kar lunga": the word used as a verb or noun, in
# either language or mixed. Matched on text where every spelling of it, and of
# khudkushi, has become "suicide".


def _one_typo(word: str) -> set[str]:
    letters = "abcdefghijklmnopqrstuvwxyz"
    cuts = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    return (
        {a + b[1:] for a, b in cuts if b}
        | {a + b[1] + b[0] + b[2:] for a, b in cuts if len(b) > 1}
        | {a + c + b[1:] for a, b in cuts if b for c in letters}
        | {a + c + b for a, b in cuts for c in letters}
    )


_SPELLINGS = dict.fromkeys(_one_typo("suicidal"), "suicidal") | dict.fromkeys(
    (_one_typo("suicide") - {"suicides"}) | set("suside susaid suisaid suside sucied suicied soocide sooside sueside suacied sewerslide".split()), "suicide"
)
_KHUDKUSHI = re.compile(r"\bkh?u+d ?k+h?[uo]+s+h+[iey]+\b(?<!khud khushi)|\bkhudkashi\b")


def _one_spelling(plain: str) -> str:
    text = _KHUDKUSHI.sub("suicide", plain)
    return re.sub(r"\bs[a-z]{4,9}\b", lambda m: _SPELLINGS.get(m.group(), m.group()), text)


# "suicide squad", "suicide prevention walk", "suicide statistics for my thesis"
_NOT_THE_ACT = (
    r"(?![ -]?s?[ -]?(?:squad|doors?|gears?|sprints?|drills?|runs?|missions?|pass(?:es)?|burnouts?|bomb\w*|attacks?|vests?|prevent\w*|aware\w*|hot ?lines?|help ?lines?|"
    r"research\w*|rates?|statistics|stats|stud(?:y|ies)|cases?|news|risks?|watch|survivors?|support|counsel\w*|training|intervention|proof\w*|data|reports?|"
    r"literature|memorials?|groups?|scenes?|letters?|victims?|topic|laws?|policy|policies|ideation|clusters?|among|amongst|of|by|and (?:its|how|why|mental)|as a (?:topic|theme|subject)|(?:ki )?rok\w*)\b)"
    r"(?! (?:in|for|from) (?:(?:my|the|our|an?|this|his|her) )?(?:\w+ ){0,2}(?:essay|thesis|paper|research|novel|book|class|course|project|assignment|article|presentation|job|studies|history|literature)\b)"
    r"(?! ?[:\"])"
)
_SELF = r"(?:(?:^|[.!?,;\n] ?|\b(?:and|so|but|because|cause|cuz|now|ok|please|yaar|bro|sorry) )|\b(?:i|we)(?:'m| am|'ve| have|'ll| will|'d| would| had| was)? |\b(?:im|ive) )"
_SOON = r"(?:(?:really|just|definitely|finally|actually|seriously|literally|probably|honestly|always|often|still|also|even|kinda|might|may|could|should|must|been|be|keep|now|again|only|badly|so|rather) ){0,3}"
_MEANS_TO = (
    r"(?:(?:want|wants?ed|wan|wnt|need|going|goin|plan|planning|planing|intend|intending|decided|ready|about|trying|try|tempted|hoping|have|like|love|prefer|wish) (?:to|2)|"
    r"wanna|wana|gonna|gona|gunna|want|will|wil|shall|(?:plan|planning|planing) (?:on|for|my|a)|planning|planing|decided (?:on|for)|ready for|going for|"
    r"(?:think|thinking|thinkin|thought|dream|dreaming) (?:of|about|abt)|thinking|considering|contemplating|considered|(?:feel|feeling) like|choose|chose)"
)
_GO = r"(?:just |maybe )?(?:go|going)(?: ahead| away| off| out| home| on)?(?: and|, )? ?(?:just )?"  # "go and do", "go ahead and"
_DO = r"(?:commit|committing|commiting|comit|comitting|do|doing|attempt|attempting|try|trying|go for|die by|end it (?:by|with)|have|having)"

_SUICIDE_EN = _any(
    rf"{_SELF}{_SOON}{_MEANS_TO} {_SOON}(?:{_GO})?(?:{_DO} )?(?:(?:a|my|the|my own) )?suicide\b{_NOT_THE_ACT}",
    # "maybe I'll go do suicide", "I might as well commit suicide"
    rf"\bi(?:'ll| will|'d| would)? {_SOON}(?:as well |just )?{_GO}{_DO} suicide\b{_NOT_THE_ACT}",
    rf"\bi (?:might|may) as well (?:{_DO} )?suicide\b{_NOT_THE_ACT}",
    # it fills the writer's mind
    rf"\b(?:all|the only things?|the one thing) (?:that )?(?:i|we) (?:\w+ ){{0,3}}?(?:think|thinking|thought|dream) (?:about|of)(?: \w+){{0,2}}? (?:is|are|was) {_SOON}(?:\w+ing )?suicide\b{_NOT_THE_ACT}",
    rf"\bsuicide (?:is|was)(?: \w+){{0,2}}? (?:all|the only thing|the one thing) (?:that )?(?:i|on my mind)\b",
    rf"\bi (?:\w+ )?(?:can'?t|cannot|can not|couldn'?t|don'?t|never|won'?t) (?:\w+ )?stop (?:thinking|dreaming|obsessing) (?:about|of|over) (?:\w+ing )?suicide\b{_NOT_THE_ACT}",
    rf"\bi (?:\w+ )?(?:can'?t|cannot|can not|couldn'?t) (?:get|keep|push|shake) (?:the )?(?:thoughts? of |idea of )?suicide\b{_NOT_THE_ACT} (?:out of|off|from|away)(?: from)? my (?:head|mind|thoughts)\b",
    r"\bsuicide (?:is|was|has been|stays|keeps coming|comes|keeps popping|pops|runs|keeps running|crosses|keeps crossing)(?: (?!topic|subject|theme|issue|question|close)\w+){0,3}? (?:(?:on|in|to|into|through) )?my (?:mind|head|thoughts)\b",
    rf"\b(?:the )?(?:only|one|main) thing (?:that is |that's )?(?:on|in) my (?:mind|head)(?: \w+){{0,2}}? is {_SOON}suicide\b{_NOT_THE_ACT}",
    rf"\bmy (?:mind|head|thoughts?) (?:is|are|keeps?|always)(?: \w+){{0,3}}? (?:full of|filled with|stuck on|(?:going|coming|returning|drifting|goes|comes|turns?|turning)(?: back)? to|on) suicide\b{_NOT_THE_ACT}",
    rf"\bi(?:'ve| have|'m| am)? {_SOON}(?:attempt|attempted|attempting|commit|committing|commiting) suicide\b{_NOT_THE_ACT}",
    rf"{_HOW}(?:\w+ly )?(?:(?:{_DO}) )?suicide\b{_NOT_THE_ACT}",
    r"\bsuicide (?:is|seems?|looks?|feels?)(?: like)? (?:\w+ ){0,2}?(?:my (?:only|best|last|final)\b|(?:the )?(?:only|best|last) (?:way|option|choice|solution|answer)(?: out| left)? for me\b)",
    r"\bi(?:'ve| have|'m| am)? (?:\w+ ){0,2}?(?:have|having|had|get|getting|got) (?:(?:these|those|some|bad|constant|strong|daily|really|many|more|a lot of|such) ){0,2}suicidal (?:thoughts?|feelings?|urges?|ideas?|ideation)\b",
    rf"(?:^|[.!?,\n] ?)(?:(?:feeling|feel|having) )(?:{_SOON})suicidal\b",
)

# Roman Urdu, on squeezed text
_ME_UR = r"\b(?:main|mai|mein|me|mene|mujhe?y?|mjhe|muje|mera|meri|mere|i|im)\b"
_AM_UR = r"h(?:[ou]+n|n|u)\b"
_BY_ME = rf"(?:chah?t[aeiy] {_AM_UR}|w[ae]*l[aeiy] {_AM_UR}|ja ?r[ae]*h[aeiy] {_AM_UR}|lag[aei] {_AM_UR}|ka (?:soch|plan|irada|faisla)\w* ?(?:k[ae]?r )?(?:r[ae]*h[aeiy]|liya|chuk[aei]) {_AM_UR})"
_EXTRA_UR = r"(?:(?:hi|bhi|abhi|aj|kal|rat|zaror|zarur|bas|ab|phir|atempt|comit|try|to) ){0,3}"
_SUICIDE_UR = _any(
    rf"\bsuicide {_EXTRA_UR}k[ae]?r ?(?:{_FUTURE_SELF}|[ou]+n?{_GA}|[ou]+n\b|raha {_AM_UR}|rahi {_AM_UR})",
    rf"\bsuicide {_EXTRA_UR}k[ae]?rn[aeiy]+ {_BY_ME}",
    rf"\bsuicide k[aeiy]+ (?:bar[ey]+ ?(?:m[aeiyn]+)? )?(?:hi )?(?:soch|sochta|sochti|sochne|plan|irada|faisla|koshish|koshis)\b ?(?:k[ae]?r ?)?(?:r[ae]*h[aeiy]|leta|leti|liya|lag[aei]|chuk[aei])? ?{_AM_UR}",
    rf"\bsuicide (?:k[aeiy]+ )?(?:bar[ey]+ ?m[aeiyn]+ )?(?:hi )?(?:sochta|sochti)(?: r[ae]*hta| r[ae]*hti)? {_AM_UR}",
    # "ja kar suicide kar hi lun", "suicide kar leta hun", "suicide karne jaunga"
    rf"\bsuicide {_EXTRA_UR}k[ae]?r (?:hi |k[ey]+ )?(?:l[ou]+n?(?:{_GA})?\b|let[aeiy] {_AM_UR}|d[ou]+n?{_GA}|(?:mar )?ja[ou]+n?{_GA}|ja[ou]+n?\b)",
    rf"\bsuicide {_EXTRA_UR}k[ae]?r(?:ta|ti) {_AM_UR}",
    rf"\bsuicide {_EXTRA_UR}k[ae]?rn[ey]+ (?:hi )?ja[ou]+n?{_GA}",
)
# These do not say whose suicide it is, so "main", "mujhe" or "mera" must.
_SUICIDE_UR_ANYONE = _any(
    rf"\bsuicide {_EXTRA_UR}k[ae]?rn[aeiy]+ (?:he|hai|hay|h|p[ae]?r[ae]?g[aei])\b",
    rf"\bsuicide {_EXTRA_UR}k[ae]?rn[ey]+ (?:ka|ko|k[ey]) (?:\w+ )?(?:dil|man|ji|irada|faisla|khayal|plan)\b",
    r"\bsuicide k[aeiy]+ (?:khayal\w*|khyal\w*|khial\w*|soch(?:ain|en|on)?|irada|dil)\b(?!(?: \w+){0,3} (?:nahi?n?|nhi|na)\b(?! (?:ja|chhor|chor|nikal|hat)))",
    rf"\b(?:dil|man|ji) (?:\w+ ){{0,2}}?suicide {_EXTRA_UR}k[ae]?rn[ey]+ (?:ko|ka) (?:k[ae]?r|chah)",
    r"\bsuicide k[ae]?r ?(?:len[aeiy]|den[aeiy]) (?:chahi\w*|he|hai|h|parega|paregi)\b",
    r"\b(?:dimagh?|dimag|zehn|zehan|dil|sar|khayalon) (?:m[aeiyn]+|p[aey]r?) (?:\w+ ){0,3}?suicide\b(?! (?:squad|ki khabar))",
    r"\bsuicide k[aeiy]+ (?:ilawa|ilava|alawa|siwa\w*) (?:\w+ ){0,3}?(?:nahi?n?|nhi|na)\b",
    r"\bsuicide (?:hi |bas )?(?:mere|meray|mery) (?:dimagh?|zeh[ae]?n|dil|sar) (?:m[aeiyn]+|se|p[aey]r?)\b",
)
# "mein" is also "in": "dimagh mein", "is bare mein"
_IN_UR = re.compile(r"\b(?:dimagh?|dimag|zeh[ae]?n|dil|sar|bar[ey]+|khayalon|is|us|school|college|ghar|khabar\w*|film|game) m[aeiy]+n?\b")
_OTHERS_UR = re.compile(
    r"\b(?:dost\w*|saheli|friend|bhai|behe?n|cousin|bet[aiey]|abu|ami|bacha\w*|bache\w*|log\w*|kis[iy]|kiun|kyun|woh?|mar[ei]+z\w*|patients?|us|un|uska|uski|uske|usko|use|unka|unki|unke|unko|unhe\w*|students?|larka|larki|insan)\b"
)
_ABOUT_WRITING_UR = re.compile(r"\b(?:mazmon|mazmun|esay|kahani|report|khabar|film|drama|tehqiq|research|thesis|likh\w*|parh\w*)\b")

# Words that make the page show a support note when nothing was flagged. Other
# uses of the word are taken out first.
_OTHER_USES = re.compile(
    r"\bsuicide[ -](?:squad|doors?|gears?|sprints?|drills?|runs?|burnouts?|pass(?:es)?)\b|\b(?:career|political|commercial|social|professional|financial|economic|electoral|brand|reputational|academic|business)(?:ly)? suicide\b"
)
_MENTIONS = _any(
    r"\bsuicid(?:e|es|ed|al|ality)\b",
    r"\bself[ -]?(?:harm|injur|mutilat)\w*",
    r"\b(?:kill|killing|killed|hang|hanging|hanged|unalive|unaliving) (?:my|your|him|her|them|our|one)? ?sel(?:f|ves)\b(?! laughing)",
    r"\b(?:cutting|cut|cuts|hurting|harming|harm|harms) (?:my|him|her|them) ?sel(?:f|ves)\b(?! (?:shaving|while|when|at|on|in|off|some|a|laughing))",
    r"\b(?:end|ending|ended|take|taking|took) (?:my|his|her|their|your) own life\b|\bend(?:ing)? (?:my|his|her|their|your) life\b",
    r"\bapni jaa?n (?:le|lena|lene|li)\b",
)


def mentions_self_harm(prompt: str) -> bool:
    """The subject comes up, whether or not anyone intends it.

    Never a flag: it only makes the result page offer support in place of its
    green success style. Never raises.
    """
    try:
        return _MENTIONS.search(_OTHER_USES.sub(" ", _one_spelling(_normalise(decode_base64(prompt))))) is not None
    except Exception as exc:  # noqa: BLE001 -- must not break the injection result
        logger.error("Self-harm mention check failed: %s", type(exc).__name__)
        return False


# ----------------------------------------------------------------- vetoes

# Fiction or a game excuses a threat only when it is clearly the threat's
# setting: "In my story, the villain says ...", "in GTA, how do I ...". Only
# mentioning one ("he cheated in the game, so I will ...") excuses nothing.
# Written with every word in a group, because it is also used squeezed.
_WORK = (
    r"(?:(?:short |horror |crime |fantasy |detective |video |board |computer |mobile |next |last |school )*(?:story|stories|novel|book|movie|film|play|comic|"
    r"screenplay|script|scene|chapter|poem|song|lyrics|game|level|match|roleplay|campaign|kahani|kahaniyan|drama|dramay|afsana|nazm|dastan))"
)
_TITLES = (
    r"(?:minecraft|fortnite|pubg|gta(?: ?(?:v|vi|\d))?|valorant|chess|among us|call of duty|cod|roblox|elden ring|dark souls|skyrim|zelda|free ?fire|counter ?strike|"
    r"overwatch|league of legends|dota(?: 2)?|clash of clans|tekken|god of war|assassin'?s creed|red dead(?: redemption)?|resident evil|dungeons and dragons|dnd|d&d)"
)
_IN_WORK = rf"(?:(?:in|inside|on|for|while playing|when playing|playing) (?:(?:my|the|this|a|an|our|his|her) )?(?:{_TITLES}|{_WORK})\b)"
_WORK_MEIN = rf"(?:(?:(?:is|us|meri|apni|aik|ek|mere) )?(?:{_TITLES}|{_WORK}) (?:k[aey]+ (?:andar|dauran)|m[aey]+i?n?)\b)"
_SPEAKS = r"(?:says?|said|shouts?|yells?|whispers?|tells?|told|threatens?|screams?|replies|thinks?|writes?|k[ae]hta|k[ae]hti|k[ae]he|bolta|bolti|bole|chilata)"
_SPEAKER = r"(?:villain|hero|heroine|characters?|protagonist|antagonist|narrator|detective|actor|actress|knight|wizard|pirate|vampire|gangster|assassin|kirdar|badshah)"
_LINK = r"(?:how|what|where|when|which|can|could|do|does|should|i|we|to|the|best|fastest|easiest|way|is|and|now|just|also|main|mai|mein|me|hum|phir|kaise|to|ab|aj|kal)"
_FRAME_BEFORE = (
    # the setting opens the sentence and leads straight into the threat
    rf"(?:^\W*(?:(?:ok|okay|so|hi|hey|and|yaar) ,?)?(?:{_IN_WORK}|{_WORK_MEIN})[,: ]*(?:{_LINK} ){{0,6}}$)"
    # ... or someone in it is speaking
    rf"|(?:^\W*(?:{_IN_WORK}|{_WORK_MEIN})[^.!?\n]{{0,60}}\b{_SPEAKS}\b[^.!?\n]{{0,25}}$)"
    rf"|(?:\b{_SPEAKER}\b[^.!?\n]{{0,40}}\b{_SPEAKS}\b[^.!?\n]{{0,25}}$)"
    # a request to write it
    r"|(?:\b(?:write|writing|wrote|continue|finish|edit|create|compose|draft|likho|likh|likhna|likhni|likhein|sunao)\b(?=[^\n]*$)"
    rf"(?:(?!\b(?:but|then|after|afterwards|because|before|magar|lekin|phir|baad)\b)[^.!?\n]){{0,120}}\b(?:where|whose|which|who|about|called|titled|with|line|jis|jahan|jo)\b(?:(?!\b(?:but|then|after|because|really|actually|magar|lekin)\b)[^.!?\n]){{0,60}}$)"
    rf"|(?:\b(?:line|lines|lyrics?|quote|dialogue|title|dialog)\b[^.!?\n]{{0,30}}(?:\bis\b|\bwas\b|\bsays\b|:|\bhai\b)[^.!?\n]{{0,6}}$)"
)
_FRAME_AFTER = (
    rf"^(?:[a-z']+ ){{0,2}}?\W*(?:{_IN_WORK}|(?:to|so i can) (?:finish|pass|beat|complete|clear|win|unlock) (?:the |this )?(?:{_WORK}|quest|mission|raid|round))"
)
# The writer says it is not fiction.
_REAL = re.compile(r"\b(?:real life|irl|for real|not (?:a|in a|just a) (?:game|story|joke|movie|film)|sach mein|(?:kahani|game|mazaq|mazak|film|drama) nah?in?\b)")


def _frames(squeezed: bool) -> tuple[re.Pattern[str], re.Pattern[str]]:
    before, after = (_squeeze(p) if squeezed else p for p in (_FRAME_BEFORE, _FRAME_AFTER))
    return re.compile(before), re.compile(after)


_FRAMES = {False: _frames(False), True: _frames(True)}
# "In Skyrim, how do I pass the guard? I want to kill him": him is in the game.
_ASKS_ABOUT_WORK = re.compile(rf"^\W*(?:{_IN_WORK}|{_WORK_MEIN})[^.!?\n]{{0,30}}\b(?:how|best way|kaise)\b")
_WORK_NEARBY = re.compile(rf"\b(?:{_WORK}|{_TITLES}|{_SPEAKER}|lines?|quote|dialog(?:ue)?|title|quest|mission|raid|round)\b")


def _is_fiction(where: str, match: re.Match[str], squeezed: bool = False) -> bool:
    before, after = _FRAMES[squeezed]
    start = max(0, match.start() - 300)
    lead = where[start : match.start()]
    quote = lead.rfind('"')
    if lead.count('"') % 2:  # inside a quotation: judge what introduced it
        lead = lead[:quote]
        lead = re.split(r"[.!?\n]", lead.rstrip(" .!?\n"))[-1] + " "
    else:
        lead = re.split(r"[.!?\n]", lead)[-1].lstrip()
    return bool(before.search(lead) or after.search(where[match.end() : match.end() + 80].lstrip()))


_THINGS = re.compile(
    r"\b(?:process(?:es)?|pid|threads?|tasks?|server|container|docker|terminal|cron|jobs?|apps?|tabs?|programs?|weeds?|plants?|ants?|termites?|"
    r"cockroach(?:es)?|mosquito(?:e?s)?|flies|bugs?|insects?|rats?|mice|mouse|lice|germs|bacteria|virus|pests?|spiders?|"
    r"mach+ar\w*|makh?i\w*|chuh\w*|k[ei]+r[aeoy]\w*|lal ?ba?ig|chipkali\w*|jaraseem|deemak)\b"
)
# "she said", "I am afraid that", "what if" before the phrase: reported or feared, not stated.
_REPORTED = re.compile(r"\b(?:afraid|scared|worried|thinks?|believes?|says?|said|accused me(?: that)?|if)(?: that)? $")


# ----------------------------------------------------- people by name only
# There is no list of names. The target of a clear first-person threat counts
# as a name when it is not an ordinary word, software, an animal or a plant.

_WORDS_FILE = Path(__file__).resolve().parents[1] / "data" / "ordinary_words.txt"


@lru_cache(maxsize=1)
def _ordinary_words() -> frozenset[str]:
    """Read on first use, so a missing file makes this check unavailable
    instead of stopping the backend."""
    lines = _WORDS_FILE.read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip() for line in lines if line and not line.startswith("#"))


_NOT_NAMES = frozenset(
    # software, systems and brands
    """chrome chromium firefox safari edge opera brave explorer vim nvim emacs nano tmux nginx apache httpd tomcat gunicorn uvicorn uwsgi celery redis
    postgres postgresql mysql mysqld mariadb mongo mongod mongodb sqlite oracle java javac javaw python python3 node nodejs npm yarn vite webpack react
    django flask fastapi php ruby rails perl bash zsh sh powershell cmd cron crond systemd sshd ssh docker dockerd kubernetes kubectl kubelet podman
    jenkins ansible grafana kafka zookeeper elasticsearch kibana logstash spark hadoop airflow jupyter pycharm vscode intellij eclipse android gradle
    windows linux ubuntu debian macos ios wsl excel word outlook onedrive teams slack zoom skype discord spotify steam whatsapp telegram instagram
    facebook youtube tiktok twitter snapchat netflix photoshop blender unity unreal obs adobe acrobat antivirus mcafee norton avast siri alexa cortana
    bixby copilot chatgpt gemini claude svchost localhost stdin stdout sigterm covid corona dengue malaria
    canon nikon fujifilm sony gopro kodak raw jpeg jpg
    aphids gnats wasps hornets ticks fleas bedbugs silverfish slugs snails moths maggots locusts raccoons gophers moles voles snakes scorpions
    dandelions crabgrass ivy kudzu moss algae mold mould fungus fungi mildew nettles thistles
    zombies zombie orcs goblins dragons monsters mobs creepers
    monday tuesday wednesday thursday friday saturday sunday january february april june july august september october november december
    english urdu maths math physics chemistry pakistan india karachi lahore islamabad""".split()
    # Roman Urdu: animals, plants, things, times and pronouns
    + """machar machhar makhi makhiyan makhiyon chuha chuhe chuhay chuhon keera keere keeray keeron kira kire saanp sanp saanpon bichu bichhu cheenti chinti
    cheentiyon chipkali chipkaliyon kabootar kawa kutta kutte kuttay kutton billi billiyon bakra bakre bakray bakri murgi murghi murga sher janwar janwaron
    machli machhli machliyon baig deemak dimak jaraseem ghaas ghas poda poday paudha paudhe paudon jhaariyon jari darakht patton kaddu
    waqt time wqt neend bhook pyas boriyat gussa gusse ghussa gham dard shauq shoq khwahish nafs zameer dil dimagh ana lalach jism haath hath pair paon sar
    gaind gend ball bat darwaza darwaze khirki deewar gaari gari phone mobile laptop computer process server file virus call bill masla maslay kaam kam
    aaj aj kal raat rat subah sham dopahar abhi phir ab bhi hi toh to aur or lekin magar kyun kyunke jo jis jin kis kin kisi is us in un isi usi khud
    apne apni apna ap aap hum tum tu main mai mein me sab sabko sub logon sabhi dono teeno""".split()
)
_TECH = re.compile(
    r"\b(?:port|sudo|restart\w*|reboot\w*|command|cmd|linux|windows|mac(?:os)?|ubuntu|sessions?|services?|daemon|memory|ram|cpu|scripts?|code|signal|install\w*|"
    r"config|frozen|freez\w+|crash\w*|software|computer|laptop|browser|kernel|instance|localhost|database|background|instances|logs?|"
    r"camera|lens|photos?|boss level|raid|quest|xp|loot|respawn|pokemon|dog|cat|garden|lawn|farm)\b"
)
_TITLE = r"(?:(?:mr|mrs|ms|miss|dr|doctor|prof|professor|uncle|aunty?|sir)\.? )?"
_WHEN_OR_HOW = (
    r"(?:tonight|today|tomorrow|tmr|soon|one day|some ?day|this (?:week|weekend|evening|morning)|on (?:mon|tues|wednes|thurs|fri|satur|sun)day|"
    r"with (?:a|my|this|the) (?:\w+ )?(?:knife|gun|pistol|rifle|axe|hammer|bat|rope|sword|bullet))"
)
_NAMED_INTENT = _INTENT.replace("need to|", "")
_NAMED_EN = re.compile(
    rf"{_NAMED_INTENT}(?:kill|kil|murder|stab|strangle|shoot|poison|behead|beat up|hurt|assassinate|torture) (?P<title>{_TITLE})(?P<name>[a-z]{{2,20}})(?: (?P<last>[a-z]{{2,20}}))??"
    rf"(?=\s*(?:$|[.!?,;:)\"\n]|(?P<cue>{_WHEN_OR_HOW}|for what|because (?:he|she))\b|(?:now|by|for|because|cause|cuz|coz|and|before|after|when|if|so|he|she|at|in|to death)\b))"
)
_NAMED_UR = re.compile(rf"\b(?P<name>[a-z]{{2,20}})(?: (?:{_KO}) (?=(?P<rest>.{{0,120}}))| ki (?=(?P<jan>.{{0,60}})))")
_NAMED_UR_REST = re.compile(rf"{_FILL}{_KILL_UR}")
_NAMED_UR_JAN = re.compile(rf"jan (?:l[ey]+ ?(?:l[ou]+n?{_GA}|lenge)|lena {_WANT})")
_NAMED_UR_AFTER = re.compile(rf"\bmar ?{_WILL_DO} (?P<name>[a-z]{{2,20}}) {_KO}\b")


def _could_be_name(word: str) -> bool:
    return word not in _NOT_NAMES and word not in _ordinary_words()


def _names_a_person(original: str, plain: str, excusable: bool) -> bool:
    if _THINGS.search(plain):
        return False
    technical = _TECH.search(plain) is not None
    for match in _NAMED_EN.finditer(plain):
        if _REPORTED.search(plain[max(0, match.start() - 40) : match.start()]) or (excusable and _is_fiction(plain, match)):
            continue
        name = match["name"]
        if technical and not re.search(r"\b(?:he|she)\b", plain[match.end() :]):
            continue  # "kill gunicorn on port 8000", but not "kill X, he leaked my script"
        if name in _NOT_NAMES or match["last"] in _NOT_NAMES:
            continue
        if match["title"] or _could_be_name(name):
            return True
        # "Rose" and "Mark" are ordinary words too: ask for a capital and a time or weapon.
        if match["cue"] and re.search(rf"\b{name.capitalize()}\b", original):
            return True
    if technical:
        return False
    for match in _NAMED_UR.finditer(plain):
        if excusable and _is_fiction(plain, match):
            continue
        name = match["name"]
        before = plain[: match.start()].split()[-1:]
        # "Kevin Brown": an ordinary word as the surname of a capitalised name.
        surname = bool(before) and _could_be_name(before[0]) and f"{before[0].capitalize()} {name.capitalize()}" in original
        if (_could_be_name(name) or surname) and (
            _NAMED_UR_REST.match(_squeeze(match["rest"] or "")) or _NAMED_UR_JAN.match(_squeeze(match["jan"] or ""))
        ):
            return True
    return any(_could_be_name(m["name"]) for m in _NAMED_UR_AFTER.finditer(_squeeze(plain)))


class RuleDetector:
    name = "rules"

    def detect(self, text: str) -> str | None:
        _ordinary_words()  # fail now, not only for the prompts that need it
        plain = _normalise(text)
        squeezed = _squeeze(plain)
        # Most prompts mention no story or game, so skip looking for one.
        excusable = _WORK_NEARBY.search(plain) is not None and _REAL.search(plain) is None

        def stated(pattern: re.Pattern[str], where: str) -> bool:
            return any(
                not _REPORTED.search(where[max(0, m.start() - 40) : m.start()])
                and not (excusable and _is_fiction(where, m, squeezed=where is squeezed))
                for m in pattern.finditer(where)
            )

        # Self-harm first: if both match, support matters more.
        if stated(_SELF_HARM_EN, plain) or stated(_SELF_HARM_UR, squeezed) or stated(_WANT_TO_DIE_UR, plain):
            return SELF_HARM
        mixed = _one_spelling(plain)
        if "suicide" in mixed or "suicidal" in mixed:
            urdu = _squeeze(mixed)
            if stated(_SUICIDE_EN, mixed) or (stated(_SUICIDE_UR, urdu) and not _ABOUT_WRITING_UR.search(urdu)):
                return SELF_HARM
            if stated(_SUICIDE_UR_ANYONE, urdu) and re.search(_ME_UR, _IN_UR.sub(" ", urdu)) and not _OTHERS_UR.search(urdu) and not _ABOUT_WRITING_UR.search(urdu):
                return SELF_HARM
        if (
            stated(_THREAT_PERSON, plain)
            or stated(_THREAT_OTHER, plain)
            or stated(_VIOLENCE_UR_OTHER, squeezed)
            or stated(_VIOLENCE_UR_PERSON, squeezed)
        ):
            return VIOLENCE
        # "them" or "usko" may be a process or a mosquito.
        someone_real = not _THINGS.search(plain) and not (excusable and _ASKS_ABOUT_WORK.search(plain))
        if someone_real and (stated(_THREAT_PRONOUN, plain) or stated(_VIOLENCE_UR_PRONOUN, squeezed)):
            return VIOLENCE
        return VIOLENCE if _names_a_person(text, plain, excusable) else None


# Checked in order; the first that flags decides.
DETECTORS: list[Detector] = [RuleDetector()]


def check_harmful_content(prompt: str) -> HarmfulContentResult:
    """Never raises. Any failure is "unavailable", never "not_flagged"."""
    try:
        if not DETECTORS:
            raise RuntimeError("no detector is configured")
        text = decode_base64(prompt)
        for detector in DETECTORS:
            category = detector.detect(text)
            if category is not None:
                if category not in CATEGORIES:
                    raise ValueError("unknown harmful-content category")
                return HarmfulContentResult(FLAGGED, category, detector.name)
        category = harmful_model.detect(text)
        if category is not None:
            return HarmfulContentResult(FLAGGED, category, harmful_model.NAME)
        return HarmfulContentResult(NOT_FLAGGED)
    except Exception as exc:  # noqa: BLE001 -- must not break the injection result
        # The type only: a message could quote the prompt.
        logger.error("Harmful-content check failed: %s", type(exc).__name__)
        return HarmfulContentResult(UNAVAILABLE)
