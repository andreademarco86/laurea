"""Paper reviews: venues and reviewer forms, the review document, review rounds and paper calibration."""
import datetime as dt
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from .core import (
    BUNDLED, CALIBRATION_HALF_LIFE, ENV, EXAMS, PYTHON, SERIES_FAMILY, SHRINK_K, SKILL, doc_kind, exam_dir,
    meta_path, now, panel_stamp, read_json, report_path, status, work_dir, write_json,
)
from .reports import _items


# ---------------------------------------------------------------- paper reviews
# A review lives in an examination folder whose status.json has kind "review" and the venue's id. The venue's
# reviewer form (recommendation scale, scores, confidence, form fields, policy) is snapshotted as venue.json when
# the review starts, so a review keeps the form it was written for.
REVIEW_PARTS = ("summary", "strengths", "weaknesses", "questions", "changes_major", "changes_moderate", "changes_minor",
                "limitations", "ethics")
REVIEW_TONES = ("accept", "borderline", "revise", "reject")
POLICY_LEVELS = ("permitted", "disclose", "restricted", "prohibited", "unknown")
REVIEW_ROLES = ("soundness", "novelty", "clarity")
CHANGE_TIERS = (("major", "Major"), ("moderate", "Moderate"), ("minor", "Minor"))
PREVIOUS_SECTION = "Response to the previous review"
REVIEW_SECTIONS = ["Summary", "Scores", "Strengths", "Weaknesses", "Questions for the authors", "Required changes",
                   "Limitations and broader impact", "Ethical concerns",
                   "Confidential comments to the area chair or editor", "Before you submit"]


def load_venues():
    """The bundled venue database, with shared forms ($ref) resolved."""
    data = read_json(BUNDLED / "paper" / "venues.json", {})
    shared = data.get("shared") or {}
    venues = []
    for raw in data.get("venues") or []:
        v = json.loads(json.dumps(raw))
        for key in ("recommendation", "policy"):
            if isinstance(v.get(key), dict) and "$ref" in v[key]:
                v[key] = shared.get(v[key]["$ref"], {}).get(key)
        if any(isinstance(f, dict) and "$ref" in f for f in v.get("form_fields") or []):
            v["form_fields"] = [g for f in v["form_fields"]
                                for g in ((shared.get(f["$ref"], {}).get("form_fields") or []) if "$ref" in f else [f])]
        venues.append(v)
    return venues


