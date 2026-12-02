"""The examining standards (the bundled skill): installing, editing through chat, history and undo, and
preparing a run's private copy with the examiner's identity."""
import difflib
import hashlib
import json
import re
import shutil
import tempfile
import uuid
from pathlib import Path
from .core import (
    BUNDLED, CRITERIA, CURRENT_STANDARDS, HISTORY, LEVELS, LOCK, ROOT, SKILL, SKILL_CONFIG, STANDARDS, exam_scheme,
    is_review, now, read_json, status, write_json,
)
from .assistants import copy_helpers, report_command, run_stream
from .reports import calibration_offsets_text, write_calibration_notes
from .reviews import PAPER_HISTORY, PREVIOUS_SECTION, REVIEW_SECTIONS, paper_calibration_text
from .documents import DOC_SPECS, is_document


# ---------------------------------------------------------------- skill editing (chat)
SKILL_CHAT = ROOT / "skill_chat.json"
SKILL_RUN = {"proc": None, "status": "", "stopped": False}
SKILL_SYSTEM = f"""You maintain the examiner skill in the current folder. It is used by the Laurea
app for four kinds of work: examiner's reports on BSc, MSc and PhD dissertations (and checks of their corrections), reviews
of journal and conference papers, a supervisor's feedback on students' drafts, and marking students' coursework against a
rubric. The examiner (your user) talks to you here to adjust or ask about the skill. They are an academic, not a
programmer: reply in short, plain, friendly prose, no jargon. You speak for Laurea's standards: never mention Claude,
Anthropic, AI, language models or "the skill"; call it "your standards".

When they ask for a change, make the smallest careful edit that achieves it, in the file where it belongs:
- SKILL.md: the dissertation workflow and writing style; references/marking-rubric.md: the default grading scale, levels and calibration rules;
- references/writing.md: how every point in reports and reviews is written, with examples;
- workflows/corrections.md: checking the corrections in a corrected dissertation against the examiner's report;
- workflows/supervision.md: a supervisor's formative feedback on a student's draft;
- workflows/coursework.md: marking one student's coursework against the assignment's rubric;
- paper/SKILL.md: the paper review workflow and writing style; paper/references/review-rubric.md: how recommendations,
  scores, confidence and required changes are decided for papers;
  references/ml-cv-checklist.md and references/astro-ml-checklist.md: technical checks;
  references/computing-checklist.md, references/speech-language-checklist.md, references/instrumentation-checklist.md and
  references/llm-genai-checklist.md: further technical checks; references/statistics-checklist.md: statistics and
  uncertainty, for every field;
  references/domains.md: which fields are covered and which checklists apply (add new fields here, following its template);
  references/external-research.md: literature search, reference checks and originality screening;
  references/house-preferences.md: the examiner's own standing rules (most "always/never" requests belong here). It has a
  section per kind of work (Dissertations, Paper reviews, Supervision, Coursework) and an "All work" section. Put a rule
  under the kind of work the examiner is working on (given below), and under "All work" only when they say it applies
  everywhere. Replace a section's "(none yet)" line with its first rule. Keep the section headings as they are.
The layouts (templates/examiner-report.md, templates/corrections-report.md, templates/supervision-feedback.md,
paper/templates/paper-review.md) are fixed by Laurea; express
layout preferences as writing rules instead. Venue scales and forms come from Laurea's venue list, not from these files.
Keep these intact unless the examiner explicitly asks and understands the consequence, because the app depends on them:
the five criteria (a)-(e) and the report template's placeholders for their maxima ({{MAX_A}}..{{MAX_E}}, {{DISSERTATION_MAX}},
{{VIVA_MAX}}: the examiner sets the weights in the app, so never hard-code numbers), the report template's section headings and table rows,
the proposed_marks.json format, and the scripts' command-line behaviour.
Only edit Markdown in SKILL.md, references/, workflows/, paper/SKILL.md or paper/references/. In workflows/, keep the
output each workflow writes (its files, their names and their JSON fields) exactly as it is: Laurea reads them.
There are no dissertations, papers, students' work, calibration records,
examiner settings or scripts in this workspace. Do not use any files outside it.
If a request conflicts with these, explain briefly and offer an alternative.
If they only ask a question, answer it from the files without editing anything.
After any edit, end with a short list of what you changed, in plain words. Never use the internet."""


