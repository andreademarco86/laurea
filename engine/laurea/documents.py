"""Plain section documents: corrections checks on a corrected dissertation, and supervision feedback on drafts."""
import datetime as dt
import re
import shutil
import subprocess
from .core import (
    BUNDLED, ENV, PANEL_ROLES, PYTHON, doc_kind, meta_path, read_json, report_path, status, work_dir,
)
from .reports import SIGNATURE, _items, parse_report
from .reviews import earlier_rounds, response_text, review_round, review_series


def is_document(d):
    """Corrections checks and supervision feedback: plain section documents (see DOC_SPECS)."""
    return doc_kind(d) in DOC_SPECS


# ---------------------------------------------------------------- documents: corrections checks and supervision
# A corrections check (a corrected dissertation, checked against the examiner's required corrections) and supervision
# feedback (formative feedback on a student's draft) are plain section documents: a header table, then numbered
# sections that are either free text or a numbered list. Their layout lives in templates/ and is owned by the app.
DOC_SPECS = {
    "corrections": {
        "template": "corrections-report.md",
        "workflow": "workflows/corrections.md",
        "header": [("student", "Student name", None), ("title", "Dissertation title", None), ("degree", "Degree", None),
                   ("institution", "Institution", None), ("examiner", "Examiner", None),
                   ("outcome", "Outcome", ["Corrections accepted", "Further corrections required"])],
        "sections": [("summary", "Summary", "text", False),
                     ("substantial", "Substantial corrections", "list", False),
                     ("minor", "Minor corrections", "list", False),
                     ("new", "New issues", "list", False),
                     ("further", "Further corrections required", "list", False)],
        "declaration": True,
        "identity": {"examiner": "examiner_name", "institution": "institution"},
    },
    "supervision": {
        "template": "supervision-feedback.md",
        "workflow": "workflows/supervision.md",
        "header": [("student", "Student", None), ("draft", "Draft", None), ("degree", "Degree", None),
                   ("version", "Version", None), ("supervisor", "Supervisor", None)],
        "sections": [("overview", "Where the draft stands", "text", False),
                     ("progress", "Since the last draft", "text", True),
                     ("priorities", "Priorities for the next draft", "list", False),
                     ("comments", "Comments by section", "list", False),
                     ("edits", "Line edits", "list", False),
                     ("questions", "Questions for our next meeting", "list", False)],
        "declaration": False,
        "identity": {"supervisor": "examiner_name"},
    },
}
CORRECTION_STATUSES = ("Done", "Partly done", "Not done")
DRAFT_TYPES = {"proposal": "research proposal", "chapter": "chapter or chapters", "full": "full draft",
               "progress": "progress report"}


def doc_spec(d):
    return DOC_SPECS[doc_kind(d)]


def doc_spec_info(spec):
    """What the app needs to lay out the editor."""
    return {"header": [{"key": k, "label": label, "choices": choices} for k, label, choices in spec["header"]],
            "sections": [{"key": k, "title": title, "kind": kind, "optional": optional}
                         for k, title, kind, optional in spec["sections"]],
            "declaration": spec["declaration"]}


def parse_doc(md, spec):
    """{doc_title, header: {key: value}, sections: {key: {text} or {items}}, date} from a document's Markdown."""
    title = re.search(r'^title:\s*"?(.*?)"?\s*$', md, re.M)
    header = {}
    for key, label, _ in spec["header"]:
        m = re.search(rf"^\|\s*\*\*{re.escape(label)}\*\*\s*\|\s*(.*?)\s*\|\s*$", md, re.M)
        header[key] = m.group(1).strip() if m else ""
    found = {m.group(1).strip().lower(): m for m in re.finditer(r"^##\s+\d+\.\s+(.+?)\s*$", md, re.M)}
    heads = sorted(found.values(), key=lambda m: m.start())
    sections = {}
    for key, title_text, kind, _ in spec["sections"]:
        m = found.get(title_text.lower())
        if not m:
            sections[key] = {"items": []} if kind == "list" else {"text": ""}
            continue
        nxt = next((h.start() for h in heads if h.start() > m.start()), len(md))
        block = md[m.end():nxt].strip()
        if kind == "list":
            items = _items(block, numbered=True)
            if not items and block and not re.fullmatch(r"none( required)?\.?", block, re.I):
                items = [block]  # prose where a list belongs: keep it as one item
            sections[key] = {"items": items}
        else:
            sections[key] = {"text": block}
    date = re.search(r"^Date:\s*(.*?)\s*$", md, re.M)
    date = date.group(1).strip() if date else ""
    return {"doc_title": title.group(1) if title else "", "header": header, "sections": sections,
            "date": "" if set(date) <= {"_", " "} else date}


