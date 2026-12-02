"""Before a run, on this Mac: checking a document's reference list against Crossref, OpenAlex and arXiv, and searching
the published literature for related work it may not cite, for judging how new it is."""
import json
import re
import subprocess
import tempfile
from pathlib import Path
from .core import BUNDLED, ENV, PYTHON, append_progress, status
from .assistants import adaptive_pass


REFERENCE_BUDGET = 300  # seconds: a run is never held up for long by the reference check


def check_references(d, work, register):
    """Before the panel starts, Laurea checks the cited works on this Mac: the bibliography is read locally, and only
    the cited works' bibliographic details (titles, authors, years, venues, DOIs and arXiv ids) are sent to Crossref,
    OpenAlex and arXiv. Nothing else from the document leaves the Mac. Writes refcheck.md into the work folder."""
    scripts = BUNDLED / "scripts"
    try:
        found = subprocess.run([PYTHON, str(scripts / "extract_refs.py"), str(work)], capture_output=True, text=True,
                               env=ENV, timeout=120)
        count = int((found.stdout.strip().splitlines() or ["0"])[-1])
    except (subprocess.SubprocessError, ValueError, OSError):
        count = 0
    if count == 0:
        (work / "refcheck.md").write_text(
            "# Reference check\n\nNo reference list was found in the extracted text, so nothing was checked against "
            "the databases. Judge the references from the document itself.\n", encoding="utf-8")
        append_progress(d, {"kind": "info", "text": "No reference list found to check"})
        return
    append_progress(d, {"kind": "info", "text": f"Checking {count} references against Crossref, OpenAlex and arXiv"})
    try:
        with subprocess.Popen([PYTHON, str(scripts / "verify_refs.py"), str(work), "--budget", str(REFERENCE_BUDGET)],
                              env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              text=True) as proc:
            register(proc)
            out, _ = proc.communicate(timeout=REFERENCE_BUDGET + 120)
    except (subprocess.SubprocessError, OSError):
        out = ""
    if status(d).get("state") == "cancelled":
        return
    line = (out or "").strip().splitlines()[-1:] or [""]
    append_progress(d, {"kind": "info", "text": line[0].replace(" - see refcheck.md", "").capitalize()
                        or "The reference check did not finish; the references are judged from the document"})
    if (work / "refcheck.json").is_file() and status(d).get("state") != "cancelled":
        cited_abstracts(d, work, register)


ABSTRACT_BUDGET = 120  # seconds