def venue_problems(v):
    """What is wrong with one venue entry (an empty list when it is usable)."""
    problems = []
    vid = v.get("id") if isinstance(v, dict) else None
    name = f"venue {vid or '?'}"
    if not isinstance(v, dict) or not re.fullmatch(r"[a-z0-9-]{2,40}", vid or ""):
        return [f"{name}: id must be 2-40 lowercase letters, digits or dashes"]
    if not str(v.get("name") or "").strip():
        problems.append(f"{name}: no name")
    if v.get("kind") not in ("conference", "journal"):
        problems.append(f"{name}: kind must be conference or journal")

    def scale(s, what, tones):
        if not isinstance(s, dict) or not isinstance(s.get("options"), list) or len(s["options"]) < 2:
            problems.append(f"{name}: {what} needs at least two options")
            return
        values = [str(o.get("value", "")) for o in s["options"] if isinstance(o, dict)]
        if len(values) != len(s["options"]) or len(set(values)) != len(values) or not all(values):
            problems.append(f"{name}: {what} options need distinct values")
        if any(not str(o.get("label") or "").strip() for o in s["options"]):
            problems.append(f"{name}: every {what} option needs a label")
        if tones and any(o.get("tone") not in REVIEW_TONES for o in s["options"]):
            problems.append(f"{name}: every {what} option needs a tone ({', '.join(REVIEW_TONES)})")

    scale(v.get("recommendation"), "recommendation", True)
    keys = []
    for s in v.get("scores") or []:
        keys.append(s.get("key") if isinstance(s, dict) else None)
        if not isinstance(s, dict) or not re.fullmatch(r"[a-z_]{2,30}", s.get("key") or "") or not s.get("name"):
            problems.append(f"{name}: each score needs a key and a name")
        else:
            scale(s, f"score {s['key']}", False)
    if len(set(keys)) != len(keys):
        problems.append(f"{name}: score keys must be distinct")
    if v.get("confidence") is not None:
        scale(v["confidence"], "confidence", False)
    fields = v.get("form_fields")
    if not isinstance(fields, list) or not fields:
        problems.append(f"{name}: no form fields")
    else:
        used = [p for f in fields if isinstance(f, dict) for p in f.get("from") or []]
        if any(p not in REVIEW_PARTS for p in used):
            problems.append(f"{name}: form fields may only use {', '.join(REVIEW_PARTS)}")
        if "summary" not in used or "weaknesses" not in used:
            problems.append(f"{name}: the form fields must include the summary and the weaknesses")
    sub = v.get("submission")
    if sub is not None:  # the desk check's length limit and required statements
        if not isinstance(sub, dict) or not str(sub.get("limit") or "").strip():
            problems.append(f"{name}: submission needs a limit description")
        elif sub.get("pages") is not None and not (type(sub["pages"]) is int and 0 < sub["pages"] < 100):
            problems.append(f"{name}: submission pages must be a whole number of pages")
        elif any(not isinstance(r, dict) or not r.get("name") for r in sub.get("required") or []):
            problems.append(f"{name}: each required statement needs a name")
    policy = v.get("policy")
    if not isinstance(policy, dict) or policy.get("level") not in POLICY_LEVELS or not str(policy.get("text") or "").strip():
        problems.append(f"{name}: policy needs a level ({', '.join(POLICY_LEVELS)}) and text")
    return problems


def venue_by_id(vid):
    return next((v for v in load_venues() if v["id"] == vid), None)


def exam_venue(d):
    """The reviewer form this review was written for: its snapshot, else the chosen venue."""
    v = read_json(d / "venue.json", None)
    if isinstance(v, dict) and not venue_problems(v):
        return v
    return venue_by_id(status(d).get("venue") or "") or venue_by_id("generic-conference")


def option_index(entry, options):
    """The index of the option an entry like '4: Borderline accept' (or a bare value or label) names, or None."""
    text = str(entry or "").strip().strip("*").strip()
    value, _, label = text.partition(":")
    for i, o in enumerate(options):
        if value.strip() == str(o["value"]) and (not label.strip() or label.strip().lower() == str(o["label"]).lower()):
            return i
    for i, o in enumerate(options):
        if text.lower() == str(o["label"]).lower():
            return i
    return None


def option_value(entry, options):
    i = option_index(entry, options)
    return str(options[i]["value"]) if i is not None else ""


def option_text(value, options):
    """'4: Borderline accept' on numeric scales; the label alone on worded ones ('Minor revision')."""
    o = next((o for o in options if str(o["value"]) == str(value)), None)
    if not o:
        return ""
    try:
        float(o["value"])
    except ValueError:
        return o["label"]
    return f"{o['value']}: {o['label']}"


def _review_section(md, title):
    m = re.search(rf"^## \d+\.\s*{re.escape(title)}\s*$", md, re.M | re.I)
    if not m:
        return ""
    rest = md[m.end():]
    e = re.search(r"^## ", rest, re.M)
    return rest[: e.start()] if e else rest


def _review_subsection(block, title):
    m = re.search(rf"^### {re.escape(title)}\s*$", block, re.M | re.I)
    if not m:
        return ""
    rest = block[m.end():]
    e = re.search(r"^##", rest, re.M)
    return rest[: e.start()] if e else rest


def _free_text(block):
    text = block.strip()
    return "" if re.fullmatch(r"(?i)none(?: required)?\.?", text) else text


