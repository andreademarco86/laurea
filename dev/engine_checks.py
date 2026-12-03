#!/usr/bin/env python3
"""Offline logic checks for the examination engine. No PDFs, no network, no assistant sessions.

Run by dev/check.sh. Uses a temporary data folder, so it never touches real examinations.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
tmp = tempfile.mkdtemp(prefix="laurea-check-")
os.environ["DE_DATA"] = tmp
sys.path.insert(0, str(REPO / "engine"))
import server as sv  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        failures.append(name)


# Skill validation (what the app checks before using bundled or taught standards)
problems = sv.validate_skill(sv.standard_files(REPO / "skill"))
check("bundled skill passes the app's validation", not problems, "; ".join(problems))

# Report round trip
fixture = (REPO / "dev" / "fixtures" / "sample-report.md").read_text(encoding="utf-8")
r = sv.parse_report(fixture)
check("sample report parses with five criteria", all(r["criteria"][k]["mark"] is not None for k in "abcde"))
again = sv.parse_report(sv.write_report(r, sv.DEFAULT_SCHEME))
check("report survives a write/parse round trip", again["criteria"] == r["criteria"] and again["summary"] == r["summary"])
check("substantial and minor corrections survive the round trip",
      len(r["substantial"]) == 1 and again["substantial"] == r["substantial"] and again["corrections"] == r["corrections"])
none = sv.parse_report(sv.write_report({**r, "substantial": []}, sv.DEFAULT_SCHEME))
check("no substantial corrections are written as 'None required.'", none["substantial"] == [] and len(none["corrections"]) == 5)

# Marking weights
custom = {"a": 10, "b": 15, "c": 30, "d": 25, "e": 5, "viva": 15}
check("valid custom scheme accepted", sv.valid_scheme(custom))
check("scheme not totalling 100 rejected", not sv.valid_scheme({**custom, "viva": 20}))
out = sv.write_report(r, custom)
check("custom scheme written into the report", "**62 / 85**" in out and "/ 15" in out)

# Standards are read from the app; only taught changes live in the data folder, and a new build clears them
sv.install_examiner()
check("untaught standards are read from the app, not copied",
      sv.current_standards() == sv.BUNDLED and not sv.STANDARDS.exists() and not (sv.SKILL / "scripts").exists())
before = sv.standard_files(sv.current_standards())
sv.save_standards(sv.STANDARDS, before, {**before, "references/house-preferences.md": "# House preferences\n\n- taught\n"},
                  "Taught rule", sv.standards_revision() or sv.BUNDLED_REVISION)
sv.write_json(sv.SKILL_CHAT, {"messages": [{"role": "user", "text": "old"}]})
check("a taught change is used and can be undone", sv.current_standards() == sv.CURRENT_STANDARDS
      and [e["message"] for e in sv.skill_history()] == ["Taught rule"])
sv.undo_standards(sv.skill_history()[0]["revision"])
check("undoing restores the app's standards", sv.standard_files(sv.current_standards()) == before)
sv.install_examiner()
check("the same build keeps teaching", sv.STANDARDS.exists() and sv.SKILL_CHAT.exists())
(sv.SKILL / "bundle-stamp").write_text("an older build")
sv.install_examiner()
check("a new build clears taught standards, history and chat",
      sv.current_standards() == sv.BUNDLED and not sv.skill_history() and not sv.SKILL_CHAT.exists())

# House rules by kind of work
house = (Path(sv.BUNDLED) / "references" / "house-preferences.md").read_text()
check("the app's house rules have a section for all work and for each kind of work",
      all(f"## {h}" in house for h in ["All work", *sv.HOUSE_SECTIONS.values()]) and sv.house_rules(house, "coursework") == "")
taught_house = house.replace("## All work\n\n- (none yet)", "## All work\n\n- Use British spelling.").replace(
    "## Coursework\n\nMarking students' coursework against an assignment's rubric.\n\n- (none yet)",
    "## Coursework\n\nMarking students' coursework against an assignment's rubric.\n\n- Do not mark down for code style.")
check("each kind of work reads the rules for all work and for itself only",
      sv.house_rules(taught_house, "coursework") == "- Use British spelling.\n- Do not mark down for code style."
      and sv.house_rules(taught_house, "papers") == "- Use British spelling.", sv.house_rules(taught_house, "coursework"))
broken = {**sv.standard_files(sv.BUNDLED)}
broken["workflows/coursework.md"] = broken["workflows/coursework.md"].replace("marks.json", "grades.json")
check("teaching may change a workflow, but not the file Laurea reads back",
      any("marks.json" in p for p in sv.validate_skill(broken)) and not sv.validate_skill(sv.standard_files(sv.BUNDLED)))
check("every workflow is told about its house rules",
      all("house-preferences.md" in (Path(sv.BUNDLED) / f).read_text()
          for f in ("SKILL.md", "paper/SKILL.md", "workflows/corrections.md", "workflows/supervision.md"))
      and "house-rules.md" in (Path(sv.BUNDLED) / "workflows" / "coursework.md").read_text())
before = sv.standard_files(sv.current_standards())
sv.save_standards(sv.STANDARDS, before, {**before, "references/house-preferences.md": taught_house}, "Coursework rule",
                  sv.standards_revision() or sv.BUNDLED_REVISION, scope="coursework")
check("a taught change records the kind of work it was for", sv.skill_history()[0].get("scope") == "coursework")
sv.undo_standards(sv.skill_history()[0]["revision"])

# Grading scales
check("both grading presets are valid", all(sv.valid_grading_scale(g) for g in sv.GRADING_PRESETS))
um = next(g for g in sv.GRADING_PRESETS if g["name"] == "University of Malta")
text = sv.describe_grading_scale(um)
check("the University of Malta scale is described with its ranges", "B 70-79%" in text and "F 0-44%" in text, text[:120])
bad = {"name": "x", "bands": [{"grade": "A", "min": 50, "meaning": ""}, {"grade": "B", "min": 60, "meaning": ""}, {"grade": "C", "min": 0, "meaning": ""}]}
check("a scale with rising bounds is rejected", not sv.valid_grading_scale(bad))
check("a scale that does not reach 0% is rejected",
      not sv.valid_grading_scale({"name": "x", "bands": [{"grade": "A", "min": 50}, {"grade": "B", "min": 10}]}))

# Calibration: three agreeing examiner adjustments learn an offset; accepted offsets count at half weight
today = sv.dt.date.today().isoformat()


def entry(i, raw_c, final_c, proposed_c=None):
    base = {k: 10 for k in "abde"}
    return {"exam_id": f"x{i}", "level": "msc", "include": True, "date": today, "maxima": sv.DEFAULT_SCHEME,
            "raw": {**base, "c": raw_c}, "proposed": {**base, "c": proposed_c if proposed_c is not None else raw_c},
            "final": {**base, "c": final_c}}


two = [entry(i, 15, 18) for i in range(2)]
three = two + [entry(2, 15, 18)]
check("two agreeing examinations do not yet learn an offset", sv.compute_offsets(two)["offsets"]["c"] == 0)
learned = sv.compute_offsets(three)["offsets"]["c"]
check("three agreeing examinations learn a positive offset", learned > 0, str(learned))
accepted = three + [entry(3, 15, 17, proposed_c=17)]
c = sv.compute_offsets(accepted)
check("accepted offsets shape the size but don't count as independent examples",
      c["support"]["c"]["examples"] == 3 and c["offsets"]["c"] > 0)
down = [entry(10 + i, 15, 12) for i in range(3)]
up_echo = [entry(20 + i, 15, 17, proposed_c=17) for i in range(3)]
trend = sv.compute_offsets(down + up_echo)["offsets"]["c"]
check("accepted offsets in the old direction cannot cancel a new trend", trend < 0, str(trend))
inherited_only = [entry(i, 15, 17, proposed_c=17) for i in range(3)]
check("three untouched inherited proposals do not qualify an offset", sv.compute_offsets(inherited_only)["offsets"]["c"] == 0)

# Evidence quotes: a report point logged with a quote gets that quote for PDF highlighting
d = sv.EXAMS / "20260101-000000-Sample"
work = d / "Sample_examiner_work"
work.mkdir(parents=True)
(d / "Sample.pdf").write_bytes(b"%PDF-1.4\n")
sv.write_json(d / "status.json", {"state": "done", "pdf": "Sample.pdf", "level": "msc"})
(work / "meta.json").write_text(json.dumps({"page_labels": [str(i) for i in range(1, 80)]}))
report = sv.parse_report(fixture)
logged = report["criteria"]["c"]["weaknesses"][0]
(work / "evidence.md").write_text(f"[c] §4.1 p. 31 (-) {logged} | Quote: the exact words on the page\n", encoding="utf-8")
quotes = sv.evidence_quotes(d, report, work / "meta.json")
check("a logged report point carries its quote", list(quotes.values()) == ["the exact words on the page"], str(quotes))
edited = sv.parse_report(fixture.replace(logged, logged + " Reworded."))
check("a reworded point no longer claims the quote", not sv.evidence_quotes(d, edited, work / "meta.json"))

# Panel record: three readers with overall grades, and a ruling on a disputed criterion
sv.write_json(work / "panel.json", {
    "examiners": {r: {"a": 7, "b": 14, "c": 18, "d": 15 + i, "e": 7} for i, r in enumerate(sv.PANEL_ROLES)},
    "overall": {"methods": "B", "field": "B", "holistic": "C"}, "chair": {"a": 7, "b": 14, "c": 18, "d": 16, "e": 7},
    "disputes": {"d": {"above": "x", "below": "y", "ruling": "B holds: the baselines are fair."}}, "low_confidence": ["d"],
    "notes": {"methods": "Solid build.", "field": "Well placed.", "holistic": "Claims run ahead of the results."}})
fb = sv.panel_feedback(d, work / "meta.json", sv.DEFAULT_SCHEME)
check("panel record reads all three readers, their overall grades and the ruling",
      fb and set(fb["examiners"]) == set(sv.PANEL_ROLES) and fb["overall"]["holistic"] == "C"
      and fb["decisions"].get("d", "").startswith("B holds") and fb["notes"].get("holistic"), str(fb)[:200])

# Gemini: stream events become progress items, and runs are locked down
g = sv.GeminiStream()
events = [{"type": "init", "model": "gemini-2.5-pro"}, {"type": "message", "role": "user", "content": "x"},
          {"type": "message", "role": "assistant", "content": "Reading ", "delta": True},
          {"type": "message", "role": "assistant", "content": "the thesis.", "delta": True},
          {"type": "tool_use", "tool_name": "write_file", "tool_id": "1", "parameters": {"file_path": "/w/evidence.md"}},
          {"type": "tool_result", "tool_id": "1", "status": "error", "error": {"type": "x", "message": "denied"}},
          {"type": "message", "role": "assistant", "content": "Done.", "delta": True},
          {"type": "result", "status": "success", "stats": {"duration_ms": 5}}]
items = [i for e in events for i in g(e)]
kinds = [i["kind"] for i in items]
check("Gemini stream: text is gathered, tools map to Laurea's names, the result closes the run",
      kinds == ["info", "text", "tool", "warn", "text", "result"] and items[1]["text"] == "Reading the thesis."
      and items[2]["tool"] == "Write" and sv.phase_of(items[2]) == "chair" and items[-1]["text"] is None, str(items)[:200])
failed = sv.GeminiStream()({"type": "result", "status": "error", "error": {"message": "Quota exceeded"}})
check("Gemini stream: a failed result is reported as an error", failed[-1]["is_error"] and failed[-1]["text"] == "Quota exceeded")
skill = Path(tmp) / "run-skill"
(skill / "scripts").mkdir(parents=True)
(skill / "scripts" / "check_report.py").write_text("")
(skill / "scripts" / "render_report.sh").write_text("")
cmd = sv.report_command("gemini", "/x/gemini", d, "PROMPT", skill, selection=("gemini-2.5-pro", "medium"))
run_home = Path(cmd[1].split("=", 1)[1])
settings_file = run_home / ".gemini" / "settings.json"
core = json.loads(settings_file.read_text())["tools"]["core"]
gsettings = json.loads(settings_file.read_text())
check("Gemini runs allow only file tools and Laurea's scripts, with no web tools, extensions or telemetry",
      f"run_shell_command(python3 {skill}/scripts/check_report.py)" in core
      and f"run_shell_command(bash {skill}/scripts/render_report.sh)" in core
      and not any("web" in t for t in core) and "-e" in cmd and cmd[cmd.index("-e") + 1] == "none"
      and gsettings["privacy"]["usageStatisticsEnabled"] is False and gsettings["security"]["toolSandboxing"] is True
      and gsettings["mcpServers"] == {} and cmd[-2:] == ["-p", "PROMPT"])
sv.finish_gemini_run(cmd)
check("a Gemini run's private home is removed afterwards", not run_home.exists())
st = sv.provider_status("gemini")
check("Gemini status without the CLI or a sign-in", st["installed"] in (True, False) and st["signed_in"] is False)

# Export: the Word report comes last, signed and with the viva mark
(d / "Sample_examiner_report.md").write_text(fixture, encoding="utf-8")
_, problem = sv.export_word(d)
check("export waits for the viva mark", problem and "viva" in problem)
(d / "Sample_examiner_report.md").write_text(sv.write_report({**sv.parse_report(fixture), "viva": 8}, sv.DEFAULT_SCHEME), encoding="utf-8")
sv.SIGNATURE.unlink(missing_ok=True)
_, problem = sv.export_word(d)
check("export needs the examiner's signature", problem and "signature" in problem)
import struct, zlib
def tiny_png():
    raw = b"\x00\xff\xff\xff"
    chunk = lambda t, data: struct.pack(">I", len(data)) + t + data + struct.pack(">I", zlib.crc32(t + data) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
sv.SIGNATURE.parent.mkdir(parents=True, exist_ok=True)
sv.SIGNATURE.write_bytes(tiny_png())
path, problem = sv.export_word(d)
import zipfile
docx = zipfile.ZipFile(path) if path else None
check("the exported Word report is signed and includes the final mark",
      docx is not None and any(n.startswith("word/media/") for n in docx.namelist())
      and "/ 100" in docx.read("word/document.xml").decode(), str(problem))
sv.check_report(d)
check("saving or a new run removes an earlier Word report", not (d / "Sample_examiner_report.docx").exists())

# Guessed page numbers: a table row or contents entry that breaks the sequence is repaired
guessed = ["i", "ii", "iii", "36", "72", "105", "194", "viii", "1", "2", "3"] + [str(n) for n in range(4, 76)] + ["2", "4", "78", "79"]
fixed = sv.repair_labels(guessed)
check("guessed page numbers that break the sequence are repaired",
      fixed[3:7] == ["iv", "v", "vi", "vii"] and fixed[-4:-2] == ["76", "77"] and sv.repair_labels(["1", "2", "3"]) == ["1", "2", "3"])

# Paper reviews: venues, the review's round trip, its checker, the copy-ready form, calibration and export
venues = sv.load_venues()
problems = [p for v in venues for p in sv.venue_problems(v)]
check("every bundled venue is valid, with shared forms resolved", len(venues) >= 20 and not problems, "; ".join(problems[:3]))
check("venue ids are unique", len({v["id"] for v in venues}) == len(venues))
check("the venue list has conferences, journals and general entries",
      {"neurips", "icml", "arr", "tmlr", "ieee-tpami", "generic-conference", "generic-journal"} <= {v["id"] for v in venues})
check("a venue with an option off its own scale is rejected",
      sv.venue_problems({**venues[0], "recommendation": {"name": "x", "options": [{"value": "1", "label": "a", "tone": "maybe"}]}}))
neurips = sv.venue_by_id("neurips")
review = {"paper": "Robust Widgets", "venue": "NeurIPS", "recommendation": "4", "confidence": "3",
          "summary": "One.\n\nTwo.\n\nThree.", "scores": {"quality": "3", "clarity": "2", "significance": "3", "originality": "3"},
          "strengths": ["The ablation isolates the module (§4.3, Table 2)."], "weaknesses": ["No variance over seeds (§5.1, Table 4)."],
          "questions": ["Does the gain hold across seeds? (W1)"],
          "changes": {"major": ["§5.1: single seed → Report mean and standard deviation over five seeds. (W1)"], "moderate": [],
                      "minor": ["p. 3: typo in Eq. 2 → Fix it."]},
          "limitations": "", "ethics": "", "confidential": "The PDF contains hidden text on p. 2.",
          "submission": ["The main text runs to about 9.4 pages against a limit of 9: move the proof in §4.2 to the appendix."]}
md = sv.write_review(review, neurips)
check("a review survives a write/parse round trip", sv.parse_review(md, neurips) == {**review, "previous": []})
check("an empty tier is written as 'None required.'", "### Moderate\n\nNone required." in md)
tmlr = sv.venue_by_id("tmlr")
check("a worded scale shows its label, not its internal value",
      "| **Recommendation** | Minor revision |" in sv.write_review({**review, "recommendation": "minor", "scores": {}, "confidence": ""}, sv.venue_by_id("pattern-recognition")))
revised = {**review, "previous": ["(R1 W1) Addressed: seeds are now reported (§5.1, Table 4).", "(R1 W2) Not addressed: still one survey."]}
rmd = sv.write_review(revised, neurips)
check("a revised version's review answers the previous review after the summary, with sections renumbered",
      "## 2. Response to the previous review" in rmd and "## 3. Scores" in rmd and "## 10. Confidential" in rmd
      and "## 11. Before you submit" in rmd and sv.parse_review(rmd, neurips) == revised)
empty_desk = sv.write_review({**review, "submission": []}, neurips)
check("a review with nothing to fix before submission says so, and reads back as an empty list",
      "## 10. Before you submit\n\nNothing found to fix before submission." in empty_desk
      and sv.parse_review(empty_desk, neurips)["submission"] == [])
base = sv.EXAMS / "20261128-090000-Widgets"
base.mkdir(parents=True)
sv.write_json(base / "status.json", {"state": "done", "pdf": "Widgets.pdf", "kind": "review", "venue": "neurips"})
sv.write_json(base / "venue.json", neurips)
(base / "Widgets_paper_review.md").write_text(md, encoding="utf-8")
(base / "Widgets_review_work").mkdir()
(base / "Widgets_review_work" / "pages.txt").write_text("===== [PDF p.1 | printed p.1] =====\nWe test one survey. The gain is large.\n", encoding="utf-8")
second = sv.EXAMS / "20261128-100000-Widgets_v2"
(second / "Widgets_v2_review_work").mkdir(parents=True)
sv.write_json(second / "status.json", {"state": "new", "pdf": "Widgets_v2.pdf", "kind": "review", "series": base.name,
                                       "round": 2, "previous": base.name, "venue": "neurips"})
(second / "Widgets_v2_review_work" / "pages.txt").write_text("===== [PDF p.1 | printed p.1] =====\nWe test two surveys. The gain is large.\n", encoding="utf-8")
(second / "response.md").write_text("We added a second survey.", encoding="utf-8")
note = sv.prepare_resubmission(second, second / "Widgets_v2_review_work")
prev = second / "Widgets_v2_review_work" / "previous"
check("a revised version gets the earlier review, the change map and the optional response",
      (prev / "round-1-review.md").is_file() and "Rewritten" in (prev / "version-changes.md").read_text()
      and (prev / "response.txt").read_text() == "We added a second survey." and "round 2" in note and "response.txt" in note, note[:200])
(second / "response.md").unlink()
note = sv.prepare_resubmission(second, second / "Widgets_v2_review_work")
check("without a response letter, the run checks each earlier point itself", "no response letter" in note.lower() and not (prev / "response.txt").exists())
check("rounds of the same paper form one series", [p.name for p in sv.series_rounds(second)] == [base.name, second.name]
      and [p.name for p in sv.earlier_rounds(second)] == [base.name])
import shutil as _sh
_sh.rmtree(base); _sh.rmtree(second)
check("a venue without scores or confidence writes and parses",
      sv.parse_review(sv.write_review({**review, "recommendation": "leaning-accept", "scores": {}, "confidence": ""}, tmlr), tmlr)["recommendation"] == "leaning-accept")

rd = sv.EXAMS / "20261127-120000-Widgets"
rd.mkdir(parents=True)
(rd / "Widgets.pdf").write_bytes(b"%PDF-1.4\n")
sv.write_json(rd / "status.json", {"state": "done", "pdf": "Widgets.pdf", "kind": "review", "venue": "neurips"})
sv.write_json(rd / "venue.json", neurips)
check("a review's files are named for a review", sv.report_path(rd).name == "Widgets_paper_review.md"
      and sv.work_dir(rd).name == "Widgets_review_work")
sv.report_path(rd).write_text(md, encoding="utf-8")
out = sv.check_review(rd)
check("the review checker runs against the venue's form", "recommendation: 4: Borderline accept" in out["check"], out["check"][-300:])
bad = md.replace("| **Recommendation** | 4: Borderline accept |", "| **Recommendation** | 7: Superb |")
sv.report_path(rd).write_text(bad, encoding="utf-8")
out = sv.check_review(rd)
check("the review checker rejects a recommendation off the venue's scale", not out["check_ok"] and "not an option" in out["check"])
pr = sv.venue_by_id("pattern-recognition")
sv.write_json(rd / "venue.json", pr)
closing = "One.\n\nTwo.\n\nIt is sound. It is useful. It needs work. I recommend major revision."
sv.report_path(rd).write_text(sv.write_review({**review, "recommendation": "minor", "scores": {}, "confidence": "",
                                                "summary": closing}, pr), encoding="utf-8")
out = sv.check_review(rd)
check("the checker flags a summary that recommends another option", "recommends 'Major revision'" in out["check"], out["check"][-300:])
sv.report_path(rd).write_text(sv.write_review({**review, "recommendation": "major", "scores": {}, "confidence": "",
                                                "changes": {**review["changes"], "major": []}}, pr), encoding="utf-8")
out = sv.check_review(rd)
check("the checker flags a major revision without a major change", "a major revision with no major changes" in out["check"], out["check"][-300:])
sv.report_path(rd).write_text(sv.write_review({**review, "recommendation": "major", "scores": {}, "confidence": "",
                                                "changes": {**review["changes"], "major": [
                                                    "§5: run a matched-rate sweep, or narrow the claim to the reported operating point. (W1)"]}}, pr),
                              encoding="utf-8")
out = sv.check_review(rd)
check("the checker flags a major change that narrowing would settle", "offers narrowing the claim" in out["check"], out["check"][-300:])
heavy = {**review, "recommendation": "minor", "scores": {}, "confidence": "",
         "summary": "One.\n\nTwo.\n\nIt is sound. It is useful. Comparable sensitivity requires a result at a matched candidate rate. I recommend minor revision.",
         "changes": {**review["changes"], "major": [],
                     "moderate": ["§5: Run a threshold sweep at the reference candidate rate. (W1)",
                                  "§6: Run the sweep at a matched rate, or narrow the claim to the reported operating point. (W1)"]
                                 + [f"§{i}: Clarify point {i}. (W1)" for i in range(5)]}}
sv.report_path(rd).write_text(sv.write_review(heavy, pr), encoding="utf-8")
out = sv.check_review(rd)
check("for a minor revision, the checker flags a required experiment, too many moderate changes and a summary that asks for new results",
      out["check"].count("requires no new experiments") == 1 and "7 moderate changes for a journal" in out["check"]
      and "seems to require new results" in out["check"], out["check"][-600:])
many = {**review, "changes": {**review["changes"], "major": [f"§5: run experiment {i} → report it. (W1)" for i in range(3)]
                                                  + ["§6: add a user study with astronomers. (W1)"]}}
sv.write_json(rd / "venue.json", neurips)
sv.report_path(rd).write_text(sv.write_review(many, neurips), encoding="utf-8")
out = sv.check_review(rd)
check("the checker flags major changes out of proportion for a conference",
      "4 major changes for a conference" in out["check"] and "out of proportion" in out["check"], out["check"][-300:])
sv.write_json(rd / "status.json", {**sv.status(rd), "round": 2, "previous": "x"})
sv.report_path(rd).write_text(md, encoding="utf-8")
out = sv.check_review(rd)
check("a revised version's review must answer the previous review", not out["check_ok"] and "revised version" in out["check"])
sv.write_json(rd / "status.json", {k: v for k, v in sv.status(rd).items() if k not in ("round", "previous")})
sv.report_path(rd).write_text(md, encoding="utf-8")
info = sv.exam_summary(rd)
check("the sidebar lists a review with its venue and recommendation",
      info["kind"] == "review" and info["venue"] == "NeurIPS" and info["recommendation"] == "Borderline accept" and info["tone"] == "borderline")
check("review phases are the review's own", [k for k, _ in sv.phases_for(rd)][-1] == "verify"
      and "Three reviewers read the paper" in dict(sv.phases_for(rd)).values())

sv.snapshot_review_proposal(rd)
first = sv.record_paper_calibration(rd, {**review, "recommendation": "5"})
entry = sv.read_json(sv.PAPER_HISTORY, [])[0]
check("a changed recommendation is recorded as steps and a share of the scale",
      entry["steps"] == 1 and abs(entry["delta"] - 0.2) < 1e-9 and first["n"] == 1 and not first["ready"])
history = [{"exam_id": f"x{i}", "date": sv.dt.date.today().isoformat(), "delta": 0.2} for i in range(2)]
check("two reviews moved the same way do not yet learn a tendency", not sv.compute_paper_offset(history)["ready"])
history.append({"exam_id": "x2", "date": sv.dt.date.today().isoformat(), "delta": 0.4})
learned = sv.compute_paper_offset(history)
check("three reviews moved the same way learn a favourable tendency", learned["ready"] and learned["shift"] > 0, str(learned))
check("the run's calibration notes describe the tendency", "more favourable" in sv.paper_calibration_text(history))
sv.forget_paper_calibration(rd.name)
check("deleting a review removes it from paper calibration", sv.read_json(sv.PAPER_HISTORY, []) == [])

path, problem = sv.export_review(rd)
check("a review exports to Word without a signature or viva", path is not None and path.name == "Widgets_paper_review.docx", str(problem))
header = "| **Institution** | |\n| **Examiner** | [Examiner name] |\n"
check("a report header left empty or as a placeholder gets the examiner's name and institution from Settings",
      sv.fill_identity(header, {"examiner_name": "Dr A", "institution": "UM"}) == "| **Institution** | UM |\n| **Examiner** | Dr A |\n"
      and sv.fill_identity("| **Examiner** | Prof B |\n", {"examiner_name": "Dr A"}) == "| **Examiner** | Prof B |\n")
loose = Path(tmp) / "loose.md"
loose.write_text("## Strengths\n\n1. One.\n\n2. Two.\n\n3. Three.\n\n## Weaknesses\n\n1. Four.\n\n2. Five.\n", encoding="utf-8")
subprocess.run([sys.executable, str(REPO / "skill" / "scripts" / "md_to_docx.py"), str(loose), str(loose.with_suffix(".docx"))],
               check=True, capture_output=True)
with zipfile.ZipFile(loose.with_suffix(".docx")) as z:
    ids = re.findall(r'<w:numId w:val="(\d+)"/>', z.read("word/document.xml").decode())
check("a numbered list with blank lines between items stays one list in Word, and the next list restarts",
      len(ids) == 5 and len(set(ids[:3])) == 1 and len(set(ids[3:])) == 1 and ids[0] != ids[3], str(ids))
skill = Path(tmp) / "review-skill"
sv.prepare_exam_skill(skill, rd)
check("a review run gets the paper workflow, its template and no examiner identity",
      (skill / "paper" / "SKILL.md").is_file() and (skill / "paper" / "templates" / "paper-review.md").is_file()
      and not (skill / "config.json").exists() and "papers" in (skill / "references" / "calibration-notes.md").read_text())
prompt = sv.build_review_prompt("Review it.", skill)
check("the review prompt points at the paper workflow and the venue form",
      "paper/SKILL.md" in prompt and "venue.json" in prompt and "identify the authors" in prompt)


# ---- corrections checks and supervision feedback
spec_c, spec_s = sv.DOC_SPECS["corrections"], sv.DOC_SPECS["supervision"]
exam = sv.EXAMS / "20261201-090000-Thesis"
exam.mkdir(parents=True)
sv.write_json(exam / "status.json", {"state": "done", "pdf": "Thesis.pdf", "level": "msc"})
(exam / "Thesis_examiner_report.md").write_text(fixture, encoding="utf-8")
corr = sv.EXAMS / "20261201-100000-Thesis_corrected"
corr.mkdir(parents=True)
sv.write_json(corr / "status.json", {"state": "new", "pdf": "Thesis_corrected.pdf", "kind": "corrections",
                                     "series": exam.name, "round": 2, "previous": exam.name, "level": "msc"})
check("a corrected dissertation joins its examination's series, and finds the examination it is checked against",
      [p.name for p in sv.series_rounds(corr)] == [exam.name, corr.name] and sv.original_examination(corr) == exam
      and sv.report_path(corr).name == "Thesis_corrected_corrections_report.md"
      and sv.work_dir(corr).name == "Thesis_corrected_corrections_work")
doc = {"doc_title": "MSc Dissertation - Corrections Report",
       "header": {"student": "Sample Student", "title": "A Title", "degree": "MSc", "institution": "UM",
                  "examiner": "Dr A", "outcome": "Corrections accepted"},
       "sections": {"summary": {"text": ("The corrected version reports the spread over five splits and fixes the typos. "
                                        "Every correction has been made, so I accept the corrections. " * 4).strip()},
                    "substantial": {"items": ["(S1) Done: report the spread over splits. Table 5.2 now gives the mean and "
                                              "spread over five splits (§5.3, p. 52)."]},
                    "minor": {"items": [f"(C{i}) Done: a typo. Corrected (p. {40 + i})." for i in range(1, 6)]},
                    "new": {"items": []}, "further": {"items": []}},
       "date": ""}
md = sv.write_doc(doc, spec_c)
check("a corrections report survives a write/parse round trip, with empty lists as 'None required.' and a declaration",
      sv.parse_doc(md, spec_c) == doc and "## 4. New issues\n\nNone required." in md and "Signature:" in md, md[:300])
sv.report_path(corr).write_text(md, encoding="utf-8")
out = sv.check_doc(corr)
check("the checker accepts a corrections report that checks every required correction", out["check_ok"], out["check"][-400:])
missing = {**doc, "sections": {**doc["sections"], "minor": {"items": doc["sections"]["minor"]["items"][:4]}}}
sv.report_path(corr).write_text(sv.write_doc(missing, spec_c), encoding="utf-8")
out = sv.check_doc(corr)
check("the checker flags a required correction left unchecked", not out["check_ok"] and "C5" in out["check"], out["check"][-300:])
undone = {**doc, "sections": {**doc["sections"], "substantial": {"items": ["(S1) Partly done: the spread is given for "
                                                                           "one table only (p. 52)."]}}}
sv.report_path(corr).write_text(sv.write_doc(undone, spec_c), encoding="utf-8")
out = sv.check_doc(corr)
check("the checker refuses to accept corrections while a substantial one is not done",
      not out["check_ok"] and "not done" in out["check"], out["check"][-300:])
corr_work = sv.work_dir(corr)
corr_work.mkdir()
(sv.work_dir(exam)).mkdir()
(sv.work_dir(exam) / "pages.txt").write_text("===== [PDF p.1 | printed p.1] =====\nOld text here.\n", encoding="utf-8")
(corr_work / "pages.txt").write_text("===== [PDF p.1 | printed p.1] =====\nNew text here, with the spread.\n", encoding="utf-8")
(corr / "response.md").write_text("I added the spread to Table 5.2.", encoding="utf-8")
instructions = sv.prepare_versions(corr, corr_work)
check("a corrections run gets the examiner's report, the changes and the candidate's list, and is told not to re-mark",
      (corr_work / "previous" / "examiner-report.md").is_file() and (corr_work / "previous" / "version-changes.md").is_file()
      and (corr_work / "previous" / "candidate-corrections.txt").is_file() and "do not re-mark" in instructions, instructions[:200])
info = sv.doc_summary_info(corr, {"id": corr.name})
check("a corrections check shows its student and outcome in the sidebar",
      info["kind"] == "corrections" and info["student"] == "Sample Student" and info["round"] == 2, str(info))
signature = sv.SIGNATURE.read_bytes() if sv.SIGNATURE.is_file() else None
sv.SIGNATURE.unlink(missing_ok=True)
path, problem = sv.export_document(corr)
check("a corrections report is signed, so export asks for the signature first", path is None and "signature" in problem, str(problem))
if signature is not None:
    sv.SIGNATURE.write_bytes(signature)
    path, problem = sv.export_document(corr)
    check("with a signature, a corrections report exports to Word and is dated", path is not None
          and sv.parse_doc(sv.report_path(corr).read_text(encoding="utf-8"), spec_c)["date"] != "", str(problem))

draft = sv.EXAMS / "20261201-110000-Chapter3"
draft.mkdir(parents=True)
sv.write_json(draft / "status.json", {"state": "new", "pdf": "Chapter3.pdf", "kind": "supervision", "level": "msc",
                                      "draft_type": "chapter"})
feedback = {"doc_title": "Feedback on your draft",
            "header": {"student": "Sample Student", "draft": "Chapter 3: Method", "degree": "MSc", "version": "Draft 1",
                       "supervisor": "Dr A"},
            "sections": {"overview": {"text": ("Your method chapter is clear and well organised, and you explain the "
                                              "pipeline in a way a reader can follow. " * 6).strip()},
                         "progress": {"text": ""},
                         "priorities": {"items": ["Justify the choice of model against two alternatives (§3.2, p. 14).",
                                                  "Describe how you split the data (§3.3, p. 16).",
                                                  "Add the training settings to a table (§3.4, p. 18)."]},
                         "comments": {"items": ["§3.1: the aims are clear."]},
                         "edits": {"items": ["p. 12: a typo in the first line."]},
                         "questions": {"items": ["Why this dataset?", "What would you do with more time?"]}},
            "date": ""}
md = sv.write_doc(feedback, spec_s)
check("supervision feedback leaves out 'Since the last draft' on a first draft, and survives a round trip",
      "Since the last draft" not in md and "## 2. Priorities for the next draft" in md
      and sv.parse_doc(md, spec_s) == feedback, md[:400])
sv.report_path(draft).write_text(md, encoding="utf-8")
out = sv.check_doc(draft)
check("the checker accepts plain supervision feedback", out["check_ok"] and "WARNING" not in out["check"], out["check"][-400:])
leaky = {**feedback, "sections": {**feedback["sections"], "overview": {"text": feedback["sections"]["overview"]["text"]
                                                                       + " As it stands this is a B grade."}}}
sv.report_path(draft).write_text(sv.write_doc(leaky, spec_s), encoding="utf-8")
check("the checker warns when feedback gives the student a grade", "mark or grade" in sv.check_doc(draft)["check"])
nxt = sv.EXAMS / "20261208-110000-Chapter3_v2"
nxt.mkdir(parents=True)
sv.write_json(nxt / "status.json", {"state": "new", "pdf": "Chapter3_v2.pdf", "kind": "supervision", "level": "msc",
                                    "series": draft.name, "round": 2, "previous": draft.name})
sv.report_path(nxt).write_text(md, encoding="utf-8")
out = sv.check_doc(nxt)
check("a later draft's feedback must say what changed since the last draft",
      not out["check_ok"] and "Since the last draft" in out["check"], out["check"][-300:])
path, problem = sv.export_document(draft)
check("supervision feedback exports to Word without a signature", path is not None and path.suffix == ".docx", str(problem))
skill = Path(tmp) / "doc-skill"
sv.prepare_exam_skill(skill, draft)
check("a document run gets its workflow and template, the examiner's name and no calibration offsets",
      (skill / "workflows" / "supervision.md").is_file() and (skill / "templates" / "supervision-feedback.md").is_file()
      and (skill / "templates" / "corrections-report.md").is_file()
      and "Not used" in (skill / "references" / "calibration-notes.md").read_text())
prompt = sv.build_doc_prompt("supervision", "Give feedback.", skill)
check("the feedback prompt points at its workflow and keeps grades out of the feedback",
      "workflows/supervision.md" in prompt and "never give a mark, grade" in prompt and "check_doc.py --kind supervision" in prompt)
check("the phases follow the kind of document",
      sv.phases_for(corr) == sv.CORRECTIONS_PHASES and sv.phases_for(draft) == sv.SUPERVISION_PHASES)

# ---- reference checks (the extraction only: the database lookups need the network)
refs_dir = Path(tmp) / "refs"
refs_dir.mkdir()
(refs_dir / "pages.txt").write_text(
    "===== [PDF p.1 | printed p.i] =====\nContents\nReferences .......... 40\n"
    "===== [PDF p.40 | printed p.40] =====\nReferences\n"
    "[1] K. He, X. Zhang, S. Ren and J. Sun, \"Deep residual learning for image recognition,\" in Proc. CVPR, 2016,\n"
    "pp. 770-778, doi: 10.1109/CVPR.2016.90.\n"
    "[2] A. Vaswani et al., \"Attention is all you need,\" arXiv:1706.03762, 2017.\n"
    "[3] PyTorch, https://github.com/pytorch/pytorch, accessed 2024.\n"
    "===== [PDF p.41 | printed p.41] =====\nAppendix A\nThe questionnaire, 2024 edition, 2023 draft, 2022 pilot.\n",
    encoding="utf-8")
subprocess.run([sys.executable, str(REPO / "skill" / "scripts" / "extract_refs.py"), str(refs_dir)], check=True, capture_output=True)
found = json.loads((refs_dir / "references.json").read_text())
check("the bibliography is found after a contents line, split by number, and stops at the appendix",
      len(found) == 3 and found[0]["doi"] == "10.1109/CVPR.2016.90" and found[0]["title"] == "Deep residual learning for image recognition"
      and found[1]["arxiv"] == "1706.03762" and found[2]["type"] == "software" and "Appendix" not in found[2]["raw"], str(found)[:400])
(refs_dir / "pages.txt").write_text(
    "===== [PDF p.9 | printed p.9] =====\nBibliography\n"
    "Bengio, Y., Courville, A. and Vincent, P. (2013). Representation learning: a review and new perspectives.\n"
    "IEEE Transactions on Pattern Analysis and Machine Intelligence, 35(8), 1798-1828.\n"
    "LeCun, Y., Bengio, Y. and Hinton, G. (2015). Deep learning. Nature, 521, 436-444.\n"
    "Lorimer, D.R., Bailes, M.: A bright millisecond radio burst of extragalactic origin. Science 318, 777 (2007)\n",
    encoding="utf-8")
subprocess.run([sys.executable, str(REPO / "skill" / "scripts" / "extract_refs.py"), str(refs_dir)], check=True, capture_output=True)
found = json.loads((refs_dir / "references.json").read_text())
check("author-year references are split by author and keep their titles",
      len(found) == 3 and found[0]["title"].startswith("Representation learning") and found[0]["year"] == 2013
      and found[2]["title"] == "A bright millisecond radio burst of extragalactic origin", str(found)[:400])
empty = sv.EXAMS / "20261201-120000-NoRefs"
empty.mkdir(parents=True)
sv.write_json(empty / "status.json", {"state": "running", "pdf": "NoRefs.pdf"})
(Path(tmp) / "norefs").mkdir()
(Path(tmp) / "norefs" / "pages.txt").write_text("===== [PDF p.1 | printed p.1] =====\nNo bibliography here.\n", encoding="utf-8")
sv.check_references(empty, Path(tmp) / "norefs", lambda p: None)
check("without a reference list, the check says so and sends nothing",
      "No reference list" in (Path(tmp) / "norefs" / "refcheck.md").read_text())
check("dissertation, paper and draft prompts tell the run that the references were checked",
      all("refcheck.md" in t for t in (sv.build_exam_prompt("x", skill), sv.build_review_prompt("x", skill),
                                        sv.build_doc_prompt("supervision", "x", skill))))

# ---- related work: only checked topic searches leave the Mac; the results are merged, marked and listed
opening = ("Neuromorphic Dedispersion for Fast Radio Burst Detection. We present a spiking neural network that "
           "dedisperses filterbank data on the Northern Cross telescope at 16 MHz bandwidth.")
cleaned = sv.clean_queries(["spiking neural network dedispersion", "\"fast radio burst\" real-time search",
                            "Neuromorphic Dedispersion for Fast Radio Burst Detection",  # the title
                            "a spiking neural network that dedisperses filterbank data on the",  # copied wording
                            "pulsar search 2026123", "x", "FPGA dedispersion pipeline", "spiking neural network dedispersion"],
                           opening, "Neuromorphic Dedispersion for Fast Radio Burst Detection", 8)
check("only short topic searches pass: no title, copied wording, long numbers, quotes or repeats",
      cleaned == ["spiking neural network dedispersion", "fast radio burst real-time search", "FPGA dedispersion pipeline"],
      str(cleaned))
check("every run prompt tells the reviewers about related.md",
      all("related.md" in t for t in (sv.build_exam_prompt("x", skill), sv.build_review_prompt("x", skill),
                                       sv.build_doc_prompt("supervision", "x", skill))))
sys.path.insert(0, str(Path(sv.BUNDLED) / "scripts"))
import search_literature as sl  # noqa: E402
OPENALEX = json.dumps({"results": [
    {"display_name": "Neuromorphic Dedispersion for Fast Radio Burst Detection", "publication_year": 2026, "doi": None,
     "authorships": [], "cited_by_count": 0, "type": "preprint"},  # the document itself, as a preprint
    {"display_name": "Real-time dedispersion on FPGAs", "publication_year": 2021, "doi": "https://doi.org/10.1/fpga",
     "authorships": [{"author": {"display_name": "Ana Vella"}}, {"author": {"display_name": "Ben Borg"}}],
     "primary_location": {"source": {"display_name": "JATIS"}}, "cited_by_count": 40,
     "abstract_inverted_index": {"We": [0], "dedisperse": [1], "on": [2], "FPGAs.": [3]}, "type": "article"},
    {"display_name": "Heimdall: GPU transient search", "publication_year": 2012, "doi": "https://doi.org/10.1/heimdall",
     "authorships": [], "cited_by_count": 300, "type": "article"}]})
ARXIV = ('<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom"><entry>'
         '<id>http://arxiv.org/abs/2401.00001v2</id><title>Spiking networks for radio transients</title>'
         '<published>2024-01-02T00:00:00Z</published><summary>A spiking  approach.</summary>'
         '<author><name>Cara Grech</name></author></entry></feed>')
sent = []
real_fetch = sl.fetch
sl.fetch = lambda url, timeout=20: sent.append(url) or (ARXIV if "arxiv.org" in url else OPENALEX)
lit = Path(tmp) / "lit"
lit.mkdir()
(lit / "references.json").write_text(json.dumps([{"id": "7", "title": "Heimdall: GPU transient search", "raw": "",
                                                   "doi": "10.1/heimdall"}]))
(lit / "q.json").write_text(json.dumps(["spiking neural network dedispersion"]))
sys.argv = ["search_literature.py", str(lit), str(lit / "q.json"), "--title",
            "Neuromorphic Dedispersion for Fast Radio Burst Detection", "--budget", "20"]
sl.main()
sl.fetch = real_fetch
related = (lit / "related.md").read_text()
check("the search sends only the search terms, to OpenAlex and arXiv",
      sent and all("spiking" in u and ("api.openalex.org" in u or "export.arxiv.org" in u) for u in sent)
      and not any("Northern" in u or "Neuromorphic" in u for u in sent), str(sent)[:300])
check("related work lists uncited works with abstracts, marks the cited ones, and leaves out the document itself",
      "R1. Vella and Borg (2021). Real-time dedispersion on FPGAs. JATIS. doi:10.1/fpga" in related
      and "Abstract: We dedisperse on FPGAs." in related and "Spiking networks for radio transients" in related
      and "arXiv:2401.00001" in related and "(reference [7])" in related
      and "Neuromorphic Dedispersion for Fast" not in related, related[:900])
# Requests to the databases are paced per service, cached, retried when asked, and stop when refused.
import scholarly  # noqa: E402
calls = []
class FakeRun:
    def __init__(self, code, body="ok", retry=""):
        self.returncode, self.stdout = 0, f"{body}\n{code} {retry}".encode()
replies = {}
def fake_curl(cmd, capture_output=True, timeout=None):
    url = cmd[-1]
    calls.append((url, time.time()))
    return replies[url].pop(0) if isinstance(replies[url], list) else replies[url]
real_run = scholarly.subprocess.run
scholarly.subprocess.run = fake_curl
scholarly.GAP["slow.example"] = 0.4
replies["https://slow.example/a"] = FakeRun("200", "first")
replies["https://slow.example/b"] = FakeRun("200", "second")
t0 = time.time()
got = [scholarly.fetch("https://slow.example/a"), scholarly.fetch("https://slow.example/b"),
       scholarly.fetch("https://slow.example/a")]
check("requests to one service are spaced by its gap, and a repeated request comes from the cache",
      got == ["first", "second", "first"] and len(calls) == 2 and calls[1][1] - calls[0][1] >= 0.35, str(calls))
replies["https://slow.example/busy"] = [FakeRun("429", "", "1"), FakeRun("200", "after waiting")]
calls.clear()
check("a busy service is asked again after the wait it asks for", scholarly.fetch("https://slow.example/busy") == "after waiting"
      and len(calls) == 2 and calls[1][1] - calls[0][1] >= 0.95, str(calls))
replies["https://refusing.example/x"] = FakeRun("403", "")
replies["https://refusing.example/y"] = FakeRun("403", "")
replies["https://refusing.example/z"] = FakeRun("200", "never asked")
calls.clear()
results = [scholarly.fetch(u) for u in ("https://refusing.example/x", "https://refusing.example/y", "https://refusing.example/z")]
check("a service that refuses twice is left alone for a while", results == [None, None, None] and len(calls) == 2
      and (Path(tmp) / "cache" / "scholarly" / "rest-refusing.example").exists(), str(calls))
scholarly.subprocess.run = real_run
check("arXiv is asked at most once every three seconds", scholarly.GAP["export.arxiv.org"] >= 3)

plans = []
def fake_plan(provider, path, workspace, selection, instruction, data, register, images=()):
    plans.append((selection, data))
    return '{"queries": ["spiking neural network dedispersion", "Neuromorphic Dedispersion for Fast Radio Burst Detection"]}' \
        if len(plans) == 1 else '{"queries": ["Heimdall GPU transient search"]}'
searched = []
real_plan, real_run = sv.references.adaptive_pass, sv.references.run_search
sv.references.adaptive_pass = fake_plan
sv.references.run_search = lambda d, work, queries, title, register: searched.append(queries) or "Found 1"
rw = Path(tmp) / "rw"
rw.mkdir()
(rw / "pages.txt").write_text("===== [PDF p.1 | printed p.1] =====\n" + opening, encoding="utf-8")
(rw / "meta.json").write_text(json.dumps({"title": "Neuromorphic Dedispersion for Fast Radio Burst Detection"}))
(rw / "related.json").write_text("{}")
rd_exam = sv.EXAMS / "related-run"
rd_exam.mkdir()
sv.write_json(rd_exam / "status.json", {"state": "running", "pdf": "x.pdf"})
sv.search_related(rd_exam, rw, "claude", "/bin/true", "sonnet", lambda p: None, "paper")
sv.references.adaptive_pass, sv.references.run_search = real_plan, real_run
check("two rounds of light searches: chosen, checked, then followed up from what was found, starting afresh",
      searched == [["spiking neural network dedispersion"], ["Heimdall GPU transient search"]]
      and all(sel[1] == "low" for sel, _ in plans) and "found" in plans[1][1] and not (rw / "related.json").exists(),
      str(searched))

# ---- desk check: length against the venue's limit, anonymity signals, required statements
import desk_check  # noqa: E402
dk = Path(tmp) / "desk"
dk.mkdir()
body = "".join(f"===== [PDF p.{i} | printed p.{i}] =====\nText of page {i}.\n" for i in range(1, 10))
(dk / "pages.txt").write_text(
    "===== [PDF p.1 | printed p.1] =====\nRobust Widgets\nJane Doe\nUniversity of Somewhere\njane@uni.edu\n"
    "In our previous work we showed this.\n" + body.split("\n", 2)[2]
    + "===== [PDF p.10 | printed p.10] =====\nmore text\nmore text\nmore text\nReferences\n[1] A. B. 2020.\n"
    "Acknowledgements\nCode: https://github.com/janedoe/widgets\n", encoding="utf-8")
venue_file = dk / "venue.json"
venue_file.write_text(json.dumps(sv.venue_by_id("neurips")))
sys.argv = ["desk_check.py", str(dk), "--venue", str(venue_file)]
desk_check.main()
desk = (dk / "desk.md").read_text()
check("the desk check counts the pages before the references against the venue's limit",
      "start on PDF page 10" in desk and "over the limit" in desk and "Limit: 9 content pages" in desk, desk[:600])
check("the desk check finds signs of the authors' identity at a double-anonymous venue",
      "Email addresses on the first page: 1" in desk and "University" in desk and "our previous work" in desk
      and "Acknowledgements" in desk and "github.com/janedoe" in desk, desk)
check("the desk check reports a missing required statement", "NeurIPS Paper Checklist: NOT FOUND" in desk, desk)
venue_file.write_text(json.dumps(sv.venue_by_id("mnras")))
desk_check.main()
journal_desk = (dk / "desk.md").read_text()
check("at a single-anonymous journal the desk check skips anonymity and asks for a data availability statement",
      "may be named" in journal_desk and "Data availability statement: not found" in journal_desk
      and "no page limit" in journal_desk, journal_desk)
check("conference venues carry their verified page limits and required statements",
      sv.venue_by_id("neurips")["submission"]["pages"] == 9 and sv.venue_by_id("arr")["submission"]["required"][0]["name"]
      == "Limitations section" and not any(sv.venue_problems(v) for v in sv.load_venues()))

# ---- the abstracts of the cited works, for checking citation support
import cited_abstracts as ca  # noqa: E402
ab = Path(tmp) / "abstracts"
ab.mkdir()
(ab / "refcheck.json").write_text(json.dumps([
    {"id": "3", "status": "verified", "record": {"title": "Real-time dedispersion on FPGAs", "year": 2021,
                                                  "url": "https://doi.org/10.1/fpga"}},
    {"id": "4", "status": "not found", "record": {"title": "Missing"}},
    {"id": "5", "status": "retracted", "record": {"title": "A retracted study", "year": 2019, "url": "https://openalex.org/W1"}}]))
asked = []
real_ca = ca.fetch
ca.fetch = lambda url, timeout=20: asked.append(url) or json.dumps(
    {"display_name": "x", "abstract_inverted_index": {"We": [0], "dedisperse": [1], "offline.": [2]}})
sys.argv = ["cited_abstracts.py", str(ab)]
ca.main()
ca.fetch = real_ca
abstracts = (ab / "cited-abstracts.md").read_text()
check("cited works' abstracts are fetched by DOI or OpenAlex id, only for references the check verified",
      len(asked) == 2 and "doi:10.1/fpga" in asked[0] and "W1" in asked[1]
      and "[3] Real-time dedispersion on FPGAs (2021)\n    Abstract: We dedisperse offline." in abstracts
      and "[5] A retracted study (2019) - RETRACTED" in abstracts and "Missing" not in abstracts, abstracts[:500])

# ---- linked code and data: looked at on this Mac only when the document links a repository
probed = []
class FakeProbe:
    def __init__(self, cmd, **kw):
        probed.append(cmd)
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
    def wait(self, timeout=None):
        return 0
real_popen = sv.references.subprocess.Popen
sv.references.subprocess.Popen = FakeProbe
rp_work = Path(tmp) / "repos"
rp_work.mkdir()
(rp_work / "pages.txt").write_text("No links here.", encoding="utf-8")
sv.check_repositories(rd_exam, rp_work, lambda p: None)
(rp_work / "pages.txt").write_text("Code at https://github.com/someone/widgets.", encoding="utf-8")
sv.check_repositories(rd_exam, rp_work, lambda p: None)
sv.references.subprocess.Popen = real_popen
check("the repository check runs only when the document links one, and runs the probe on this Mac",
      len(probed) == 1 and probed[0][1].endswith("repo_probe.py") and "--max" in probed[0], str(probed))

# ---- a second opinion from another engine, when one is signed in and second opinions are on
real_bin, real_signed = sv.assistants.provider_binary, sv.assistants.signed_in_to_plan
sv.assistants.provider_binary = lambda p: ("/bin/" + p, "1")
sv.assistants.signed_in_to_plan = lambda p, path: p == "openai"
picked = sv.second_engine("claude")
none_other = sv.second_engine("openai")
sv.write_json(sv.SETTINGS_FILE, {**sv.read_json(sv.SETTINGS_FILE, {}), "second_opinion": False})
switched_off = sv.second_engine("claude")
sv.write_json(sv.SETTINGS_FILE, {**sv.read_json(sv.SETTINGS_FILE, {}), "second_opinion": True})
sv.assistants.provider_binary, sv.assistants.signed_in_to_plan = real_bin, real_signed
check("a second opinion comes from another signed-in engine, never the same one, and can be switched off",
      picked == ("openai", "/bin/openai", None) and none_other is None and switched_off is None, str((picked, none_other)))

# ---- the skills: LLM checklist, ethics, MSc novelty and coverage
domains = (Path(sv.BUNDLED) / "references" / "domains.md").read_text()
diss = (Path(sv.BUNDLED) / "SKILL.md").read_text()
check("the LLM and generative-AI checklist is a primary field", "llm-genai-checklist.md" in domains
      and (Path(sv.BUNDLED) / "references" / "llm-genai-checklist.md").is_file())
check("ethics for human participants is checked in examinations, paper reviews and supervision",
      "## Human participants, personal data and ethics" in (Path(sv.BUNDLED) / "references" / "marking-rubric.md").read_text()
      and "## Ethics, human participants and data" in (Path(sv.BUNDLED) / "paper" / "references" / "review-rubric.md").read_text()
      and "ethics approval" in (Path(sv.BUNDLED) / "workflows" / "supervision.md").read_text())
check("the dissertation workflow expects some novelty at MSc and checks coverage",
      "Not novelty." not in diss and "new to its context" in diss and "**coverage** list" in diss)

# ---- arithmetic in the text, statistics, key equations and the reading plan
import arith_check  # noqa: E402
def kinds(sentence):
    return [k for k, _ in arith_check.check_sentence(sentence)]
check("stated changes and shares are recomputed, allowing for rounding",
      kinds("accuracy rises from 0.80 to 0.92, a 15% improvement") == ["ok"]
      and kinds("accuracy rises from 0.80 to 0.92, a 12% improvement") == ["mismatch"]
      and kinds("latency falls from 120 ms to 40 ms, a 4x speed-up") == ["mismatch"]
      and kinds("42 of 50 participants (84%) preferred it") == ["ok"]
      and kinds("42 of 50 participants (80%) preferred it") == ["mismatch"])
check("percentage points called percentages are told apart, and bounds are not taken for changes",
      kinds("accuracy improves from 61.2% to 64.0%, a 2.8% gain") == ["points"]
      and kinds("fell by a median of 29 percentage points, from about 90% to 61%, and never below 44%.") == ["ok"]
      and kinds("From 2019 to 2023 we ran 5 experiments") == [])
ar = Path(tmp) / "arith"
ar.mkdir()
(ar / "pages.txt").write_text("===== [PDF p.3 | printed p.3] =====\nOur method improves accuracy from 0.80 to 0.92, "
                              "a 12% improvement.\n", encoding="utf-8")
sys.argv = ["arith_check.py", str(ar)]
arith_check.main()
arith = (ar / "arith.md").read_text()
check("arith.md lists each mismatch with its page and sentence",
      "PDF p. 3 (p. 3): from 0.80 to 0.92 is a change of" in arith and "a 12% improvement" in arith, arith)
check("statistics apply in every field, and the panels check key equations and read long theses with a plan",
      "statistics-checklist.md" in domains and (Path(sv.BUNDLED) / "references" / "statistics-checklist.md").is_file()
      and "**Key equations, within reason.**" in diss and "at most three equations" in diss
      and "**Long dissertations: read with a plan.**" in diss and "reading log" in diss
      and "**Key equations, within reason.**" in (Path(sv.BUNDLED) / "paper" / "SKILL.md").read_text())

# ---- agreement: finished work against Laurea's drafts
ag = sv.EXAMS / "20261202-100000-agreement-paper"
ag.mkdir()
sv.write_json(ag / "status.json", {"state": "done", "pdf": "Agree.pdf", "kind": "review", "venue": "neurips",
                                   "standards": "abc12345", "finished": "2026-12-02T10:00:00"})
drafted = {**review, "recommendation": "3",
           "weaknesses": ["No variance over seeds, so the gain may be noise (§5.1, Table 4).",
                          "The related work misses the closest prior method (§2)."],
           "changes": {"major": ["Report mean and standard deviation over five seeds. (W1)"], "moderate": [],
                       "minor": ["p. 3: typo in Eq. 2 → Fix it."]}}
finished = {**drafted, "recommendation": "4",
            "weaknesses": ["The related work misses the closest prior method, which the authors should discuss (§2)."],
            "changes": {"major": [], "moderate": ["Report mean and standard deviation over five seeds. (W1)"],
                        "minor": ["p. 3: typo in Eq. 2 → Fix it.", "p. 7: undefined acronym → Define it."]}}
(ag / "review.original.md").write_text(sv.write_review(drafted, neurips), encoding="utf-8")
(ag / "Agree_paper_review.md").write_text(sv.write_review(finished, neurips), encoding="utf-8")
untouched = sv.EXAMS / "20261202-110000-agreement-untouched"
untouched.mkdir()
sv.write_json(untouched / "status.json", {"state": "done", "pdf": "Same.pdf", "kind": "review", "venue": "neurips"})
(untouched / "review.original.md").write_text(sv.write_review(drafted, neurips), encoding="utf-8")
(untouched / "Same_paper_review.md").write_text(sv.write_review(drafted, neurips), encoding="utf-8")
papers = sv.agreement("papers")
weak = next(s for s in papers["sections"] if s["name"] == "Weaknesses")
minor = next(s for s in papers["sections"] if s["name"] == "Minor changes")
stats = next((t for t in papers["topics"] if t["topic"] == "Statistics and uncertainty"), {})
check("agreement compares finished reviews with their drafts, and leaves untouched ones out",
      papers["items"] == 1 and papers["verdict"]["changed"] == 1 and papers["verdict"]["mean_shift"] == 1
      and weak == {"name": "Weaknesses", "original": 2, "kept": 0, "reworded": 1, "deleted": 1, "moved": 0, "added": 0}
      and next(s for s in papers["sections"] if s["name"] == "Major changes")["moved"] == 1
      and next(s for s in papers["sections"] if s["name"] == "Moderate changes")["added"] == 0
      and minor["kept"] == 1 and minor["added"] == 1, json.dumps(papers)[:600])
check("agreement shows the changes moved between tiers, the topics deleted and the version of the standards",
      {"move": "Major → moderate", "count": 1} in papers["moves"] and stats.get("deleted") == 1
      and papers["versions"][0]["version"] == "abc12345" and papers["recent"][0]["verdict"].endswith("→ Borderline accept"),
      json.dumps(papers)[:800])
check("each run records the version of the standards it used", len(sv.standards_fingerprint()) == 8)

# ---- roast mode (the easter egg): one light pass, kept as roast.md
check("a paper must be read before it can be roasted", sv.roast_ready(ag) and sv.roast_info(ag.name, ag)["state"] == "idle")
(ag / "Agree_review_work").mkdir()
(ag / "Agree_review_work" / "pages.txt").write_text(
    "".join(f"===== [PDF p.{i} | printed p.{i}] =====\n" + f"Page {i} claims a novel, state-of-the-art result. " * 8 + "\n" for i in range(1, 41)),
    encoding="utf-8")
seen = {}
def fake_roast_pass(provider, path, workspace, selection, instruction, data, register, images=()):
    seen.update(instruction=instruction, data=data, selection=selection)
    return "Sure! Here is the roast.\n# Novel, Allegedly\nOpener.\n\n" + "A bit that runs on.\n" * 200 + "word " * 900
sv.roast.adaptive_pass = fake_roast_pass
sv.start_roast(ag.name, ag, "claude", "/bin/true")
for _ in range(50):
    if sv.roast_info(ag.name, ag)["state"] != "running":
        break
    time.sleep(0.1)
served = sv.roast_info(ag.name, ag)
check("a roast is written from the opening pages, a spread of later pages and Laurea's own review",
      served["state"] == "done" and served["text"].startswith("# Novel, Allegedly") and "[p. 1]" in seen["data"]["opening_pages"]
      and "[p. 40]" not in seen["data"]["opening_pages"] and "[p. 3" in seen["data"]["sampled_later_pages"] and "Weaknesses" in seen["data"]["laurea_verdict"]
      and "never a surname" in seen["instruction"] and "no \"you\"" in seen["instruction"] and "no page numbers" in seen["instruction"] and "Off limits" in seen["instruction"] and "never reuse them" in seen["instruction"] and seen["selection"][1] == "medium", str(served)[:300])
check("a roast keeps a full set and is trimmed only well past its length",
      sv.ROAST_WORDS <= len(served["text"].split()) <= sv.ROAST_WORDS + sv.ROAST_SLACK, str(len(served["text"].split())))
sup = sv.EXAMS / "20261203-090000-roast-supervision"
sup.mkdir()
sv.write_json(sup / "status.json", {"state": "done", "pdf": "Draft.pdf", "kind": "supervision"})
check("supervision drafts and corrections are not roasted",
      "Only dissertations" in (sv.roast_ready(sup) or "") and sv.roast_ready(ag) is None)
shutil.rmtree(sup)

# ---- coursework: grouping, reading and coding submissions, marks and the Excel export (no engine runs)
cohort = Path(tmp) / "cohort"
for folder in ("Jane Doe_123456_assignsubmission_file_", "Tom Smith_654321_assignsubmission_file_",
               "Ann Lee_777777_assignsubmission_file_"):
    (cohort / folder).mkdir(parents=True)
docx_path = cohort / "Jane Doe_123456_assignsubmission_file_" / "report.docx"
with zipfile.ZipFile(docx_path, "w") as z:
    z.writestr("word/document.xml", '<w:document><w:body><w:p><w:r><w:t>Report by Jane Doe (123456), '
               'jane.doe@uni.edu.</w:t></w:r></w:p><w:p><w:r><w:t>We train a classifier &amp; test it.</w:t></w:r></w:p>'
               '</w:body></w:document>')
(cohort / "Jane Doe_123456_assignsubmission_file_" / "model.py").write_text("print('Jane')\n", encoding="utf-8")
(cohort / "Tom Smith_654321_assignsubmission_file_" / "work.ipynb").write_text(json.dumps({"cells": [
    {"cell_type": "markdown", "source": ["# Tom's analysis"]},
    {"cell_type": "code", "source": ["x = 1\n", "print(x)"], "outputs": [{"output_type": "stream", "text": ["1\n"]},
                                                                       {"data": {"image/png": "..."}}]}]}), encoding="utf-8")
shared_text = " ".join(f"Step {i}: the method sorts block {i} of the data, then counts each value in block {i} twice "
                       f"so that a missing value in row {i * 7} is caught." for i in range(12))
inner = Path(tmp) / "ann.zip"
with zipfile.ZipFile(inner, "w") as z:
    z.writestr("answer.md", shared_text)
    z.writestr("../escape.txt", "outside")
shutil.copyfile(inner, cohort / "Ann Lee_777777_assignsubmission_file_" / "ann.zip")
(cohort / "Ben Ray.md").write_text(shared_text, encoding="utf-8")
groups = sv.group_submissions([str(cohort)], Path(tmp))
check("a VLE export is grouped one student per folder, with zips unpacked and loose files as students",
      sorted(g["name"] for g in groups.values()) == ["Ann Lee", "Ben Ray", "Jane Doe", "Tom Smith"]
      and groups["jane doe"]["number"] == "123456" and not (Path(tmp) / "escape.txt").exists()
      and [shown for _, shown in groups["ann lee"]["files"]] == ["answer.md"], str({k: v["files"] for k, v in groups.items()})[:300])
sv.COURSEWORK.mkdir(parents=True, exist_ok=True)
cw = sv.COURSEWORK / "20261201-130000-Lab_1"
cw.mkdir()
(cw / "task.md").write_text("Build a classifier and report on it.", encoding="utf-8")
sv.write_json(cw / "status.json", {"kind": "coursework", "title": "Lab 1", "created": "2026-12-01T13:00:00", "state": "new"})
sv.write_json(cw / "roster.json", {"students": []})
sv.CW_RUNS[cw.name] = {"cancel": False, "procs": set()}
sv.import_submissions(cw.name, [str(cohort)])
students = sv.roster(cw)["students"]
jane = next(x for x in students if x["name"] == "Jane Doe")
jane_text = (cw / "submissions" / jane["code"] / "submission.md").read_text()
tom = next(x for x in students if x["name"] == "Tom Smith")
tom_text = (cw / "submissions" / tom["code"] / "submission.md").read_text()
check("submissions are read on this Mac and coded: no name, student number or email reaches the text for marking",
      len(students) == 4 and sv.cw_status(cw)["state"] == "ready" and "Jane" not in jane_text and "Doe" not in jane_text
      and "123456" not in jane_text and "@" not in jane_text and "[Student]" in jane_text
      and "We train a classifier & test it." in jane_text and "print(" in jane_text, jane_text[:300])
check("notebooks are read cell by cell with their text outputs, and figures are noted",
      "[cell 2: code]" in tom_text and "[output]\n1" in tom_text and "a figure, not included" in tom_text and "Tom" not in tom_text, tom_text[:300])
jane_folder = cw / "submissions" / jane["code"] / "submission"
jane_contents = (jane_folder / "CONTENTS.md").read_text()
check("each student's work is laid out as a coded folder, with a contents page that puts the report first",
      (jane_folder / "report.docx.txt").is_file() and (jane_folder / "model.py").read_text().startswith("print(")
      and jane_contents.index("report.docx.txt") < jane_contents.index("model.py") and "Jane" not in jane_contents,
      jane_contents)

# A cohort zip with a folder per student, each with a report, code in folders, tooling folders and a figure.
cz_src = Path(tmp) / "cohortzip"
for who in ("Mia Vella", "Luca Borg"):
    root = cz_src / "Lab 2 submissions" / who
    (root / "src" / "__pycache__").mkdir(parents=True)
    (root / "venv" / "lib").mkdir(parents=True)
    (root / "src" / "train.py").write_text(f"# {who}\nimport numpy as np\n", encoding="utf-8")
    (root / "src" / "__pycache__" / "train.cpython-312.pyc").write_bytes(b"\x00\x01")
    (root / "venv" / "lib" / "numpy.py").write_text("junk", encoding="utf-8")
    (root / "results.png").write_bytes(b"\x89PNG")
    first = who.split()[0]
    (root / f"{first}_{who.split()[1]}_notes.md").write_text(f"Notes by {who}.", encoding="utf-8")
    with zipfile.ZipFile(root / "report.docx", "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body><w:p><w:r><w:t>{who}: we trained a model.</w:t></w:r></w:p></w:body></w:document>")
cohort_zip = Path(tmp) / "Lab2.zip"
with zipfile.ZipFile(cohort_zip, "w") as z:
    for f in cz_src.rglob("*"):
        if f.is_file():
            z.write(f, str(f.relative_to(cz_src)))
cw2 = sv.COURSEWORK / "20261201-140000-Lab_2"
cw2.mkdir()
(cw2 / "task.md").write_text("Train a model; hand in a short report and your code.", encoding="utf-8")
sv.write_json(cw2 / "status.json", {"kind": "coursework", "title": "Lab 2", "created": "2026-12-01T14:00:00", "state": "new"})
sv.write_json(cw2 / "roster.json", {"students": []})
sv.CW_RUNS[cw2.name] = {"cancel": False, "procs": set()}
sv.import_submissions(cw2.name, [str(cohort_zip)])
mia = next((x for x in sv.roster(cw2)["students"] if x["name"] == "Mia Vella"), None)
mia_dir = cw2 / "submissions" / mia["code"] / "submission" if mia else Path(tmp)
mia_contents = (mia_dir / "CONTENTS.md").read_text() if mia else ""
mia_all = " ".join(p.as_posix() + " " + p.read_text() for p in mia_dir.rglob("*") if p.is_file())
check("a cohort zip with a folder per student keeps each student's layout, without tooling folders",
      sorted(x["name"] for x in sv.roster(cw2)["students"]) == ["Luca Borg", "Mia Vella"]
      and sorted(mia["files"]) == ["Mia_Vella_notes.md", "report.docx", "results.png", "src/train.py"]
      and (mia_dir / "src" / "train.py").is_file() and (mia_dir / "[Student]_[Student]_notes.md").is_file(),
      str(mia and mia["files"]))
check("the contents page lists the report and notes first, then code, and notes the figure is not included",
      mia_contents.index("report.docx.txt") < mia_contents.index("src/train.py") < mia_contents.index("results.png")
      and "not included" in mia_contents and not mia["unread"], mia_contents)
check("no name reaches the marker, in file names or text", "Mia" not in mia_all and "Vella" not in mia_all, mia_all[:300])
pptx = Path(tmp) / "slides.pptx"
with zipfile.ZipFile(pptx, "w") as z:
    z.writestr("ppt/slides/slide2.xml", "<p:sld><a:p><a:r><a:t>Results</a:t></a:r></a:p></p:sld>")
    z.writestr("ppt/slides/slide10.xml", "<p:sld><a:p><a:r><a:t>Thanks</a:t></a:r></a:p></p:sld>")
rtf = Path(tmp) / "old.rtf"
rtf.write_text("{\\rtf1\\ansi Old report text.}", encoding="utf-8")
check("slides and older documents are read too",
      sv.file_text(pptx) == "[slide 1]\nResults\n\n[slide 2]\nThanks" and "Old report text." in sv.file_text(rtf),
      repr(sv.file_text(pptx)) + repr(sv.file_text(rtf)))
sv.CW_RUNS.pop(cw2.name, None)

secs = [{"key": "s1", "name": "Method", "max": 40}, {"key": "s2", "name": "Report", "max": 10}]
settled = sv.settle_marks({"sections": {"s1": {"mark": 52, "reason": "Strong."}, "s2": {"mark": 7.3}},
                           "feedback": " ".join(["Good work overall."] * 30), "flags": []}, secs)
check("marks are kept within each section's range, and long feedback is cut to 50 words",
      settled["sections"] == {"s1": 40, "s2": 7.5} and settled["total"] == 47.5 and len(settled["feedback"].split()) <= 50
      and any("shortened" in f for f in settled["flags"]), str(settled))
pairs = sv.similar_submissions(cw, students)
codes = {x["code"]: x["name"] for x in students}
check("near-identical submissions are flagged as a pair", len(pairs) == 1 and
      {codes[pairs[0]["a"]], codes[pairs[0]["b"]]} == {"Ann Lee", "Ben Ray"}, str(pairs))
check("a rubric needs named sections with maxima above 0",
      sv.valid_rubric({"sections": secs, "total": 50}) and not sv.valid_rubric({"sections": [{"name": "", "max": 5}]})
      and not sv.valid_rubric({"sections": [{"name": "A", "max": 0}]}))
sv.write_json(cw / "rubric.json", sv.norm_rubric({"sections": secs}, source="task", confirmed=True))
sv.write_json(cw / "marks.json", {jane["code"]: settled})
sv.write_json(cw / "flags.json", {"similar": pairs})
out, problem = sv.export_coursework(cw)
with zipfile.ZipFile(out) as z:
    marks_xml = z.read("xl/worksheets/sheet1.xml").decode()
    flags_xml = z.read("xl/worksheets/sheet2.xml").decode()
check("the Excel export has a column per rubric section, the total and the feedback, and a flags sheet",
      problem is None and "Method (/40)" in marks_xml and "Total (/50)" in marks_xml and "Jane Doe" in marks_xml
      and "<v>47.5</v>" in marks_xml and "Very similar to" in flags_xml, str(problem))
sv.CW_RUNS.pop(cw.name, None)

# A whole marking run with a stand-in engine: each marker writes marks.json from what is in its folder.
seen = {}


def fake_stream(cmd, cwd, provider, on_item, register):
    folder = Path(cwd)
    seen.setdefault("_cmds", []).append(cmd)
    text = "\n".join(p.read_text() for p in sorted((folder / "submission").rglob("*")) if p.is_file())
    seen[text.splitlines()[0]] = {"files": sorted(p.name for p in folder.iterdir()), "text": text}
    rubric = json.loads((folder / "rubric.json").read_text())
    sv.write_json(folder / "marks.json", {"sections": {x["key"]: {"mark": x["max"] - 1, "reason": "Fine."} for x in rubric["sections"]},
                                          "feedback": "Clear and correct work; explain your choices more.", "flags": []})
    return 0, "done", False


real_stream, real_pass = sv.coursework.run_stream, sv.coursework.adaptive_pass
sv.coursework.run_stream = fake_stream
sv.coursework.adaptive_pass = lambda *a, **k: '{"notes": [{"code": "S01", "note": "Higher than similar work."}]}'
sv.write_json(cw / "marks.json", {})
sv.CW_RUNS[cw.name] = {"cancel": False, "procs": set()}
sv.mark_cohort(cw.name, "claude", "/bin/true", [])
sv.coursework.run_stream, sv.coursework.adaptive_pass = real_stream, real_pass
marked = sv.read_json(cw / "marks.json", {})
flags = sv.read_json(cw / "flags.json", {})
cmds = seen.pop("_cmds")
check("coursework is marked with the light setting by default (Claude Sonnet at low effort)",
      all(c[c.index("--model") + 1] == "sonnet" and c[c.index("--effort") + 1] == "low" for c in cmds), str(cmds[:1])[:300])
check("a Claude marking run can only read and search the submission: no shell, so no student code can run",
      all(set(c[c.index("--tools") + 1].split(",")) == {"Read", "Write", "Edit", "Glob", "Grep"}
          and "Bash" not in c[c.index("--allowedTools") + 1] for c in cmds), str(cmds[:1])[:300])
gem = sv.report_command("gemini", "/usr/bin/false", Path(tmp), "x")
gem_home = next(Path(a.split("=", 1)[1]) for a in gem if a.startswith("GEMINI_CLI_HOME="))
gem_settings = (gem_home / ".gemini" / "settings.json").read_text()
sv.finish_gemini_run(gem)
check("a Gemini marking run has no shell either", "read_file" in gem_settings and "run_shell_command" not in gem_settings, gem_settings[:300])
check("thorough marking uses the model and effort chosen in Settings",
      sv.marking_selection("claude", "thorough") == (sv.chosen_model("claude")[0], sv.DEFAULT_EFFORT
                                                      if sv.chosen_model("claude")[1] == sv.ADAPTIVE_EFFORT
                                                      else sv.chosen_model("claude")[1])
      and sv.marking_selection("openai", "light")[1] == "low")
check("a marking run marks every student from only the brief, the rubric, the workflow and their coded submission",
      sv.cw_status(cw)["state"] == "done" and len(marked) == 4 and all(m["total"] == 48 for m in marked.values())
      and all(v["files"] == ["coursework.md", "rubric.json", "submission", "task.md"] for v in seen.values())
      and not any("Jane" in v["text"] or "Smith" in v["text"] for v in seen.values()), str(seen)[:300])
check("after marking, the cohort is moderated and similar submissions are recorded for the tutor",
      flags.get("moderation", {}).get("S01") == "Higher than similar work." and len(flags.get("similar", [])) == 1, str(flags))
check("every student is shown as marked", all(x["state"] == "done" for x in sv.roster(cw)["students"]))

# ---- the HTTP API the app decodes, for the new kinds of document
import http.client
import threading
from http.server import ThreadingHTTPServer

server = ThreadingHTTPServer(("127.0.0.1", 0), sv.Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()


def api(method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    conn.request(method, path, body=data, headers={"X-DE-App": sv.APP_TOKEN, "Host": "127.0.0.1", **(headers or {})})
    r = conn.getresponse()
    payload = r.read()
    try:
        return r.status, json.loads(payload)
    except ValueError:
        return r.status, payload


pdf = b"%PDF-1.4\n% test\n"
code, up = api("POST", "/api/exams", pdf, {"X-Filename": "Corrected.pdf", "X-Previous": exam.name})
check("uploading a corrected version of an examined dissertation creates a corrections check in its series",
      code == 200 and up.get("kind") == "corrections" and up.get("series") == exam.name and up.get("round") == 2, str(up))
code, detail = api("GET", f"/api/exams/{up['id']}")
check("a corrections check's detail carries the layout, the versions and no document before the run",
      code == 200 and detail["doc_spec"]["declaration"] is True and "document" not in detail
      and [r["kind"] for r in detail["rounds"]] == ["examination", "corrections", "corrections"]
      and {"proposed", "applied", "page_labels", "status", "pdf", "student", "title"} <= set(detail), str(detail)[:300])
code, up_s = api("POST", "/api/exams", pdf, {"X-Filename": "Draft.pdf", "X-Kind": "supervision"})
check("uploading a draft for feedback creates a supervision document", code == 200 and up_s.get("kind") == "supervision", str(up_s))
d_new = sv.exam_dir(up_s["id"])
sv.report_path(d_new).write_text(sv.write_doc(feedback, spec_s), encoding="utf-8")
(sv.work_dir(d_new)).mkdir()
sv.write_json(sv.work_dir(d_new) / "panel.json", {"notes": {"methods": "Solid start."}, "indicative": {"grade": "B", "reason": "Clear."}})
code, detail = api("GET", f"/api/exams/{up_s['id']}")
check("supervision detail carries the document and the supervisor's private notes",
      code == 200 and detail["document"]["header"]["draft"] == "Chapter 3: Method"
      and detail["supervision"]["indicative"]["grade"] == "B" and detail["supervision"]["notes"]["methods"] == "Solid start.",
      str(detail)[:300])
edited = {**detail["document"], "header": {**detail["document"]["header"], "student": "Renamed"}}
code, saved = api("PUT", f"/api/exams/{up_s['id']}/report", {"document": edited})
check("saving supervision feedback writes it and runs the checker",
      code == 200 and "check_ok" in saved and "render_ok" in saved
      and sv.parse_doc(sv.report_path(d_new).read_text(encoding="utf-8"), spec_s)["header"]["student"] == "Renamed", str(saved)[:200])
code, up_n = api("POST", "/api/exams", pdf, {"X-Filename": "Draft2.pdf", "X-Previous": up_s["id"]})
check("the next draft joins the same supervision series", code == 200 and up_n.get("kind") == "supervision"
      and up_n.get("round") == 2 and up_n.get("series") == up_s["id"], str(up_n))
code, listing = api("GET", "/api/exams")
check("the sidebar list shows every kind", code == 200 and {"examination", "corrections", "supervision", "review"}
      <= {e.get("kind") for e in listing}, str({e.get("kind") for e in listing}))
code, made = api("POST", "/api/coursework", {"title": "Lab 2", "task": "Write a sorting program."})
check("a coursework assignment is created from a pasted brief", code == 200 and made["title"] == "Lab 2", str(made))
code, cwd = api("PUT", f"/api/coursework/{made['id']}/rubric", {"sections": [{"name": "Code", "max": 30},
                                                                            {"name": "Report", "max": 20}], "confirmed": True})
check("a confirmed rubric is saved with its total", code == 200 and cwd["rubric"]["confirmed"] and cwd["rubric"]["total"] == 50
      and [x["key"] for x in cwd["sections"]] == ["s1", "s2"], str(cwd)[:300])
code, listing = api("GET", "/api/coursework")
check("the coursework list shows the assignment", code == 200 and any(x["id"] == made["id"] for x in listing), str(listing)[:200])
code, detail = api("GET", f"/api/coursework/{cw.name}")
check("an assignment's detail carries the students, marks, flags and rubric the app needs",
      code == 200 and {"task", "rubric", "sections", "students", "marks", "similar", "moderation", "phase", "message"} <= set(detail)
      and len(detail["students"]) == 4 and detail["depth"] == "light", str(detail)[:300])
code, deeper = api("PUT", f"/api/coursework/{cw.name}/task", {"depth": "thorough"})
code2, bogus = api("PUT", f"/api/coursework/{cw.name}/task", {"depth": "extreme"})
check("a cohort can be switched to thorough marking, and nothing else",
      code == 200 and deeper["depth"] == "thorough" and code2 == 200 and bogus["depth"] == "thorough", str(bogus)[:200])
code, edited = api("PUT", f"/api/coursework/{cw.name}/marks", {"marks": {jane["code"]: {"sections": {"s1": 30}, "feedback": "Fine."}}})
check("a tutor's mark edit is kept, and the total follows it",
      code == 200 and edited["marks"][jane["code"]]["total"] == 30 + marked[jane["code"]]["sections"]["s2"]
      and edited["marks"][jane["code"]]["edited"], str(edited["marks"])[:200])
code, via_api = api("GET", "/api/agreement?kind=papers")
check("the agreement summary is served to the app", code == 200 and via_api["items"] == 1)
server.shutdown()
print(f"\nengine checks: {'all passed' if not failures else str(len(failures)) + ' failed'}")
sys.exit(1 if failures else 0)