def write_doc(doc, spec):
    """The document as Markdown, in the template's layout. Optional sections are left out when empty, and the
    remaining sections are numbered in order."""
    def one(text):
        return re.sub(r"\s*\n\s*", " ", (text or "").strip()).replace("|", "/")

    header = doc.get("header") or {}
    sections = doc.get("sections") or {}
    out = ["---", f'title: "{(doc.get("doc_title") or "").replace(chr(34), chr(39))}"', "---", "", "| | |", "|---|---|"]
    out += [f"| **{label}** | {one(header.get(key))} |" for key, label, _ in spec["header"]]
    n = 0
    for key, title, kind, optional in spec["sections"]:
        value = sections.get(key) or {}
        if kind == "list":
            items = [i.strip() for i in value.get("items") or [] if i and i.strip()]
            if optional and not items:
                continue
            body = "\n".join(f"{i}. {one(t)}" for i, t in enumerate(items, 1)) or "None required."
        else:
            text = (value.get("text") or "").strip()
            if optional and not text:
                continue
            body = text
        n += 1
        out += ["", f"## {n}. {title}", "", body]
    if spec["declaration"]:
        date = (doc.get("date") or "").strip() or "______________________________"
        out += ["", f"## {n + 1}. Declaration", "", "&nbsp;", "", "Signature: ![Signature](signature.png){width=4.5cm}",
                "", "&nbsp;", "", f"Date: {date}"]
    return "\n".join(out) + "\n"


def check_doc(d):
    """Run the document checker for a corrections report or supervision feedback."""
    rp = report_path(d)
    rp.with_suffix(".docx").unlink(missing_ok=True)
    args = [PYTHON, str(BUNDLED / "scripts" / "check_doc.py"), str(rp), "--kind", doc_kind(d), "--round", str(review_round(d))]
    original = original_examination(d) if doc_kind(d) == "corrections" else None
    if original and report_path(original).is_file():
        args += ["--previous", str(report_path(original))]
    mp = meta_path(d)
    if mp:
        args += ["--meta", str(mp)]
    chk = subprocess.run(args, capture_output=True, text=True, env=ENV)
    return {"check_ok": chk.returncode == 0, "check": (chk.stdout + chk.stderr).strip(), "render_ok": True, "render": ""}


def export_document(d):
    """A corrections report is signed and dated like the examiner's report; supervision feedback is not signed."""
    rp = report_path(d)
    if not rp.is_file():
        return None, "There is nothing to export yet."
    spec = doc_spec(d)
    args = []
    if spec["declaration"]:
        if not SIGNATURE.is_file() or SIGNATURE.is_symlink():
            return None, "Add your signature in Settings → General, then export. The corrections report is signed."
        doc = parse_doc(rp.read_text(encoding="utf-8"), spec)
        if not doc["date"]:
            doc["date"] = dt.date.today().strftime("%d/%m/%Y")
            rp.write_text(write_doc(doc, spec), encoding="utf-8")
        args = ["--resource-path", str(SIGNATURE.parent)]
    out = rp.with_suffix(".docx")
    out.unlink(missing_ok=True)
    r = subprocess.run([PYTHON, str(BUNDLED / "scripts" / "md_to_docx.py"), str(rp), str(out), *args],
                       capture_output=True, text=True, env=ENV, cwd=str(d))
    if r.returncode != 0 or not out.is_file():
        out.unlink(missing_ok=True)
        return None, "The Word document could not be produced: " + (r.stderr or r.stdout).strip()[-400:]
    return out, None


def original_examination(d):
    """For a corrections check: the dissertation's examination (the first round of its series)."""
    for p in [*earlier_rounds(d), d]:
        if doc_kind(p) == "examination":
            return p
    return None


