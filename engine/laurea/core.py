"""Shared foundations: paths and settings, the marking scheme and grading scales, the AI providers (finding,
installing and signing in), running an assistant and reading its stream, and small file helpers."""
import datetime as dt
import glob
import json
import os
import re
import sys
import tempfile
import threading
from pathlib import Path

HOST, PORT = "127.0.0.1", int(os.environ.get("DE_PORT", "8765"))
APP_DIR = Path(__file__).resolve().parent.parent  # engine/ (in the app: Resources/)
APP_TOKEN = os.environ.get("DE_APP_TOKEN", "1")
ROOT = Path(os.environ.get("DE_DATA") or Path.home() / "Library" / "Application Support" / "Laurea").expanduser()
EXAMS = ROOT / "examinations"
SETTINGS_FILE = ROOT / "settings.json"
SKILL = ROOT / "examiner"
STANDARDS = SKILL / "standards"
CURRENT_STANDARDS = STANDARDS / "current"
BUNDLED = (Path(os.environ["DE_RESOURCES"]) if os.environ.get("DE_RESOURCES") else APP_DIR.parent) / "skill"
sys.path.insert(0, str(BUNDLED / "scripts"))
from page_labels import repair_labels  # noqa: E402  (shared with the report checker)
LEGACY_SKILL = Path.home() / ".claude" / "skills" / "dissertation-examiner"
SKILL_CONFIG = SKILL / "config.json"
CALIBRATION = SKILL / "references" / "calibration-notes.md"
PYTHON = sys.executable

EXTRA_PATH = [
    str(Path.home() / "Library" / "Application Support" / "Laurea" / "bin"),
    str(Path.home() / ".local" / "bin"), str(Path.home() / ".npm-global" / "bin"),
    "/opt/homebrew/bin", "/usr/local/bin", "/Library/TeX/texbin", str(Path(PYTHON).parent),
]
ENV = dict(os.environ)
ENV["PATH"] = os.pathsep.join(EXTRA_PATH + [ENV.get("PATH", "/usr/bin:/bin:/usr/sbin:/sbin")])
for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"):
    ENV.pop(k, None)

# Provider clients use their own sign-in. Ignore inherited credential and endpoint overrides.
ASSISTANT_ENV = {k: v for k, v in ENV.items() if k in ("HOME", "PATH", "TMPDIR", "USER", "LOGNAME", "LANG")
                 or k.startswith("LC_")}
ASSISTANT_ENV.update(CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
                     DISABLE_AUTOUPDATER="1", DISABLE_PROMPT_CACHING="1",
                     CLAUDE_CODE_SUBPROCESS_ENV_SCRUB="1", PYTHONDONTWRITEBYTECODE="1")

CRITERIA = [
    ("a", "Introduction and overall document", 10),
    ("b", "Literature Review", 20),
    ("c", "Method and Solution", 25),
    ("d", "Testing, Results, Analysis and Evaluation", 25),
    ("e", "Discussion, Conclusion and Future Work", 10),
]
DEFAULT_SCHEME = {"a": 10, "b": 20, "c": 25, "d": 25, "e": 10, "viva": 10}


def valid_scheme(s):
    try:
        if any(int(s[k]) < 1 for k, _, _ in CRITERIA) or int(s["viva"]) < 0:
            return False
        return sum(int(s[k]) for k, _, _ in CRITERIA) + int(s["viva"]) == 100
    except (KeyError, TypeError, ValueError):
        return False


def _norm_scheme(s):
    return {k: int(s[k]) for k in [c[0] for c in CRITERIA] + ["viva"]}


def current_scheme():
    """The examiner's marking scheme (criterion weights = maximum marks; criteria + viva = 100)."""
    s = (read_json(SKILL_CONFIG, {}) or {}).get("marking_scheme")
    return _norm_scheme(s) if isinstance(s, dict) and valid_scheme(s) else dict(DEFAULT_SCHEME)


def exam_scheme(d):
    """The scheme snapshotted when this examination started (older examinations used the defaults)."""
    s = read_json(d / "scheme.json", None)
    return _norm_scheme(s) if isinstance(s, dict) and valid_scheme(s) else dict(DEFAULT_SCHEME)


DEFAULT_SUMMARY_WORDS = 350


def valid_summary_words(n):
    try:
        return 50 <= int(n) <= 2000
    except (TypeError, ValueError):
        return False


def current_summary_words():
    n = (read_json(SKILL_CONFIG, {}) or {}).get("summary_words")
    return int(n) if valid_summary_words(n) else DEFAULT_SUMMARY_WORDS


