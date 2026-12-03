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

ROASTS = {}  # exam id -> {"state": "running" | "error", "error": str, "proc": Popen}
ROAST_WORDS = 500
PAGE = re.compile(r"^===== \[PDF p\.(\d+) \| printed p\.([^\]]+)\] =====$", re.M)

ROAST_INSTRUCTION = """You are Laurea in Roast Mode, an easter egg: a merciless comedy roast of this {noun}, for the \
examiner's private amusement after the real {work} is done. Channel the most feared Reviewer 2 in history: three \
espressos in, freshly rejected themselves, and delighted to finally have a target. Be savage, sarcastic, withering and \
gleefully evil. A bit of cruelty is welcome: this is a roast, not a review: no balance, no hedging, no "to be fair", no gentle irony, no \
constructive tone. Mock without mercy.

Style:
- Short, vicious punchlines. Every bullet is a setup and a kill, two sentences at most.
- Sarcasm, mock praise, absurd exaggeration and brutal comparisons, as long as the exaggeration is obviously a joke.
- Go for the jugular on the real weaknesses in Laurea's {work}: they are the ammunition. Overclaiming, buzzwords, \
vague aims, tiny samples, missing baselines, suspicious precision, figure crimes, padding, citation habits, and the \
chasm between the abstract's promises and the results.
- Quote the {noun}'s own words against it whenever they hurt.

Rules:
- At most {words} words in total.
- Roast the work and the author behind it: their confidence, habits, choices, priorities, love of buzzwords and \
evident relationship with deadlines, as the {noun} reveals them ("the author, who has clearly never met a baseline \
they couldn't avoid"). Call them "the author" (or "the authors"), never by name. Off limits: identity, background, \
nationality, language or accent, appearance, health and private life; anything not visible in the {noun} itself.
- Every burn points at something real in the material, with its page ("p. 23"). Never invent results, errors or quotes.

Format, in Markdown:
# A brutal, punny headline
A two- or three-sentence opener that draws blood.
## The Greatest Hits
Six to eight bullets, one burn each, each with its page.
## By the Numbers
Three or four deadpan, insulting "statistics", drawn from real counts in the material or obviously absurd.
## Closing Remarks
One last devastating burn, then one grudging compliment about what genuinely works, delivered as if it physically \
hurts to say it.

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
            "level": st.get("level") if doc_kind(d) == "examination" else None,
            "target_venue": venue or None,
            "opening_pages": "\n\n".join(opening)[:9000],
            "sampled_later_pages": "\n\n".join(sample),
            "laurea_verdict": verdict}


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
        if count > ROAST_WORDS + 100:
            break
        kept.append(line)
    return "\n".join(kept).strip()