def parse_review(md, venue):
    """The review's parts; recommendation, scores and confidence as the venue's option values ('' when unset)."""
    def head(field):
        m = re.search(rf"^\|\s*\*\*{re.escape(field)}\*\*\s*\|\s*(.*?)\s*\|\s*$", md, re.M)
        return m.group(1).strip() if m else ""

    r = {"paper": head("Paper"), "venue": head("Venue") or venue.get("name", ""),
         "recommendation": option_value(head("Recommendation"), venue["recommendation"]["options"]),
         "confidence": option_value(head("Confidence"), venue["confidence"]["options"]) if venue.get("confidence") else "",
         "summary": _review_section(md, "Summary").strip(), "scores": {},
         "previous": _items(_review_section(md, PREVIOUS_SECTION), numbered=True)}
    table = _review_section(md, "Scores")
    for s in venue.get("scores") or []:
        m = re.search(rf"^\|\s*{re.escape(s['name'])}\s*\|\s*(.*?)\s*\|\s*$", table, re.M | re.I)
        r["scores"][s["key"]] = option_value(m.group(1), s["options"]) if m else ""
    r["strengths"] = _items(_review_section(md, "Strengths"), numbered=True)
    r["weaknesses"] = _items(_review_section(md, "Weaknesses"), numbered=True)
    r["questions"] = _items(_review_section(md, "Questions for the authors"), numbered=True)
    changes = _review_section(md, "Required changes")
    r["changes"] = {key: _items(_review_subsection(changes, title), numbered=True) for key, title in CHANGE_TIERS}
    r["limitations"] = _free_text(_review_section(md, "Limitations and broader impact"))
    r["ethics"] = _free_text(_review_section(md, "Ethical concerns"))
    r["confidential"] = _free_text(_review_section(md, "Confidential comments to the area chair or editor"))
    r["submission"] = _items(_review_section(md, "Before you submit"), numbered=True)
    return r


def write_review(r, venue):
    def one(s):
        return re.sub(r"\s*\n\s*", " ", (s or "").strip())

    def cell(s):
        return one(s).replace("|", "/")

    def items(xs, empty):
        xs = [one(x) for x in xs or [] if one(x)]
        return [f"{i}. {x}" for i, x in enumerate(xs, 1)] or [empty]

    def para(s):
        return (s or "").strip() or "None."

    conf = venue.get("confidence")
    numbers = iter(range(1, 20))
    L = ['---', 'title: "Paper Review"', '---', '', '| | |', '|---|---|',
         f"| **Paper** | {cell(r.get('paper'))} |",
         f"| **Venue** | {cell(r.get('venue') or venue.get('name'))} |",
         f"| **Recommendation** | {option_text(r.get('recommendation'), venue['recommendation']['options'])} |",
         f"| **Confidence** | {option_text(r.get('confidence'), conf['options']) if conf else 'Not asked by this venue.'} |",
         "", f"## {next(numbers)}. Summary", "", (r.get("summary") or "").strip(), ""]
    if [x for x in r.get("previous") or [] if one(x)]:  # a revised version: how the earlier points were answered
        L += [f"## {next(numbers)}. {PREVIOUS_SECTION}", "", *items(r.get("previous"), "None."), ""]
    L += [f"## {next(numbers)}. Scores", ""]
    if venue.get("scores"):
        L += ["| Criterion | Score |", "|---|---|"]
        L += [f"| {s['name']} | {option_text((r.get('scores') or {}).get(s['key']), s['options'])} |" for s in venue["scores"]]
    else:
        L.append("No separate scores for this venue.")
    L += ["", f"## {next(numbers)}. Strengths", "", *items(r.get("strengths"), "None."), "",
          f"## {next(numbers)}. Weaknesses", "", *items(r.get("weaknesses"), "None."), "",
          f"## {next(numbers)}. Questions for the authors", "", *items(r.get("questions"), "None."), "",
          f"## {next(numbers)}. Required changes", ""]
    for key, title in CHANGE_TIERS:
        L += [f"### {title}", "", *items((r.get("changes") or {}).get(key), "None required."), ""]
    L += [f"## {next(numbers)}. Limitations and broader impact", "", para(r.get("limitations")), "",
          f"## {next(numbers)}. Ethical concerns", "", para(r.get("ethics")), "",
          f"## {next(numbers)}. Confidential comments to the area chair or editor", "", para(r.get("confidential")), "",
          f"## {next(numbers)}. Before you submit", "", *items(r.get("submission"), "Nothing found to fix before submission."), ""]
    return "\n".join(L)