def standard_files(folder):
    folder = folder.resolve()
    paths = [folder / "SKILL.md", folder / "templates" / "examiner-report.md",
             folder / "paper" / "SKILL.md", folder / "paper" / "templates" / "paper-review.md"]
    paths += [p for p in sorted((folder / "references").glob("*.md")) if p.name != "calibration-notes.md"]
    paths += sorted((folder / "paper" / "references").glob("*.md"))
    paths += sorted((folder / "workflows").glob("*.md"))
    files = {}
    for p in paths:
        if not p.is_symlink() and p.is_file() and p.resolve().is_relative_to(folder):
            files[str(p.relative_to(folder))] = p.read_text(encoding="utf-8")
    return files


def write_standards(folder, files):
    for name, contents in files.items():
        p = folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(contents, encoding="utf-8")


def save_standards(store, before, after, message, parent=None, scope=None):
    revision = uuid.uuid4().hex
    folder = store / revision
    write_standards(folder / "files", after)
    write_json(folder / "revision.json", {"revision": revision, "date": now(), "message": message, "parent": parent,
                                          "scope": scope,
                                          "files": sorted(k for k in before.keys() | after.keys()
                                                          if before.get(k) != after.get(k))})
    pending = store / (".current-" + revision)
    pending.symlink_to(Path(revision) / "files")
    pending.replace(store / "current")
    return revision


BUNDLED_REVISION = "bundled"  # parent of the first taught revision: the app's own standards


def current_standards():
    """The standards in use: the examiner's taught revision, else the app's own (read in place, never copied)."""
    return CURRENT_STANDARDS if CURRENT_STANDARDS.is_dir() else BUNDLED


def standards_revision():
    return CURRENT_STANDARDS.resolve().parent.name if CURRENT_STANDARDS.is_dir() else None


def revision_files(revision):
    return BUNDLED if revision == BUNDLED_REVISION else STANDARDS / revision / "files"


def skill_history(limit=None):
    revision = standards_revision()
    history = []
    while revision and (limit is None or len(history) < limit):
        entry = read_json(STANDARDS / revision / "revision.json", {})
        if not entry:
            break
        if entry["parent"] is not None:
            history.append({**entry, "undoable": True})
        revision = entry["parent"]
    return history


def standards_diff(before, after):
    lines = []
    for path in sorted(before.keys() | after.keys()):
        if before.get(path) != after.get(path):
            lines.extend(difflib.unified_diff(before.get(path, "").splitlines(), after.get(path, "").splitlines(),
                                              fromfile=path if path in before else "/dev/null",
                                              tofile=path if path in after else "/dev/null", n=2, lineterm=""))
    return "\n".join(lines)[:30000]


def undo_standards(revision):
    entry = next((entry for entry in skill_history() if entry["revision"] == revision), None)
    if entry is None:
        raise ValueError("This change is unavailable in Laurea's local history.")
    old = standard_files(revision_files(entry["parent"]))
    applied = standard_files(STANDARDS / revision / "files")
    current = standard_files(current_standards())
    restored = current.copy()
    for path in entry["files"]:
        if current.get(path) == old.get(path):
            continue
        if current.get(path) != applied.get(path):
            raise ValueError("A later change edited the same file. Undo that change first.")
        if path in old:
            restored[path] = old[path]
        else:
            restored.pop(path, None)
    problems = validate_skill(restored)
    if problems:
        raise ValueError("Undoing this change would break your standards (" + "; ".join(problems) + ").")
    if restored != current:
        save_standards(STANDARDS, current, restored, "Undo " + entry["message"], standards_revision())
        chat = load_chat()
        chat["messages"].append({"role": "system", "text": f"Undid: {entry['message']}", "ts": now()})
        save_chat(chat)