def prepare_versions(d, work):
    """For a later version (a corrected dissertation or a student's next draft): the earlier documents as they were
    finalised, a map of what changed since the previous version and, if given, the author's notes, all in
    <work>/previous. Returns the run's instructions."""
    rounds = earlier_rounds(d)
    if not rounds:
        return ""
    folder = work / "previous"
    if folder.is_symlink():
        return ""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    names = []
    for p in rounds:
        rp = report_path(p)
        if not rp.is_file():
            continue
        name = {"examination": "examiner-report.md", "corrections": f"round-{review_round(p)}-corrections.md",
                "supervision": f"draft-{review_round(p)}-feedback.md"}[doc_kind(p)]
        shutil.copyfile(rp, folder / name)
        names.append(name)
    notes = response_text(d)
    notes_name = "candidate-corrections.txt" if doc_kind(d) == "corrections" else "student-notes.txt"
    if notes.strip():
        (folder / notes_name).write_text(notes, encoding="utf-8")
    old_pages, new_pages = work_dir(rounds[-1]) / "pages.txt", work / "pages.txt"
    changes = ""
    if old_pages.is_file() and new_pages.is_file():
        r = subprocess.run([PYTHON, str(BUNDLED / "scripts" / "version_diff.py"), str(old_pages), str(new_pages),
                            str(folder / "version-changes.md")], capture_output=True, text=True, env=ENV, timeout=300)
        if r.returncode == 0:
            changes = "version-changes.md maps where the text changed since the previous version. "
    if not names:
        return ""
    if doc_kind(d) == "corrections":
        return (f"\n\nThis is a corrected version of a dissertation examined before. In `{work.name}/previous/` are "
                f"{', '.join(names)}: the examiner's report as finalised, with the required substantial (S1, S2, …) "
                "and minor (C1, C2, …) corrections, and any earlier corrections reports. " + changes
                + (f"{notes_name} is the candidate's own list of corrections: check each claim in it against the "
                   "corrected dissertation. " if notes.strip() else
                   "There is no list from the candidate: find each correction in the corrected dissertation yourself. ")
                + "Follow workflows/corrections.md. The mark agreed at the viva stands: do not re-mark.")
    return (f"\n\nThis is draft {review_round(d)} of work you gave feedback on before. In `{work.name}/previous/` is "
            f"the earlier feedback as the supervisor finalised it ({', '.join(names)}). " + changes
            + (f"{notes_name} is the student's note on what they changed: check it against the draft. " if notes.strip()
               else "")
            + "Follow the 'Later drafts' section of workflows/supervision.md: say what improved and what is still "
            "open from the earlier priorities, in the 'Since the last draft' section.")


def supervision_panel(d):
    """For the supervisor only: each reader's one-line view and the indicative grade band, from panel.json."""
    panel = work_dir(d) / "panel.json"
    data = read_json(panel, {}) if not panel.is_symlink() else {}
    if not isinstance(data, dict):
        return None
    notes = data.get("notes") if isinstance(data.get("notes"), dict) else {}
    notes = {r: notes[r].strip()[:500] for r in PANEL_ROLES if isinstance(notes.get(r), str) and notes[r].strip()}
    ind = data.get("indicative") if isinstance(data.get("indicative"), dict) else {}
    grade = ind.get("grade").strip()[:24] if isinstance(ind.get("grade"), str) else ""
    reason = ind.get("reason").strip()[:400] if isinstance(ind.get("reason"), str) else ""
    if not notes and not grade:
        return None
    return {"notes": notes, "indicative": {"grade": grade, "reason": reason} if grade else None}


def doc_summary_info(d, info):
    """Sidebar details for a corrections check or supervision feedback."""
    st = status(d)
    info.update(kind=doc_kind(d), series=review_series(d), round=review_round(d), level=st.get("level", "msc"),
                draft_type=st.get("draft_type"))
    rp = report_path(d)
    if rp.exists():
        try:
            doc = parse_doc(rp.read_text(encoding="utf-8"), doc_spec(d))
            h = doc["header"]
            info.update(student=h.get("student", ""), title=h.get("title") or h.get("draft", ""),
                        outcome=h.get("outcome") or None)
        except Exception:
            pass
    if not info.get("student") and doc_kind(d) == "corrections":
        original = original_examination(d)
        if original and report_path(original).is_file():
            try:
                h = parse_report(report_path(original).read_text(encoding="utf-8"))["header"]
                info.update(student=h.get("student", ""), title=h.get("title", ""))
            except Exception:
                pass
    return info