def review_tone(review, venue):
    o = next((o for o in venue["recommendation"]["options"] if str(o["value"]) == review.get("recommendation")), None)
    return (o.get("label"), o.get("tone")) if o else ("", "")


def check_review(d):
    """Run the review checker against the review's venue form."""
    rp = report_path(d)
    rp.with_suffix(".docx").unlink(missing_ok=True)
    venue = d / "venue.json"
    if not venue.is_file():
        write_json(venue, exam_venue(d))
    args = [PYTHON, str(BUNDLED / "scripts" / "check_review.py"), str(rp), "--venue", str(venue)]
    mp = meta_path(d)
    if mp:
        args += ["--meta", str(mp)]
    chk = subprocess.run(args, capture_output=True, text=True, env=ENV)
    return {"check_ok": chk.returncode == 0, "check": (chk.stdout + chk.stderr).strip(), "render_ok": True, "render": ""}


def review_panel(d, venue):
    """The three reviewers' and the area chair's recommendations and scores, for the internal notes."""
    panel = work_dir(d) / "panel.json"
    if work_dir(d).is_symlink() or panel_stamp(panel) is None:
        return None
    data = read_json(panel, {})
    if not isinstance(data, dict):
        return None
    keys = [s["key"] for s in venue.get("scores") or []]
    rec_options = venue["recommendation"]["options"]

    def ratings(values):
        if not isinstance(values, dict):
            return {}
        out = {}
        rec = option_value(values.get("recommendation"), rec_options)
        if rec:
            out["recommendation"] = rec
        scores = values.get("scores") if isinstance(values.get("scores"), dict) else {}
        for s in venue.get("scores") or []:
            v = option_value(scores.get(s["key"]), s["options"])
            if v:
                out[s["key"]] = v
        if venue.get("confidence"):
            v = option_value(values.get("confidence"), venue["confidence"]["options"])
            if v:
                out["confidence"] = v
        return out

    def notes(values, allowed):
        if not isinstance(values, dict):
            return {}
        return {k: values[k].strip()[:500] for k in allowed if isinstance(values.get(k), str) and values[k].strip()}

    reviewers = data.get("reviewers") if isinstance(data.get("reviewers"), dict) else {}
    out = {"reviewers": {role: ratings(reviewers.get(role)) for role in REVIEW_ROLES}, "chair": ratings(data.get("chair"))}
    if not out["chair"] and not any(out["reviewers"].values()):
        return None
    items = ["recommendation", *keys]
    resolution = data.get("resolution") if isinstance(data.get("resolution"), dict) else {}
    decisions = notes(resolution.get("criteria"), items)
    disputes = data.get("disputes") if isinstance(data.get("disputes"), dict) else {}
    for k in items:
        ruling = disputes.get(k, {}).get("ruling") if isinstance(disputes.get(k), dict) else None
        if k not in decisions and isinstance(ruling, str) and ruling.strip():
            decisions[k] = ruling.strip()[:500]
    low = data.get("low_confidence")
    out.update(notes=notes(data.get("notes"), REVIEW_ROLES), summary=notes(resolution, ("summary",)).get("summary"),
               decisions=decisions, low_confidence=[k for k in items if isinstance(low, list) and k in low])
    return out


def snapshot_review_proposal(d):
    venue = exam_venue(d)
    r = parse_review(report_path(d).read_text(encoding="utf-8"), venue)
    write_json(d / "proposed.json", {"kind": "review", "recommendation": r["recommendation"], "scores": r["scores"],
                                     "confidence": r["confidence"], "at": now()})


# Paper calibration is one tendency for all venues: how far, as a share of the venue's scale, the reviewer moves
# the proposed recommendation. Scales differ in length, so a move of one step on a four-option journal scale counts
# for more than one step on ARR's nine options.
PAPER_HISTORY = SKILL / "references" / "paper-calibration-history.json"