def validate_skill(files):
    """Things the app relies on; returns a list of problems."""
    problems = []
    def text(rel):
        try:
            return files[rel]
        except Exception:
            problems.append(f"{rel} is missing")
            return ""
    sk = text("SKILL.md")
    if not re.search(r"^name:\s*dissertation-examiner\s*$", sk, re.M):
        problems.append("SKILL.md lost its name: dissertation-examiner header")
    tpl = text("templates/examiner-report.md")
    for title in ("Summary", "Marking scheme", "Viva questions", "Minor corrections", "Declaration"):
        if not re.search(rf"^## \d+\. {title}\s*$", tpl, re.M):
            problems.append(f"report template lost its '{title}' section")
    for need in ["Signature:", "**Recommended dissertation mark**", "**Viva mark**", "**Final mark**",
                 "**Student name**", "**Dissertation title**", "**Examiner**"]:
        if need not in tpl:
            problems.append(f"report template lost '{need}'")
    for k, name, _ in CRITERIA:
        if not re.search(rf"\({k}\)[^\n]*\{{\{{MAX_{k.upper()}\}}\}}", tpl):
            problems.append(f"report template lost criterion ({k}) and its maximum placeholder {{{{MAX_{k.upper()}}}}}")
    for need in ("{{DISSERTATION_MAX}}", "{{VIVA_MAX}}"):
        if need not in tpl:
            problems.append(f"report template lost {need}")
    text("references/house-preferences.md")
    paper = text("paper/SKILL.md")
    if not re.search(r"^name:\s*paper-reviewer\s*$", paper, re.M):
        problems.append("paper/SKILL.md lost its name: paper-reviewer header")
    review = text("paper/templates/paper-review.md")
    for i, title in enumerate(REVIEW_SECTIONS, 1):
        if not re.search(rf"^## {i}\. {re.escape(title)}\s*$", review, re.M):
            problems.append(f"review template lost its '{title}' section")
    for need in ("**Paper**", "**Venue**", "**Recommendation**", "**Confidence**", "### Major", "### Moderate", "### Minor"):
        if need not in review:
            problems.append(f"review template lost '{need}'")
    if PREVIOUS_SECTION not in paper:
        problems.append(f"paper/SKILL.md lost its '{PREVIOUS_SECTION}' instructions for revised versions")
    text("paper/references/review-rubric.md")
    for spec in DOC_SPECS.values():
        text(spec["workflow"])
    # The workflows can be taught too, but what they write is read back by Laurea.
    if "marks.json" not in text("workflows/coursework.md"):
        problems.append("workflows/coursework.md no longer writes marks.json")
    if "panel.json" not in files.get("workflows/supervision.md", "panel.json"):
        problems.append("workflows/supervision.md no longer writes panel.json")
    return problems


def load_chat():
    return {"messages": read_json(SKILL_CHAT, {}).get("messages", [])}


def save_chat(chat):
    write_json(SKILL_CHAT, chat)


# The kinds of work the examiner can teach, with where their standards live.
SCOPES = {
    "dissertations": ("Dissertations: examiner's reports on dissertations and theses, and checks of their corrections",
                      "SKILL.md, references/marking-rubric.md, workflows/corrections.md and the Dissertations section of "
                      "references/house-preferences.md"),
    "papers": ("Paper reviews: reviews of journal and conference papers",
               "paper/SKILL.md, paper/references/review-rubric.md and the Paper reviews section of "
               "references/house-preferences.md"),
    "supervision": ("Supervision: a supervisor's formative feedback on a student's draft",
                    "workflows/supervision.md and the Supervision section of references/house-preferences.md"),
    "coursework": ("Coursework: marking one student's coursework against the assignment's rubric",
                   "workflows/coursework.md and the Coursework section of references/house-preferences.md"),
}


