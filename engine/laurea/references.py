"""Checking a document's reference list against Crossref, OpenAlex and arXiv, on this Mac, before a run."""
import subprocess
from .core import BUNDLED, ENV, PYTHON, append_progress, status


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