def record_paper_calibration(d, review, note=None):
    prop = read_json(d / "proposed.json", {})
    venue = exam_venue(d)
    options = [str(o["value"]) for o in venue["recommendation"]["options"]]
    if prop.get("kind") != "review" or prop.get("recommendation") not in options or review.get("recommendation") not in options:
        return None
    entries = read_json(PAPER_HISTORY, [])
    e = next((x for x in entries if x["exam_id"] == d.name), None)
    if e is None:
        e = {"exam_id": d.name, "include": True}
        entries.append(e)
    # Options are listed best first, so moving to a lower index is a more favourable recommendation.
    steps = options.index(prop["recommendation"]) - options.index(review["recommendation"])
    if "date" not in e or e.get("final") != review["recommendation"]:
        e["date"] = dt.date.today().isoformat()
    e.update(venue=venue["id"], venue_name=venue["name"], label=(review.get("paper") or "")[:80],
             proposed=option_text(prop["recommendation"], venue["recommendation"]["options"]),
             final=review["recommendation"], final_label=option_text(review["recommendation"], venue["recommendation"]["options"]),
             steps=steps, delta=round(steps / (len(options) - 1), 3))
    if note is not None:
        e["note"] = note.strip()
    write_json(PAPER_HISTORY, entries)
    return compute_paper_offset(entries)


def compute_paper_offset(entries):
    """The learned tendency, as a share of a scale's span (positive: more favourable than proposed). Like the
    examination offsets, it needs at least three reviews moved the same way and two thirds agreement by weight."""
    inc = [e for e in entries if e.get("include", True)]
    today = dt.date.today()
    samples = []
    for e in inc:
        try:
            age = max(0, (today - dt.date.fromisoformat(e.get("date", ""))).days)
        except (ValueError, TypeError):
            age = CALIBRATION_HALF_LIFE
        samples.append((max(-0.5, min(0.5, float(e.get("delta") or 0))), 0.5 ** (age / CALIBRATION_HALF_LIFE)))
    weight = sum(w for _, w in samples)
    direction = sum(x * w for x, w in samples) / weight if weight else 0
    agreeing = [w for x, w in samples if x * direction > 0]
    ready = len(agreeing) >= 3 and weight > 0 and sum(agreeing) / weight >= 2 / 3
    shift = round(max(-0.25, min(0.25, direction * weight / (weight + SHRINK_K))), 3) if ready else 0.0
    return {"n": len(inc), "shift": shift, "agreeing": len(agreeing), "ready": ready}


def paper_calibration_text(entries):
    c = compute_paper_offset(entries)
    if not c["ready"]:
        return ("No consistent tendency learned for papers yet: apply no shift."
                if c["n"] else "No paper reviews recorded yet: apply no shift.")
    direction = "more favourable" if c["shift"] > 0 else "less favourable"
    return (f"Across {c['n']} reviews, the reviewer has consistently moved the proposed recommendation to a {direction} "
            f"option. Learned shift: {c['shift']:+.2f} of the venue scale's span (from best to worst option). For this "
            f"venue, multiply by (number of options - 1) and round to whole steps; apply it only where the evidence leaves "
            f"room for the shifted option, and never to the scores.")


def forget_paper_calibration(eid):
    entries = read_json(PAPER_HISTORY, [])
    if any(x["exam_id"] == eid for x in entries):
        write_json(PAPER_HISTORY, [x for x in entries if x["exam_id"] != eid])


def export_review(d):
    """The review as a Word document, for journals that take a referee report as a file."""
    rp = report_path(d)
    if not rp.is_file():
        return None, "There is no review to export yet."
    out = rp.with_suffix(".docx")
    out.unlink(missing_ok=True)
    r = subprocess.run([PYTHON, str(BUNDLED / "scripts" / "md_to_docx.py"), str(rp), str(out)],
                       capture_output=True, text=True, env=ENV, cwd=str(d))
    if r.returncode != 0 or not out.is_file():
        out.unlink(missing_ok=True)
        return None, "The Word review could not be produced: " + (r.stderr or r.stdout).strip()[-400:]
    return out, None