def run_skill_chat(message, provider, path, scope="dissertations"):
    scope = scope if scope in SCOPES else "dissertations"
    chat = load_chat()
    chat["messages"].append({"role": "user", "text": message, "ts": now(), "scope": scope})
    reply = {"role": "assistant", "text": "", "ts": now()}
    chat["messages"].append(reply)
    try:
        save_chat(chat)
        baseline = standard_files(current_standards())
        with tempfile.TemporaryDirectory(prefix="laurea-teaching-", dir=ROOT) as draft:
            work = Path(draft)
            write_standards(work, baseline)
            previous = [{"role": m["role"], "text": m["text"][:1500]} for m in chat["messages"][:-2][-8:]]
            what, where = SCOPES[scope]
            prompt = (f"{SKILL_SYSTEM}\n\nEarlier conversation, for context: {json.dumps(previous, ensure_ascii=False)}"
                      f"\n\nThe examiner is working on {what}. Changes for this kind of work belong in {where}, "
                      "unless they clearly mean another kind of work or all of them. Answer questions about this kind "
                      f"of work.\n\nThe examiner says:\n{message}")
            cmd = report_command(provider, path, work, prompt)
            SKILL_RUN["status"] = "Reading your standards…"

            def register(proc):
                with LOCK:
                    SKILL_RUN["proc"] = proc
                    if SKILL_RUN["stopped"]:
                        proc.terminate()

            code, final, is_error = run_stream(cmd, work, provider, lambda item: None, register)
            revised = standard_files(work)
        with LOCK:
            if SKILL_RUN["stopped"]:
                reply["text"] = "Stopped. Your standards are unchanged."
            elif code != 0 or is_error:
                reply.update(text=final or "The engine could not update your standards.", error=True)
            elif problems := validate_skill(revised):
                reply.update(text="This change would break your standards: " + "; ".join(problems), error=True)
            else:
                reply["text"] = final or "Your standards are up to date."
                if baseline != revised:
                    label = re.sub(r"\s+", " ", message)[:72]
                    revision = save_standards(STANDARDS, baseline, revised, label, standards_revision() or BUNDLED_REVISION,
                                              scope=scope)
                    changes = read_json(STANDARDS / revision / "revision.json", {})
                    reply.update(revision=revision, files=changes["files"], diff=standards_diff(baseline, revised))
    except Exception as e:
        reply.update(text=str(e), error=True)
    finally:
        with LOCK:
            try:
                save_chat(chat)
            finally:
                SKILL_RUN.update(proc=None, status="", stopped=False)


HOUSE_SECTIONS = {"dissertations": "Dissertations", "papers": "Paper reviews", "supervision": "Supervision",
                  "coursework": "Coursework"}


def house_rules(text, scope):
    """The rules under 'All work' and under this kind of work's heading in house-preferences.md, without the
    placeholders; '' when there are none."""
    wanted = {"all work", HOUSE_SECTIONS.get(scope, "").lower()}
    out, current = [], None
    for line in (text or "").splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            current = m.group(1).strip().lower()
            continue
        if current in wanted and line.strip() and line.strip() not in ("- (none yet)", "(none yet)"):
            out.append(line)
    rules = [l for l in out if l.lstrip().startswith(("-", "*")) or re.match(r"^\s*\d+\.", l)]
    return "\n".join(rules)


def standards_fingerprint():
    """A short fingerprint of the standards in use (the app's own, or as taught), recorded with each run, so that
    agreement can be compared from one version of the standards to the next."""
    files = standard_files(current_standards())
    return hashlib.sha1(json.dumps(files, sort_keys=True).encode("utf-8")).hexdigest()[:8]


def bundle_stamp(source):
    """Identifies the app build: its build-id, or (running from source) a hash of the bundled standards."""
    build_id = source.parent / "build-id"
    if build_id.is_file():
        return build_id.read_text(encoding="utf-8").strip()
    return hashlib.sha256(json.dumps(standard_files(source), sort_keys=True).encode()).hexdigest()


def install_examiner():
    """Laurea reads its examining standards and scripts from the app itself. Application Support holds only the
    examiner's own data and what they teach. A new app build clears taught standards, the teaching chat and stale
    copies from earlier versions, so the standards always match the installed app. Settings, signature, calibration
    and examinations are kept."""
    problems = validate_skill(standard_files(BUNDLED))
    if problems:
        raise RuntimeError("The bundled examining standards are incomplete: " + "; ".join(problems))
    if SKILL.exists() and (SKILL.is_symlink() or not SKILL.is_dir()):
        raise RuntimeError("The application-managed examiner folder must be a real directory.")
    for folder in ("references", "templates"):
        (SKILL / folder).mkdir(parents=True, exist_ok=True)
    stamp, marker = bundle_stamp(BUNDLED), SKILL / "bundle-stamp"
    if marker.is_file() and marker.read_text(encoding="utf-8").strip() == stamp:
        return
    for stale in (STANDARDS, SKILL / "scripts", ROOT / "evidence-reviews", ROOT / "skill"):
        if stale.is_dir() and not stale.is_symlink():
            shutil.rmtree(stale)
    for stale in (SKILL_CHAT, SKILL / "config.example.json", SKILL / "SKILL.md"):
        stale.unlink(missing_ok=True)
    marker.write_text(stamp, encoding="utf-8")


