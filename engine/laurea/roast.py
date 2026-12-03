"""Roast mode, an easter egg: a short, savage comedy roast of a dissertation or paper, for the examiner's amusement.

One light call to the chosen engine, with the document's opening pages, a sample of the rest and Laurea's own report
or review as ammunition. The latest roast is kept as roast.md in the item's folder; nothing is exported.
"""
import re
import subprocess
import tempfile
import threading
from pathlib import Path
from .core import LOCK, doc_kind, now, read_json, report_path, status, work_dir
from .assistants import adaptive_pass, chosen_model
from .references import document_title
from .reports import parse_report

ROASTS = {}  # exam id -> {"state": "running" | "error", "error": str, "proc": Popen}
ROAST_WORDS = 1000
ROAST_SLACK = 300  # a set that runs a little long is kept whole
PAGE = re.compile(r"^===== \[PDF p\.(\d+) \| printed p\.([^\]]+)\] =====$", re.M)

ROAST_INSTRUCTION = """You are Laurea in Roast Mode, an easter egg: a stand-up comedy roast of this {noun} and its \
author, performed for the examiner's private amusement after the real {work} is done. You are a savage roast comic \
headlining a roast night, and the {noun} is the guest of honour. Be vicious, sarcastic, cruel and gleefully evil. The \
examiner has asked for maximum savagery, and nobody else will read this.

Your instinct will be to be clever, wry and polite: override it. Wry observations and gentle irony are failures here. \
If the author could hear a line and chuckle along, it is too soft: rewrite it until it would make them wince. No \
balance, no hedging, no "to be fair", no constructive tone, no admiration hidden inside the jokes. This is comedy, not \
a review: no page numbers, no citations, no evidence, no bullet-point critique.

How to perform it:
- A stand-up set: short bits of one to four sentences, each with a setup and a kill, flowing from one target to the \
next with callbacks to earlier jokes. Stage directions in italics are welcome (*waits for the groans*).
- Talk about the author to the audience, never to them: no "you". Use their first name now and then when you know it \
(author_first_name in the material, or the title page), otherwise "the author".
- Sarcasm, mock praise, brutal comparisons and wild exaggeration. The odd mild swear word is fine.
- Mock the work and the author as a researcher and writer: their ego, their competence on this showing, their \
judgement, their buzzword addiction, their allergy to baselines, their faith in a single run, the padding, the \
figures, the citation habits, the obvious deadline panic, and the abyss between the abstract's promises and the results.
- Joke about what is really in the {noun} (Laurea's {work} lists its genuine weaknesses: your best material), but \
exaggerate it as wildly as you like.

The intensity to aim for (examples of tone only; never reuse them):
- "This isn't a {noun}, it's a 90-page cry for help with a bibliography."
- "The author treats statistical significance the way a toddler treats bedtime: as a suggestion."
- "The figures aren't figures, they're crime scenes, and the author is standing over the body holding the colour map."
- "The literature review cites everything except the paper that already did this. That's not an oversight, that's \
witness protection."
- "The author's confidence is the only thing in here that was ever scaled up."

Rules:
- About {words} words: use the room, and finish the set properly.
- Names: the author's first name at most, never a surname, and nobody else's. Off limits: identity, background, \
nationality, language or accent, appearance, health and private life; anything not visible in the {noun} itself.

Format, in Markdown:
# A brutal, punny title for the set
The set itself, in short paragraphs (a blank line between bits).
## The Verdict
A closing burn, then a one-line mock decision in bold (for example **Reject, and confiscate the LaTeX**), then one \
grudging compliment about what genuinely works, delivered as if it physically hurts to say it.

Reply with the roast only."""