def exam_summary_words(d):
    n = (read_json(d / "scheme.json", {}) or {}).get("summary_words")
    return int(n) if valid_summary_words(n) else DEFAULT_SUMMARY_WORDS


def crit(s):
    return [(k, name, s[k]) for k, name, _ in CRITERIA]


def diss_max(s):
    return 100 - s["viva"]


# Institution grading scales. Bands are percentages of each criterion's maximum (and of the total), highest first.
GRADING_PRESETS = [
    {"name": "University of Malta", "bands": [
        {"grade": "A", "min": 80, "meaning": "Excellent: rigorous, insightful work with very little to fault."},
        {"grade": "B", "min": 70, "meaning": "Very good: solid, competent work with some moderate weaknesses. The usual starting point."},
        {"grade": "C", "min": 55, "meaning": "Good: core requirements met, with clear weaknesses."},
        {"grade": "D", "min": 50, "meaning": "Satisfactory: only just meets the requirements; significant weaknesses."},
        {"grade": "E", "min": 45, "meaning": "Weak: below the dissertation pass mark; significant gaps."},
        {"grade": "F", "min": 0, "meaning": "Fail: falls well short of what is expected at this level."}]},
    {"name": "International", "bands": [
        {"grade": "Outstanding", "min": 85, "meaning": "Publishable-quality work in this aspect; very little to fault. Rare."},
        {"grade": "Excellent", "min": 70, "meaning": "Strong, rigorous and critical; minor gaps only."},
        {"grade": "Very good", "min": 60, "meaning": "Solid and competent, with some moderate weaknesses. The usual starting point."},
        {"grade": "Good", "min": 50, "meaning": "Adequate: core requirements met, with clear weaknesses."},
        {"grade": "Weak", "min": 40, "meaning": "Partly meets requirements; significant gaps."},
        {"grade": "Inadequate", "min": 0, "meaning": "Falls well short of what is expected at this level."}]}
]


def valid_grading_scale(g):
    try:
        bands = g["bands"]
        if not 2 <= len(bands) <= 10 or not isinstance(g.get("name", ""), str) or len(g.get("name", "")) > 60:
            return False
        mins = [int(b["min"]) for b in bands]
        grades = [str(b["grade"]).strip() for b in bands]
        return (mins[0] <= 100 and mins[-1] == 0 and all(a > b for a, b in zip(mins, mins[1:]))
                and all(0 < len(x) <= 24 for x in grades) and len(set(grades)) == len(grades)
                and all(len(str(b.get("meaning", ""))) <= 300 for b in bands))
    except (KeyError, TypeError, ValueError):
        return False


def _norm_grading_scale(g):
    return {"name": str(g.get("name") or "Custom").strip()[:60],
            "bands": [{"grade": str(b["grade"]).strip(), "min": int(b["min"]), "meaning": str(b.get("meaning", "")).strip()}
                      for b in g["bands"]]}


def current_grading_scale():
    g = (read_json(SKILL_CONFIG, {}) or {}).get("grading_scale")
    return _norm_grading_scale(g) if isinstance(g, dict) and valid_grading_scale(g) else GRADING_PRESETS[0]


def exam_grading_scale(d):
    """The scale snapshotted when this examination started (the default, University of Malta, when none was saved)."""
    g = (read_json(d / "scheme.json", {}) or {}).get("grading_scale")
    return _norm_grading_scale(g) if isinstance(g, dict) and valid_grading_scale(g) else GRADING_PRESETS[0]


def describe_grading_scale(g):
    """Marking instructions for a grading scale: grade first from the evidence, then the mark within its range."""
    rows, top = [], 100
    for b in g["bands"]:
        rows.append(f"{b['grade']} {b['min']}-{top}%" + (f": {b['meaning']}" if b["meaning"] else ""))
        top = b["min"] - 1
    return (f"Mark to the examiner's grading scale ({g['name']}). It replaces the generic bands, the starting band and the "
            "typical totals in marking-rubric.md. Bands, as a percentage of each criterion's maximum and of the total: "
            + "; ".join(rows) + ". For each criterion, every examiner and the chair first decide which grade the evidence "
            "supports, starting from the grade the scale describes as the usual starting point and moving only for "
            "evidence. Test the case for the grade above as seriously as the case for the grade below, and record both "
            "in evidence.md. Then give the whole mark within that grade's range that shows where the work sits in it. "
            "The report states marks only, never grades.")