def identity_instruction():
    """The examiner's name and institution from Settings, for the examine task."""
    cfg = read_json(SKILL_CONFIG, {})
    name, inst = (cfg.get("examiner_name") or "").strip(), (cfg.get("institution") or "").strip()
    parts = ([f"The examiner is {name}"] if name else []) + ([f"the institution is {inst}"] if inst else [])
    return (" " + "; ".join(parts) + ": use them in the report header.") if parts else ""


def fill_identity(text, cfg):
    """Put the examiner's name and institution from Settings into the report header where the engine left them empty or
    as a placeholder such as [Examiner name]."""
    for field, key in (("Examiner", "examiner_name"), ("Institution", "institution")):
        value = (cfg.get(key) or "").strip().replace("|", "/")
        if value:
            text = re.sub(rf"^(\|[ \t]*\*\*{field}\*\*[ \t]*\|)[ \t]*(?:\[[^\]|]*\]|\{{\{{[^}}|]*\}}\}}|)[ \t]*\|[ \t]*$",
                          lambda m: f"{m.group(1)} {value} |", text, count=1, flags=re.M)
    return text


def prepare_exam_skill(skill, d):
    write_standards(skill, standard_files(current_standards()))
    # Scripts and the report layout always come from the app: they are not taught, and the editor, checker and
    # Word export depend on the layout.
    shutil.copytree(BUNDLED / "scripts", skill / "scripts", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    copy_helpers(skill / "scripts")
    shutil.copy2(BUNDLED / "templates" / "examiner-report.md", skill / "templates" / "examiner-report.md")
    (skill / "paper" / "templates").mkdir(parents=True, exist_ok=True)
    shutil.copy2(BUNDLED / "paper" / "templates" / "paper-review.md", skill / "paper" / "templates" / "paper-review.md")
    for spec in DOC_SPECS.values():
        shutil.copy2(BUNDLED / "templates" / spec["template"], skill / "templates" / spec["template"])
    if is_review(d):  # reviews are anonymous: no name or institution
        entries = [entry for entry in read_json(PAPER_HISTORY, []) if entry.get("exam_id") != d.name]
        (skill / "references" / "calibration-notes.md").write_text(
            "# Learned tendency for papers\n\n" + paper_calibration_text(entries) + "\n", encoding="utf-8")
        return
    cfg = read_json(SKILL_CONFIG, {})
    write_json(skill / "config.json", {k: cfg[k] for k in ("examiner_name", "institution", "output_formats")
                                      if k in cfg})
    if is_document(d):  # corrections checks and feedback are not marked, so no learned offsets apply
        (skill / "references" / "calibration-notes.md").write_text(
            "# Learned offsets\n\nNot used for this document: it is not marked.\n", encoding="utf-8")
        return
    level = status(d).get("level", "msc")
    levels = [(k, name) for k, name in LEVELS if k == level]
    entries = [entry for entry in read_json(HISTORY, []) if entry.get("exam_id") != d.name]
    offsets = calibration_offsets_text(entries, exam_scheme(d), levels)
    (skill / "references" / "calibration-notes.md").write_text("# Learned offsets\n\n" + offsets + "\n", encoding="utf-8")


def ensure_personal_files():
    """config.json, calibration notes and history are personal (not in git); create them on first run."""
    if not SKILL_CONFIG.exists() and (BUNDLED / "config.example.json").exists():
        shutil.copyfile(BUNDLED / "config.example.json", SKILL_CONFIG)
    if not HISTORY.exists():
        write_json(HISTORY, [])
    write_calibration_notes(read_json(HISTORY, []))