def review_round(d):
    try:
        return max(1, int(status(d).get("round") or 1))
    except (TypeError, ValueError):
        return 1


def review_series(d):
    return status(d).get("series") or d.name


def earlier_rounds(d):
    """The earlier rounds of this paper, oldest first, following each round's link to the one before."""
    chain, seen, cur = [], {d.name}, status(d).get("previous")
    while cur and cur not in seen:
        seen.add(cur)
        try:
            p = exam_dir(cur)
        except KeyError:
            break
        chain.append(p)
        cur = status(p).get("previous")
    return list(reversed(chain))


def series_rounds(d):
    """Every version in this series (including later ones), by round."""
    series, family = review_series(d), SERIES_FAMILY.get(doc_kind(d))
    found = [p for p in EXAMS.iterdir() if p.is_dir() and not p.is_symlink()
             and SERIES_FAMILY.get(doc_kind(p)) == family and review_series(p) == series]
    return sorted(found, key=review_round)


def response_text(d):
    """The authors' optional response to the previous review, as text: pasted, or extracted from a PDF."""
    md = d / "response.md"
    if md.is_file() and not md.is_symlink():
        return md.read_text(encoding="utf-8", errors="replace")
    pdf = d / "response.pdf"
    if not pdf.is_file() or pdf.is_symlink():
        return ""
    with tempfile.TemporaryDirectory(prefix=".laurea-response-", dir=d) as staging:
        try:
            subprocess.run([PYTHON, str(BUNDLED / "scripts" / "extract_pdf.py"), str(pdf), staging], cwd=d, env=ENV,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
        except subprocess.SubprocessError:
            return ""
        pages = Path(staging) / "pages.txt"
        return pages.read_text(encoding="utf-8", errors="replace") if pages.is_file() else ""


def prepare_resubmission(d, work):
    """For a revised version: the earlier reviews as the reviewer finalised them, a map of what changed since the
    previous version and, if given, the authors' response, all in <work>/previous. Returns the run's instructions."""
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
        if rp.is_file():
            name = f"round-{review_round(p)}-review.md"
            shutil.copyfile(rp, folder / name)
            names.append(name)
    response = response_text(d)
    if response.strip():
        (folder / "response.txt").write_text(response, encoding="utf-8")
    old_pages, new_pages = work_dir(rounds[-1]) / "pages.txt", work / "pages.txt"
    changes = ""
    if old_pages.is_file() and new_pages.is_file():
        r = subprocess.run([PYTHON, str(BUNDLED / "scripts" / "version_diff.py"), str(old_pages), str(new_pages),
                            str(folder / "version-changes.md")], capture_output=True, text=True, env=ENV, timeout=300)
        if r.returncode == 0:
            changes = "version-changes.md maps where the text changed since the previous version. "
    if not names:
        return ""
    return (f"\n\nThis is round {review_round(d)}: a revised version of a paper reviewed before. In `{work.name}/previous/` "
            f"are the earlier reviews as the reviewer finalised them ({', '.join(names)}). "
            + changes + ("response.txt is the authors' response to the previous review: check each claim in it against "
                         "the revised paper. " if response.strip() else
                         "There is no response letter: check the revision against each earlier point yourself. ")
            + "Follow the 'Revised versions' section of paper/SKILL.md: answer every point of the latest "
            "earlier review in the Response to the previous review section, keep the bar where it was, and raise new "
            "major points only for problems the revision introduced or serious flaws missed before.")


def review_summary_info(d, info):
    venue = exam_venue(d)
    info.update(kind="review", venue=venue["name"], venue_kind=venue["kind"], series=review_series(d),
                round=review_round(d))
    rp = report_path(d)
    if rp.exists():
        try:
            r = parse_review(rp.read_text(encoding="utf-8"), venue)
            label, tone = review_tone(r, venue)
            info.update(title=r["paper"], recommendation=label, tone=tone)
        except Exception:
            pass
    return info
