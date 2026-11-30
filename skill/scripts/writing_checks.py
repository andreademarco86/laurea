"""Writing checks shared by the examiner's report and paper review checkers."""
import re

# Filler and AI-sounding phrasing (style warnings)
SLOP = [r"\bdelv\w*", r"\bshowcas\w*", r"\bleverag(e|es|ed|ing)\b", r"\bcomprehensive\b", r"\bholistic\b",
        r"\bmeticulous\w*", r"\bseamless\w*", r"\bpivotal\b", r"\bcrucial role\b", r"\ba testament to\b",
        r"\bin the realm of\b", r"\blandscape\b", r"\btapestry\b", r"\bunderscor\w*", r"\bit is worth noting\b",
        r"\bit is important to note\b", r"\boverall,? the (?:dissertation|paper)\b", r"\bnot only\b.{0,80}\bbut also\b",
        r"\bcutting[- ]edge\b", r"\bstate[- ]of[- ]the[- ]art\b(?![^.]*\b(table|fig|p\.))", r"^\s*[-*]?\s*(?:\d+\.\s+)?(Furthermore|Moreover|Additionally),",
        r"!(?!\[)", r"\bClaude\b", r"\bAnthropic\b", r"\b(?:AI|LLM)[- ]generated\b", r"\blanguage model\b", r"\bas an AI\b",
        r"\bnavigat\w* the\b", r"\bintricate\b", r"\bnuanced\b", r"\bmultifaceted\b"]

# Corrections and changes are for the reader: plain and direct
VAGUE = re.compile(r"\b(consider|may wish|might want|could benefit|would benefit|could perhaps|enhanc\w*|robustness|rigou?r)\b", re.I)


def filler(body):
    """{phrase: count} of filler phrasing in `body`."""
    hits = {}
    for pat in SLOP:
        for m in re.finditer(pat, body, re.I | re.M):
            key = m.group(0).strip()[:30].lower()
            hits[key] = hits.get(key, 0) + 1
    return hits


def long_sentences(body, limit=40):
    return [s for s in re.split(r"(?<=[.?])\s+", re.sub(r"\s+", " ", body)) if len(s.split()) > limit]


def process_mentions(body, words):
    """Mentions of a process behind the document, e.g. 'the panel' or 'the reviewers'."""
    pattern = r"\b(?:the|our|this|other) (?:" + "|".join(words) + r")\b"
    return sorted({m.group(0).lower() for m in re.finditer(pattern, body, re.I)})


# Abbreviations whose full stop does not end a sentence
_ABBREV = r"(?:\b(?:Fig|Figs|Eq|Eqs|Tab|Sec|Ref|Refs|No|vs|al|approx|cf|e\.g|i\.e|etc|Supp|p|pp|L)\.)"


def first_sentence(point):
    """The point's opening sentence, ignoring full stops in abbreviations and numbers."""
    text = re.sub(r"\s+", " ", point).strip()
    masked = re.sub(_ABBREV, lambda m: m.group(0).replace(".", "\0"), text)
    masked = re.sub(r"(?<=\d)\.(?=\d)", "\0", masked)
    m = re.search(r"[.?](?=\s|$)", masked)
    return (masked[:m.end()] if m else masked).replace("\0", ".")


def point_shape(point):
    """Problems with a strength or weakness against the shape in references/writing.md: a plain headline sentence
    (no numbers, symbols or references, about 6-15 words) and few numbers."""
    problems = []
    head = re.sub(r"\s*\([^)]*\)", "", first_sentence(point))  # a reference at the end of a one-sentence point is fine
    if len(head.split()) > 20:
        problems.append("its opening sentence is long; open with a plain headline of about 6-15 words that says the point")
    elif re.search(r"\d|[§×≈±=<>]|\(", head):
        problems.append("its opening sentence has numbers, symbols or references; open with a plain headline that says the point")
    body = re.sub(r"\([^)]*\)", " ", point)  # references and asides
    numbers = re.findall(r"(?<![\w.])\d+(?:[.,]\d+)?(?:%|×)?", body)
    if len(numbers) > 4:
        problems.append(f"it quotes {len(numbers)} numbers; keep the two or three that make the point")
    return problems


# Stiff phrasing that makes points hard to read (references/writing.md, "Tone"), with plain alternatives
STIFF = [(r"\b(?:leaves?|left|leaving) open\b", "leaves open → doesn't show / we don't yet know"),
         (r"\bremains? open\b", "remains open → we don't yet know"),
         (r"\bI would read\b", "I would read X as → X shows / to me this means"),
         (r"\b(?:cannot|can't|does not|doesn't|do not|to) establish\b|\bestablish(?:es|ed)?\b(?= (?:that|whether|the|a|an|equivalen|comparab))",
          "establish → show"),
         (r"\b(?:candidate )?burden\b", "burden → number (of false alarms, of candidates…)"),
         (r"\boperating points?\b", "operating point → the settings chosen"),
         (r"\battribut(?:e|es|ed|ing|ion)\b[^.]{0,40}\bto\b", "attribute X to Y → say X comes from Y"),
         (r"\binsufficient to (?:infer|establish|support)\b", "insufficient to infer → not enough to show"),
         (r"\bthe evidence permits\b|\bpermits?\b(?= (?:the|a|an|this) (?:claim|conclusion|inference))", "permits → supports"),
         (r"\bread(?:s)? more broadly than\b", "reads more broadly than → claims more than")]


def stiff(body):
    """{plain alternative: count} of stiff phrasing in `body`."""
    hits = {}
    for pat, advice in STIFF:
        n = len(re.findall(pat, body, re.I))
        if n:
            hits[advice] = hits.get(advice, 0) + n
    return hits