def describe_scheme(s):
    return (", ".join(f"({k}) {name} /{mx}" for k, name, mx in crit(s))
            + f"; dissertation total /{diss_max(s)}; viva /{s['viva']}; final mark /100")


HEADER_FIELDS = [("student", "Student name"), ("title", "Dissertation title"), ("degree", "Degree"),
                 ("institution", "Institution"), ("examiner", "Examiner")]
APP_SUPPORT = Path.home() / "Library" / "Application Support" / "Laurea"
APP_BIN = APP_SUPPORT / "bin"
PROVIDERS = {"claude": "Claude", "openai": "ChatGPT", "gemini": "Gemini"}
CLAUDE_DEFAULT_MODEL = "opus"
DEFAULT_EFFORT = "medium"
ADAPTIVE_EFFORT = "adaptive"
DEFAULT_SETTINGS = {"provider": "claude", "model": "", "effort": ADAPTIVE_EFFORT, "second_opinion": True,
                    "claude_path": "", "codex_path": "",
                    "gemini_path": ""}
HISTORY = SKILL / "references" / "calibration-history.json"
LEVELS = [("bsc", "BSc"), ("msc", "MSc"), ("phd", "PhD")]
LEVEL_WHAT = {"bsc": "BSc dissertation", "msc": "MSc dissertation", "phd": "PhD thesis"}
SHRINK_K = 2  # learned offset = mean delta * n/(n+K): cautious with few examinations
CALIBRATION_HALF_LIFE = 180  # days
RUNNING = {}  # exam id -> Popen
LOCK = threading.Lock()


# ---------------------------------------------------------------- utilities
def read_json(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(p, data):
    p = Path(p)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=p.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.close()
            temp.replace(p)
        finally:
            temp.unlink(missing_ok=True)


def settings():
    return {**DEFAULT_SETTINGS, **read_json(SETTINGS_FILE, {})}


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def safe_name(name):
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).stem).strip("._") or "dissertation"
    return stem[:60]


def exam_dir(eid):
    if eid in (".", "..") or not re.fullmatch(r"[A-Za-z0-9._-]+", eid or ""):
        raise KeyError(eid)
    d = EXAMS / eid
    if d.is_symlink() or not d.is_dir():
        raise KeyError(eid)
    return d


def status(d):
    return read_json(d / "status.json", {})


def set_status(d, **kw):
    st = status(d)
    st.update(kw)
    write_json(d / "status.json", st)
    return st


# What each kind of document is called on disk: the drafted Markdown and the working notes beside the PDF.
REPORT_SUFFIX = {"review": "_paper_review.md", "corrections": "_corrections_report.md", "supervision": "_feedback.md"}
WORK_SUFFIX = {"review": "review", "corrections": "corrections", "supervision": "feedback"}


def report_path(d):
    """The examiner's report, or the paper review, corrections report or supervision feedback."""
    st = status(d)
    suffix = REPORT_SUFFIX.get(st.get("kind"), "_examiner_report.md")
    p = d / f"{Path(st.get('pdf', 'x.pdf')).stem}{suffix}"
    if p.exists():
        return p
    found = [Path(x) for x in glob.glob(str(d / f"*{suffix}"))]
    return found[0] if found else p


def meta_path(d):
    p = work_dir(d) / "meta.json"
    if p.exists():
        return p
    found = glob.glob(str(d / f"*_{WORK_SUFFIX.get(status(d).get('kind'), 'examiner')}_work" / "meta.json"))
    return Path(found[0]) if found else None


def is_review(d):
    return status(d).get("kind") == "review"


def doc_kind(d):
    """examination (a dissertation), review (a paper), corrections (a corrected dissertation) or supervision (a draft)."""
    return status(d).get("kind") or "examination"


# Versions of the same work form a series: a paper's review rounds; a dissertation's examination and the corrections
# checks that follow it; a student's successive drafts.
SERIES_FAMILY = {"review": "review", "examination": "dissertation", "corrections": "dissertation",
                 "supervision": "supervision"}


def work_dir(d):
    """The folder of working notes next to the PDF."""
    return d / f"{Path(status(d).get('pdf', 'x.pdf')).stem}_{WORK_SUFFIX.get(status(d).get('kind'), 'examiner')}_work"


PANEL_ROLES = ("methods", "field", "holistic")

def append_progress(d, item):
    item["ts"] = now()
    with open(d / "progress.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")


def panel_stamp(panel):
    return panel.stat().st_mtime_ns if not panel.is_symlink() and panel.is_file() else None