def cited_abstracts(d, work, register):
    """The abstracts of the verified cited works, from OpenAlex, so readers can check that each key citation supports
    what the document cites it for. Writes cited-abstracts.md. Only the cited works' identifiers and titles are sent."""
    append_progress(d, {"kind": "info", "text": "Reading the abstracts of the cited works"})
    try:
        with subprocess.Popen([PYTHON, str(BUNDLED / "scripts" / "cited_abstracts.py"), str(work),
                               "--budget", str(ABSTRACT_BUDGET)], env=ENV, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as proc:
            register(proc)
            out, _ = proc.communicate(timeout=ABSTRACT_BUDGET + 60)
    except (subprocess.SubprocessError, OSError):
        return
    line = ((out or "").strip().splitlines() or [""])[-1]
    if line:
        append_progress(d, {"kind": "info", "text": line.replace(" - see cited-abstracts.md", "")})


# ---------------------------------------------------------------- linked code and data
REPO_LINK = re.compile(r"https?://(?:www\.)?(?:github\.com|gitlab\.com|bitbucket\.org|huggingface\.co|zenodo\.org|osf\.io)/", re.I)


def check_repositories(d, work, register):
    """If the document links its code or data, look at them on this Mac before the panel starts: each git repository
    is cloned shallowly (one commit, no file over 2 MB) into the work folder and described in repo.md (README, how to
    reproduce, licence, dependencies, tests, seeds, data, size and last commit). Nothing is ever run. Only the public
    links printed in the document are used."""
    work = Path(work)
    try:
        text = (work / "pages.txt").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    if not REPO_LINK.search(re.sub(r"-\n", "", text)):
        return
    append_progress(d, {"kind": "info", "text": "Looking at the code and data the document links to"})
    try:
        with subprocess.Popen([PYTHON, str(BUNDLED / "scripts" / "repo_probe.py"), str(work), "--max", "3"], env=ENV,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
            register(proc)
            proc.wait(timeout=600)
    except (subprocess.SubprocessError, OSError):
        return
    if not (work / "repo.md").is_file():
        append_progress(d, {"kind": "info", "text": "The linked repositories could not be read"})


# ---------------------------------------------------------------- related work, for judging novelty
LITERATURE_BUDGET = 90  # seconds of searching per round
MAX_QUERIES, MAX_FOLLOW_UPS = 8, 4


def opening_text(work, limit=9000):
    """The document's first pages as text (title, abstract, introduction), without the page markers."""
    try:
        text = (work / "pages.txt").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return re.sub(r"^===== \[PDF p\.\d+ \| printed p\.[^\]]+\] =====$", "", text, flags=re.M)[:limit]


def document_title(work):
    """The PDF's own title, to leave the document itself (as a preprint) out of the results."""
    try:
        meta = json.loads((work / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    title = meta.get("title") if isinstance(meta, dict) else ""
    return title.strip() if isinstance(title, str) else ""


def clean_queries(raw, document, title, limit):
    """Short topic searches only: 2-8 words, no quotes, no long numbers, nothing that repeats the title or copies a
    stretch of the document. Anything else is dropped before a search leaves the Mac."""
    out, seen = [], set()
    doc = " ".join(re.findall(r"[a-z0-9]+", (document or "").lower()))
    title_words = set(re.findall(r"[a-z0-9]+", (title or "").lower()))
    for q in raw if isinstance(raw, list) else []:
        if not isinstance(q, str):
            continue
        q = re.sub(r"[\"“”'‘’`]", "", q).strip()
        words = re.findall(r"[A-Za-z0-9][\w\-]*", q)
        if not 2 <= len(words) <= 8 or len(q) > 80 or re.search(r"\d{4,}", q):
            continue
        low = [w.lower() for w in words]
        if len(low) >= 4 and title_words and set(low) <= title_words:
            continue  # the title, or most of it
        if len(low) >= 7 and " ".join(low) in doc:
            continue  # a stretch of the document's own wording
        key = " ".join(low)
        if key in seen:
            continue
        seen.add(key)
        out.append(" ".join(words))
    return out[:limit]


def json_reply(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except ValueError:
        return {}


SEARCH_RULES = ("Each search is 2 to 6 general technical terms, as you would type into a scholarly database: the problem, "
                "the method or method family, the field or application, the instrument, platform or data. Never use the "
                "document's title, its authors' or institutions' names, phrases copied from it, or names and numbers "
                "that belong only to this unpublished work. Reply with JSON only: {\"queries\": [\"...\", ...]}")


def search_related(d, work, provider, path, model, register, noun):
    """Search the published literature for the work closest to this document, as a reviewer would before judging how
    new it is. A light pass chooses topic searches from the opening pages; Laurea checks each one and sends only those
    terms to OpenAlex and arXiv; a second light pass looks at what came back and adds follow-up searches. Writes
    related.md into the work folder. Nothing from the document itself leaves the Mac."""
    work = Path(work)
    opening = opening_text(work)
    title = document_title(work)
    if not opening.strip():
        return
    for old in ("related.json", "related.md"):  # a new run searches afresh
        (work / old).unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="laurea-related-") as scratch:
        plan_with(d, work, Path(scratch), opening, title, provider, path, model, register, noun)


def plan_with(d, work, scratch, opening, title, provider, path, model, register, noun):
    append_progress(d, {"kind": "info", "text": "Choosing literature searches for related work"})
    first = json_reply(adaptive_pass(
        provider, path, scratch / "first", (model, "low"),
        f"You are about to judge how new this {noun} is, as a careful reviewer would, by searching the published "
        "literature (OpenAlex and arXiv) for the closest prior and recent work. Choose 4 to 8 searches that cover its "
        "main contributions, the established ways of solving the same problem, and the same kind of method in nearby "
        "fields. " + SEARCH_RULES,
        {"opening_pages": opening}, register))
    queries = clean_queries(first.get("queries"), opening, title, MAX_QUERIES)
    if not queries or status(d).get("state") == "cancelled":
        append_progress(d, {"kind": "info", "text": "No literature searches were chosen; related work is judged from knowledge"})
        return
    found = run_search(d, work, queries, title, register)
    if found is None or status(d).get("state") == "cancelled":
        return
    try:
        listing = json.loads((work / "related.json").read_text(encoding="utf-8"))["works"]
    except (OSError, ValueError, KeyError):
        listing = []
    shown = [{"title": w.get("title"), "year": w.get("year"), "cited by the document": bool(w.get("cited"))}
             for w in listing[:40]]
    second = json_reply(adaptive_pass(
        provider, path, scratch / "second", (model, "low"),
        "These are the first literature searches for the document, and what they found. Choose up to 4 follow-up "
        "searches that would find the closest prior work still missing: for example a named method or technique that "
        "the results show is close, an established alternative for the same problem, or a part of the contribution "
        "the first searches did not cover. Reply with an empty list if the results already cover it. " + SEARCH_RULES,
        {"opening_pages": opening[:4000], "searches": queries, "found": shown}, register))
    follow = [q for q in clean_queries(second.get("queries"), opening, title, MAX_FOLLOW_UPS)
              if q.lower() not in {x.lower() for x in queries}]
    if follow and status(d).get("state") != "cancelled":
        run_search(d, work, follow, title, register)


def run_search(d, work, queries, title, register):
    """Run search_literature.py for these searches; returns its summary line, or None if it could not run."""
    append_progress(d, {"kind": "info", "text": "Searching OpenAlex and arXiv: " + "; ".join(queries)})
    plan = work / "related-queries.json"
    plan.write_text(json.dumps(queries), encoding="utf-8")
    cmd = [PYTHON, str(BUNDLED / "scripts" / "search_literature.py"), str(work), str(plan),
           "--budget", str(LITERATURE_BUDGET)] + (["--title", title] if title else [])
    try:
        with subprocess.Popen(cmd, env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True) as proc:
            register(proc)
            out, _ = proc.communicate(timeout=LITERATURE_BUDGET + 60)
    except (subprocess.SubprocessError, OSError):
        return None
    line = ((out or "").strip().splitlines() or [""])[-1]
    if line:
        append_progress(d, {"kind": "info", "text": line.replace(" - see related.md", "")})
    return line