def roast_material(d):
    """What the roast is built from: the opening pages, a spread of later pages, and Laurea's own verdict."""
    work = work_dir(d)
    try:
        text = (work / "pages.txt").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    marks = list(PAGE.finditer(text))
    pages = [(m.group(2).strip(), text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip())
             for i, m in enumerate(marks)]
    if not pages:
        return None
    opening, chars = [], 0
    while len(opening) < len(pages) and chars < 7000:
        label, body = pages[len(opening)]
        opening.append(f"[p. {label}]\n{body}")
        chars += len(body)
    rest = pages[len(opening):]
    step = max(1, len(rest) // 10)
    sample = [f"[p. {label}]\n{body[:900]}" for label, body in rest[::step][:10] if body]
    rp = report_path(d)
    verdict = rp.read_text(encoding="utf-8", errors="replace")[:7000] if rp.exists() else ""
    st = status(d)
    venue = read_json(d / "venue.json", {}).get("full_name") or ""
    return {"title": document_title(work) or st.get("original_name") or st.get("pdf", ""),
            "author_first_name": first_name(d) or None,
            "level": st.get("level") if doc_kind(d) == "examination" else None,
            "target_venue": venue or None,
            "opening_pages": "\n\n".join(opening)[:9000],
            "sampled_later_pages": "\n\n".join(sample),
            "laurea_verdict": verdict}


def first_name(d):
    """The student's first name from a dissertation report's header, without a title such as Mr or Dr."""
    if doc_kind(d) != "examination" or not report_path(d).exists():
        return ""
    try:
        student = parse_report(report_path(d).read_text(encoding="utf-8"))["header"].get("student") or ""
    except (OSError, KeyError, ValueError):
        return ""
    words = [w for w in re.findall(r"[^\W\d_][\w'-]*", student) if w.lower().rstrip(".") not in
             ("mr", "mrs", "ms", "miss", "mx", "dr", "prof", "sir", "student", "name")]
    return words[0] if words else ""


def roast_info(eid, d):
    with LOCK:
        run = dict(ROASTS.get(eid) or {})
    saved = d / "roast.md"
    if run.get("state") == "running":
        return {"state": "running"}
    if run.get("state") == "error":
        return {"state": "error", "error": run.get("error") or "The roast fell flat. Try again."}
    if saved.is_file():
        return {"state": "done", "text": saved.read_text(encoding="utf-8"), "at": read_json(d / "roast.json", {}).get("at")}
    return {"state": "idle"}


def roast_ready(d):
    """None if this item can be roasted, else why not."""
    if doc_kind(d) not in ("examination", "review"):
        return "Only dissertations and papers can be roasted."
    if not (work_dir(d) / "pages.txt").is_file():
        return "Laurea has to read it first: examine or review it, then try again."
    return None


def start_roast(eid, d, provider, path):
    material = roast_material(d)
    if material is None:
        raise ValueError("Laurea has to read it first: examine or review it, then try again.")
    with LOCK:
        if (ROASTS.get(eid) or {}).get("state") == "running":
            return
        ROASTS[eid] = {"state": "running"}
    threading.Thread(target=run_roast, args=(eid, d, material, provider, path), daemon=True).start()


def run_roast(eid, d, material, provider, path):
    noun = "paper" if doc_kind(d) == "review" else "dissertation"
    work = "review" if noun == "paper" else "examiner's report"
    model, _ = chosen_model(provider)

    def register(proc):
        with LOCK:
            ROASTS.setdefault(eid, {})["proc"] = proc

    text = ""
    try:
        with tempfile.TemporaryDirectory(prefix="laurea-roast-") as scratch:
            text = adaptive_pass(provider, path, Path(scratch) / "roast", (model, "medium"),
                                 ROAST_INSTRUCTION.format(noun=noun, work=work, words=ROAST_WORDS), material, register)
    except (OSError, subprocess.SubprocessError):
        text = ""
    text = clean_roast(text)
    with LOCK:
        if text:
            (d / "roast.md").write_text(text + "\n", encoding="utf-8")
            (d / "roast.json").write_text('{"at": "%s"}\n' % now(), encoding="utf-8")
            ROASTS.pop(eid, None)
        else:
            ROASTS[eid] = {"state": "error", "error": "The roast fell flat (the engine gave no answer). Try again."}


def clean_roast(text):
    """The roast from its first heading, without any preamble, trimmed to the word limit with some room to spare."""
    text = (text or "").strip()
    start = text.find("#")
    if start > 0:
        text = text[start:]
    kept, count = [], 0
    for line in text.splitlines():
        count += len(line.split())
        if count > ROAST_WORDS + ROAST_SLACK:
            break
        kept.append(line)
    return "\n".join(kept).strip()
