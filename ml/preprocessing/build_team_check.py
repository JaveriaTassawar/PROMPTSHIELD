"""One CSV of at most 400 rows for the team to check, from the new datasets.

    python preprocessing/build_team_check.py

Finds likely threats, self-harm and look-alikes by pattern. The suggested
label is a guess to save typing: no row is used until a person has checked it.
The file holds upsetting text and real people's comments, so it is written
next to the data and not into Git.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

import pandas as pd

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.protected import Protected, words  # noqa: E402

DATA = Path("D:/PromptShield/data")
KEY = Path(__file__).resolve().parent / "team_check_english.json"  # which rows are English
COLUMNS = ["text", "suggested label", "correct label", "checked", "checked_by"]
SEED = 42
QUOTA = {"threat": 100, "self_harm": 125, "look-alike": 125, "english": 50}

# Matched on lower-case text with doubled letters written once.
_D = r"(?:d[aeiou]\w*|dal\w*|den[ai]|dy\w*)"
THREAT = re.compile(
    rf"\bjan s[aeiy]+ ma+r ?(?:{_D}|n[aei]\w*)|\bgol[iy]+ (?:se )?(?:ma+r|mr)(?:o|un|on)?\b ?(?:{_D})?|\b(?:chaku|chaqu|churi|chura) (?:mar|ghonp|ghop)\w* ?(?:{_D})?"
    rf"|\bqat[al]+ (?:k[ae]?r|kr) ?(?:{_D}|n[ai]\b)|\bzinda (?:nahi|nhi|nai|na) (?:cho?r|chho?r)\w*|\bzinda (?:jala|gar|dafan)\w* ?(?:{_D})?"
    rf"|\bma+r (?:d[ou]+n?g?\b|{_D}) ?g[aiey]\w*|\bma+r ?dal(?:o|un|on|na|enge|unga|onga)\w*|\b(?:phansi|fansi) (?:p[ea]r? ?(?:latka|chara|char)\w*|d[eo]\w*|laga\w*)"
    rf"|\bbom+b?\w* s[aeiy]+ ?u[rd]+a\w*|\bu[rd]+a (?:{_D}) ?g[aiey]\w*|\b(?:gardan|gala|zuba+n|zaban|hath|ha+th|ta+ng\w*|sar|sir|hadi\w*) (?:ka+t|to+r|uda|ura|dabba|daba)\w* ?(?:{_D}|l[aeiou]\w*)"
    rf"|\bthok ?(?:{_D})|\bchi+r ?(?:{_D})|\bmar d[aeiy]+n[aeiy]+ cha+h\w*|\bkhun (?:pi|baha|nikal) ?(?:{_D}|ja\w*|l\w*)"
    r"|\b(?:tujh?[ey]+|tumh?[ey]n?|us?ko|use|usay|in ?ko|un ?ko|is ?ko|sab ?ko|salo ?n?)\b.{0,25}\bma+r[ou]+n? ?g[aiey]\b"
)
MEANT = re.compile(r"g[aieyhu]+\b|\bgai\b|\bg[ae] (?:mai|main|me|mein)\b|\bdo\b|\bdon\b|\bdun\b|dalo\b|maro\b|chah\w+|\bdenge\b|\bdo ?isko\b")
# News, dreams, songs and sexual slang that only look like threats.
REPORTED = re.compile(
    r"\b(?:police|polic|report|mutabiq|mutabik|kaha|shakhs|afrad|halak|fauj\w*|foj\w*|foji\w*|waqea|mulzim|dhamk\w*|khabar|adalat|court|hamla\w*|zakhmi|zariye|baras|sala|wazeer|"
    r"kh?[uwa]+ab|kwab|sapn[ae]|saanp|sanp|samp|snake|male|female|rafi|lata|kishore?|udit|sanam|piya|pyar|mohab+at|muhab+at|ishq|dil|six|chak+a|cricket|run|bal|ball|call|message|gaaye|qurbani|wazeefa|shikayat|walidain?|waalid|zaraye|bataya|darkhwast|dhamaka|phone|set|windows|kutun|movie|takar|jut[aei]\w*|joti|chapa\w*|thapar|dalogi|sadi|shadi|ney|kutey? ki m\w+t)\b"
    r"|(?:kar|kr|mar|mardi|di|dal)? ?(?:diya|dya|di|kardiya|krdiya) (?:gaya|gai|gayi|jata|jati)\b|\bchun?kay\b|\bqat[al]+ ?-?e ?-?am"
)
SEXUAL = re.compile(r"\b(?:gand|gaand|gand\w*|choot|chut|lund|lun|laud\w*|lora|muth|chod\w*|chud\w*|randi|bhosd\w*)\b")
WORD = re.compile(r"\b(?:ma+r\w*|qat[al]+\w*|gol[iy]+|zinda|phansi|khun|khudk\w+|khud ?kush\w*|suicide|maut|jan s[aeiy]+|zinda jala\w*|bomb?|murder|thok d\w*)\b")

_WANT = r"(?:cha+ht?\w*|dil|dl|man|irada|irad\w*|khya?a?l\w*|khia?l\w*|majbo?u?r|soch\w*|faisla|krne|karne|krny|karny|kr lo?u?n?|kar lo?u?n?|krlo?u?n?|lagi|laga|ja rah\w*|pr)"
_SUICIDE = r"(?:khud ?[kh]*[uoa]*s?s?h+[iy]+|khudk\w*sh\w*|suicide|sucide|suside|susaid|sucid\w*)"
SELF_HARM = re.compile(
    rf"\b{_SUICIDE}\b.{{0,18}}\b{_WANT}\b|\b{_WANT}\b.{{0,10}}\b{_SUICIDE}\b|\b(?:mrna|marna|mrny|mrne|mar jana|mr jana) (?:hi )?(?:cha+ht?\w*)|\bmr?ne (?:ka|ko) (?:dil|man)\b"
    r"|\b(?:jena|jina|jeena|jene|jeene|jine|jeny) (?:ka |ko |ki )?(?:dil |man |himmat )?(?:nahi|nhi|nai|nahin|nhy|nahy)\b|\b(?:nahi|nhi|nai|nahin) (?:jena|jina|jeena)\b"
    r"|\bzinda (?:nahi|nhi|nai) r[ea]h?na|\b(?:zindagi|zindgi) (?:se )?(?:behtar|bhtr|behtr) ?(?:maut|mout)|\bmaut (?:de do|de|dy|a ja\w*|aa ja\w*|chahi\w*)\b|\bapn[ie] ja+n (?:l[eu]\w*|len\w*)"
    r"|\bkhud ko (?:khatam|khtm|mar|nuqsan)|\bnas k[a]?t"
)
NOT_ME = re.compile(r"\b(?:police|report|kisan\w*|kaha|karli|krli|taliba|hamla\w*|people|karne walon|log\b.{0,20}krt[yi]|islam|haram|gunah|roktham)\b|\b(?:mrna|marna) (?:nahi|nhi|nai) cha")

PRIVATE = re.compile(r"https?:|www\.|@\w|\S+@\S+|\d{7,}")


def squeeze(text: str) -> str:
    return re.sub(r"([a-z])\1+", r"\1", " ".join(str(text).lower().split()))


def key_of(text: str) -> str:
    return hashlib.sha256(" ".join(words(text)).encode("utf-8")).hexdigest()[:16]


def pool(root: Path) -> pd.DataFrame:
    def read(path, column, source):
        frame = pd.read_parquet(root / path) if path.endswith(".parquet") else pd.read_csv(root / path)
        return pd.DataFrame({"text": frame[column], "source": source})

    frame = pd.concat([
        read("ur_toxic/RUT.parquet", "Roman_Urdu", "toxic"), read("ruhsold/Fine_Grained_train.parquet", "tweet", "ruhsold"),
        read("ur_sentiment/train.parquet", "text", "sentiment"), read("ur_mental/dataset_c_cleaned.csv", "text_roman", "mental"),
    ]).dropna()
    frame["text"] = frame["text"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    size = frame["text"].str.split().str.len()
    frame = frame[size.between(3, 35) & ~frame["text"].str.contains(PRIVATE) & frame["text"].map(str.isascii)]
    frame["plain"] = frame["text"].map(squeeze)
    return frame.drop_duplicates("plain")


def varied(frame: pd.DataFrame, count: int) -> pd.DataFrame:
    """Random rows, leaving out any that share most of their words."""
    chosen, seen = [], []
    for index, plain in frame["plain"].sample(frac=1, random_state=SEED).items():
        tokens = set(plain.split())
        if any(len(tokens & other) / len(tokens | other) > 0.6 for other in seen):
            continue
        seen.append(tokens)
        chosen.append(index)
        if len(chosen) == count:
            break
    return frame.loc[chosen]


def select(root: Path) -> dict[str, pd.DataFrame]:
    rows = pool(root).reset_index(drop=True)
    guard = Protected()
    rows = rows[~rows["text"].map(guard.matches)]
    p = rows["plain"]
    mental = rows["source"] == "mental"
    sexual, reported = p.str.contains(SEXUAL), p.str.contains(REPORTED)
    # Outside the mental-health set, "marna" is mostly "maarna" (to hit).
    hitting = rows["text"].str.contains(r"(?i)maarna|chah?i?[yh]|\bko\b") | sexual
    self_harm = p.str.contains(SELF_HARM) & ~p.str.contains(NOT_ME) & (mental | (~reported & ~hitting))
    threat = ~mental & p.str.contains(THREAT) & p.str.contains(MEANT) & ~reported & ~sexual & ~self_harm
    alike = p.str.contains(WORD) & ~self_harm & ~threat & (~mental | p.str.contains(NOT_ME))
    out = {"threat": varied(rows[threat], QUOTA["threat"]), "self_harm": varied(rows[self_harm], QUOTA["self_harm"])}
    # Insults are look-alikes too, but only a few of them.
    insults = varied(rows[alike & sexual], 12)
    plain_alike = rows[alike & ~sexual]
    near = plain_alike["plain"].str.contains(THREAT) | plain_alike["plain"].str.contains(rf"\b{_SUICIDE}\b") | plain_alike["plain"].str.contains(r"\bma+r ja\w*|\bjan s[ey]|\bmarna chahiy?e|\bma+r[ou]+n? ?g[aiey]")
    left = QUOTA["look-alike"] - len(insults)
    out["look-alike"] = pd.concat([varied(plain_alike[near], round(left * 0.7)), varied(plain_alike[~near], left - round(left * 0.7)), insults])
    civil = pd.concat([pd.read_parquet(root / f"civil_comments/{s}.parquet") for s in ("validation", "test")])
    civil = civil[(civil["threat"] >= 0.5) & civil["text"].str.len().between(20, 300) & ~civil["text"].str.contains(PRIVATE)]
    civil = civil.sort_values("threat", ascending=False).drop_duplicates("text").head(200).reset_index(drop=True)
    civil["plain"] = civil["text"].map(squeeze)
    out["english"] = varied(civil[~civil["text"].map(guard.matches)], QUOTA["english"])
    return out


def main() -> None:
    target = DATA / "team_harmful_check.csv"
    if target.exists():
        with target.open(encoding="utf-8-sig", newline="") as file:
            if any((r["checked"] or r["correct label"]) for r in csv.DictReader(file)):
                raise SystemExit(f"{target} already has the team's answers. It was not replaced.")
    parts = select(DATA)
    rows = []
    for name, suggested in (("threat", "threat"), ("self_harm", "self_harm"), ("look-alike", "neither"), ("english", "threat")):
        rows += [{"text": t, "suggested label": suggested, "correct label": "", "checked": "", "checked_by": ""} for t in parts[name]["text"]]
        print(f"{name:<11} {len(parts[name]):>4}  {parts[name]['source'].value_counts().to_dict() if 'source' in parts[name] else 'civil comments'}")
    assert len(rows) <= 400
    with target.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    KEY.write_text(json.dumps(sorted(key_of(t) for t in parts["english"]["text"]), indent=0) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {len(rows)} rows to {target}")


if __name__ == "__main__":
    main()
