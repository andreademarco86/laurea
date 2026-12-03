"""The localhost JSON API the app talks to, and the engine's entry point."""
import datetime as dt
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer
from pathlib import Path
from .agreement import agreement
from .core import (
    APP_TOKEN, BUNDLED, CALIBRATION, CURRENT_STANDARDS, DEFAULT_SCHEME, EXAMS, GRADING_PRESETS, HISTORY, HOST,
    LEVEL_WHAT, LOCK, PORT, PROVIDERS, RUNNING, SETTINGS_FILE, SKILL, SKILL_CONFIG, _norm_grading_scale,
    _norm_scheme, append_progress, current_grading_scale, current_scheme, current_summary_words,
    describe_grading_scale, describe_scheme, doc_kind, exam_dir, exam_grading_scale, exam_scheme,
    exam_summary_words, is_review, meta_path, now, read_json, repair_labels, report_path, safe_name, set_status,
    settings, status, valid_grading_scale, valid_scheme, valid_summary_words, write_json,
)
from .assistants import (
    CODEX_SUBSCRIPTION, INSTALLING, SIGN_INS, SIGN_IN_PROCESSES, assistant_label, gemini_credentials,
    install_provider, list_models, provider_binary, provider_env, provider_home, provider_status, selected_engine,
    sign_in_to_provider, signed_in_to_plan,
)
from .reports import (
    check_report, compute_offsets, export_word, forget_calibration, load_proposal, parse_report, record_calibration,
    write_calibration_notes, write_report,
)
from .reviews import (
    PAPER_HISTORY, check_review, compute_paper_offset, exam_venue, export_review, forget_paper_calibration,
    load_venues, parse_review, record_paper_calibration, review_panel, review_round, review_series,
    review_summary_info, series_rounds, venue_by_id, venue_problems, write_review,
)
from .documents import (
    DRAFT_TYPES, check_doc, doc_spec, doc_spec_info, export_document, is_document, parse_doc, supervision_panel,
    write_doc,
)
from .standards import (
    SKILL_RUN, current_standards, ensure_personal_files, identity_instruction, install_examiner, load_chat,
    run_skill_chat, save_chat, skill_history, undo_standards,
)
from .roast import roast_info, roast_ready, start_roast
from .runs import (
    RUN_STARTS, evidence_quotes, exam_summary, panel_feedback, phase_progress, phases_for, start_run,
)
from .coursework import (
    COURSEWORK, CW_RUNS, MARKING_DEPTHS, cw_detail, cw_dir, cw_set, cw_summary, export_coursework, extract_rubric,
    file_text, import_submissions, load_rubric, mark_cohort, norm_rubric, roster, rubric_sections, save_roster,
    valid_rubric, write_submission,
)


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "Laurea/1.3"

    def log_message(self, fmt, *args):
        pass

    # -- helpers
    def send(self, code, body=b"", ctype="application/json", headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def file(self, p, ctype, download=None):
        data = Path(p).read_bytes()
        h = {"Content-Disposition": f'attachment; filename="{download}"'} if download else {}
        self.send(200, data, ctype, h)

    def body_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def guard(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            self.send(403, {"error": "forbidden host"})
            return False
        if not secrets.compare_digest(self.headers.get("X-DE-App", "").encode(), APP_TOKEN.encode()):
            self.send(403, {"error": "missing app header"})
            return False
        return True

    # -- routing
    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def route(self, method):
        if not self.guard():
            return
        url = urllib.parse.urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        q = urllib.parse.parse_qs(url.query)
        try:
            if method == "GET" and parts == ["signature.png"]:
                return self.file(SKILL / "templates" / "signature.png", "image/png")
            if parts[:1] != ["api"]:
                return self.send(404, {"error": "not found"})
            parts = parts[1:]
            if parts == ["settings"]:
                return self.api_settings(method)
            if parts == ["venues"] and method == "GET":
                return self.send(200, {"venues": [v for v in load_venues() if not venue_problems(v)]})
            if parts == ["agreement"] and method == "GET":
                return self.send(200, agreement((q.get("kind") or ["dissertations"])[0]))
            if parts == ["calibration"] and method == "GET" and (q.get("level") or [""])[0] == "paper":
                entries = read_json(PAPER_HISTORY, [])
                return self.send(200, {"entries": sorted(entries, key=lambda e: e.get("date", "")),
                                       **compute_paper_offset(entries)})
            if parts == ["calibration"] and method == "GET":
                entries = read_json(HISTORY, [])
                level = (q.get("level") or ["msc"])[0]
                return self.send(200, {"entries": sorted([e for e in entries if e.get("level", "msc") == level], key=lambda e: e["date"]),
                                       **compute_offsets(entries, level)})
            if len(parts) == 2 and parts[0] == "calibration" and method == "PUT" and parts[1] != "open":
                b = self.body_json()
                with LOCK:
                    entries = read_json(HISTORY, [])
                    for e in entries:
                        if e["exam_id"] == parts[1]:
                            e["include"] = bool(b.get("include", True))
                    write_json(HISTORY, entries)
                    write_calibration_notes(entries)
                    papers = read_json(PAPER_HISTORY, [])
                    if any(e["exam_id"] == parts[1] for e in papers):
                        for e in papers:
                            if e["exam_id"] == parts[1]:
                                e["include"] = bool(b.get("include", True))
                        write_json(PAPER_HISTORY, papers)
                return self.send(200, {"ok": True})
            if parts == ["calibration", "open"] and method == "POST":
                subprocess.run(["open", "-t", str(CALIBRATION)])
                return self.send(200, {"ok": True})
            if parts == ["assistant"] and method == "GET":
                return self.send(200, {"provider": settings().get("provider", "claude"),
                                       "providers": {k: provider_status(k) for k in PROVIDERS}})
            if len(parts) == 3 and parts[0] == "engines" and method == "POST":
                return self.api_engine(parts[1], parts[2])
            if parts == ["models"] and method == "GET":
                provider, path = selected_engine({"provider": (q.get("provider") or [""])[0]})
                return self.send(200, {"provider": provider, **list_models(provider, path)})
            if parts[:1] == ["skill"]:
                return self.api_skill(method, parts[1:], q)
            if parts == ["exams"] and method == "GET":
                ds = sorted([p for p in EXAMS.iterdir() if p.is_dir()], key=lambda p: p.name, reverse=True)
                return self.send(200, [exam_summary(d) for d in ds])
            if parts == ["exams"] and method == "POST":
                return self.api_upload()
            if len(parts) >= 2 and parts[0] == "exams":
                return self.api_exam(method, parts[1], parts[2:], q)
            if parts[:1] == ["coursework"]:
                return self.api_coursework(method, parts[1:])
            self.send(404, {"error": "not found"})
        except ValueError as e:
            self.send(400, {"error": str(e)})
        except KeyError:
            self.send(404, {"error": "no such examination"})
        except Exception as e:
            self.send(500, {"error": f"{type(e).__name__}: {e}"})

    def api_engine(self, provider, action):
        if provider not in PROVIDERS:
            return self.send(400, {"error": "unknown engine"})
        if action == "install":
            with LOCK:
                if (INSTALLING.get(provider) or {}).get("state") != "running":
                    INSTALLING[provider] = {"state": "running", "message": "Installing…"}
                    threading.Thread(target=install_provider, args=(provider,), daemon=True).start()
            return self.send(200, {"ok": True})
        if action == "cancel-sign-in":
            with LOCK:
                if (SIGN_INS.get(provider) or {}).get("state") == "running":
                    SIGN_INS[provider] = {"state": "cancelled", "message": ""}
                    proc = SIGN_IN_PROCESSES.get(provider)
                    if proc and proc.poll() is None:
                        proc.terminate()
            return self.send(200, {"ok": True})
        if action == "sign-in":
            path, _ = provider_binary(provider)
            if not path:
                return self.send(400, {"error": f"Install {PROVIDERS[provider]}'s engine first."})
            with LOCK:
                state = (SIGN_INS.get(provider) or {}).get("state")
                if state == "running" or provider in SIGN_IN_PROCESSES:
                    return self.send(409, {"error": "The current sign-in is still finishing."})
                SIGN_INS[provider] = {"state": "running", "message": "Finish signing in in your browser."}
                SIGN_IN_PROCESSES[provider] = None
                threading.Thread(target=sign_in_to_provider, args=(provider, path), daemon=True).start()
            return self.send(200, {"ok": True})
        if action == "sign-out":
            path, _ = provider_binary(provider)
            if not path:
                return self.send(400, {"error": "The engine could not be found."})
            with LOCK:
                if RUNNING or SKILL_RUN["status"] or provider in SIGN_IN_PROCESSES:
                    return self.send(409, {"error": "Finish the current task or sign-in before signing out."})
                if provider == "gemini":  # signing out removes the cached Google credential and account
                    for name in ("oauth_creds.json", "google_accounts.json"):
                        (gemini_credentials().parent / name).unlink(missing_ok=True)
                    returncode = 0
                else:
                    cmd = ([path, *CODEX_SUBSCRIPTION, "logout"] if provider == "openai" else [path, "auth", "logout"])
                    returncode = subprocess.run(cmd, capture_output=True, timeout=15, env=provider_env(provider),
                                                cwd=provider_home(provider), stdin=subprocess.DEVNULL).returncode
                if returncode != 0 and signed_in_to_plan(provider, path):
                    return self.send(500, {"error": f"Could not sign out of {PROVIDERS[provider]}."})
                SIGN_INS.pop(provider, None)
            return self.send(200, {"ok": True})
        self.send(404, {"error": "unknown engine action"})

    def api_settings(self, method):
        cfg = read_json(SKILL_CONFIG, {})
        if method == "PUT":
            b = self.body_json()
            for k in ("examiner_name", "institution"):
                if k in b:
                    cfg[k] = b[k]
            if "summary_words" in b:
                if not valid_summary_words(b["summary_words"]):
                    return self.send(400, {"error": "The summary limit must be a whole number of words between 50 and 2000."})
                cfg["summary_words"] = int(b["summary_words"])
            if "marking_scheme" in b:
                if not valid_scheme(b["marking_scheme"] or {}):
                    return self.send(400, {"error": "The weights must be whole numbers (each criterion at least 1) that add up to 100 with the viva."})
                cfg["marking_scheme"] = _norm_scheme(b["marking_scheme"])
            if "grading_scale" in b:
                if not valid_grading_scale(b["grading_scale"] or {}):
                    return self.send(400, {"error": "Each grade needs a name and a lower bound; bounds must fall from highest to 0%."})
                cfg["grading_scale"] = _norm_grading_scale(b["grading_scale"])
            write_json(SKILL_CONFIG, cfg)
            s = settings()
            for k in ("provider", "model", "effort", "claude_path", "codex_path"):
                if k in b:
                    s[k] = b[k]
            if "second_opinion" in b:
                s["second_opinion"] = bool(b["second_opinion"])
            if s.get("provider") not in PROVIDERS:
                s["provider"] = "claude"
            write_json(SETTINGS_FILE, s)
        taught = CURRENT_STANDARDS.resolve().parent / "revision.json" if CURRENT_STANDARDS.is_dir() else None
        skill_mtime = (taught if taught and taught.is_file() else BUNDLED / "SKILL.md").stat().st_mtime
        self.send(200, {**cfg, **settings(), "marking_scheme": current_scheme(), "default_scheme": DEFAULT_SCHEME,
                        "summary_words": current_summary_words(),
                        "grading_scale": current_grading_scale(), "grading_presets": GRADING_PRESETS,
                        "assistant_name": PROVIDERS[settings().get("provider", "claude")],
                        "model_label": assistant_label(), "skill_path": str(current_standards().resolve()),
                        "skill_updated": dt.datetime.fromtimestamp(skill_mtime).strftime("%Y-%m-%d %H:%M"),
                        "data_path": str(EXAMS)})

    def api_skill(self, method, rest, q):
        action = "/".join(rest)
        if method == "GET" and action == "chat":
            chat = load_chat()
            return self.send(200, {"running": bool(SKILL_RUN["status"]), "status": SKILL_RUN["status"],
                                   "messages": chat["messages"][-200:]})
        if method == "GET" and action == "history":
            return self.send(200, skill_history(40))
        subscription = None
        if method == "POST" and action == "chat":
            body = self.body_json()
            msg = (body.get("message") or "").strip()
            if not msg:
                return self.send(400, {"error": "empty message"})
            subscription = selected_engine(body)
        with LOCK:
            if method == "POST" and action == "chat/stop":
                SKILL_RUN["stopped"] = bool(SKILL_RUN["status"])
                if SKILL_RUN["proc"] and SKILL_RUN["proc"].poll() is None:
                    SKILL_RUN["proc"].terminate()
                return self.send(200, {"ok": True})
            if method == "POST" and SKILL_RUN["status"]:
                return self.send(409, {"error": "Your standards are being updated. Wait until the current change finishes."})
            if subscription:
                SKILL_RUN["status"] = "Starting…"
                threading.Thread(target=run_skill_chat, args=(msg, *subscription, body.get("scope") or "dissertations"),
                                 daemon=True).start()
                return self.send(200, {"ok": True})
            if method == "POST" and action == "chat/new":
                save_chat({"messages": []})
                return self.send(200, {"ok": True})
            if method == "POST" and action == "undo":
                try:
                    undo_standards(self.body_json().get("revision"))
                except ValueError as e:
                    return self.send(409, {"error": str(e)})
                return self.send(200, {"ok": True})
        self.send(404, {"error": "unknown skill action"})

    def api_upload(self):
        name = urllib.parse.unquote(self.headers.get("X-Filename") or "dissertation.pdf")
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 300 * 1024 * 1024:
            return self.send(400, {"error": "file missing or larger than 300 MB"})
        data = self.rfile.read(n)
        if not data.startswith(b"%PDF"):
            return self.send(400, {"error": "that file is not a PDF"})
        stem = safe_name(name)
        eid = dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + stem
        d = EXAMS / eid
        d.mkdir(parents=True)
        (d / f"{stem}.pdf").write_bytes(data)
        st = {"state": "new", "pdf": f"{stem}.pdf", "original_name": name, "created": now()}
        if self.headers.get("X-Kind") in ("review", "supervision"):
            st["kind"] = self.headers["X-Kind"]
        previous = self.headers.get("X-Previous")
        if previous:  # a later version of work seen before: the next round of the same series
            try:
                p = exam_dir(previous)
            except KeyError:
                shutil.rmtree(d)
                return self.send(400, {"error": "The earlier version was not found."})
            ps = status(p)
            following = {"review": "review", "examination": "corrections", "corrections": "corrections",
                         "supervision": "supervision"}[doc_kind(p)]
            if doc_kind(p) == "examination" and not report_path(p).is_file():
                shutil.rmtree(d)
                return self.send(400, {"error": "Examine the dissertation first: corrections are checked against its report."})
            st.update(kind=following, series=review_series(p), round=review_round(p) + 1, previous=p.name)
            for key in ("venue", "level", "draft_type", "focus"):
                if ps.get(key):
                    st[key] = ps[key]
        write_json(d / "status.json", st)
        self.send(200, exam_summary(d))

    # -- coursework
    def api_coursework(self, method, rest):
        if not rest:
            if method == "GET":
                COURSEWORK.mkdir(parents=True, exist_ok=True)
                found = [p for p in COURSEWORK.iterdir() if p.is_dir() and not p.is_symlink()]
                return self.send(200, sorted((cw_summary(p) for p in found), key=lambda x: x["created"], reverse=True))
            if method == "POST":
                b = self.body_json()
                title = (b.get("title") or "").strip()[:120] or "Coursework"
                task = (b.get("task") or "").strip()
                if b.get("task_path"):
                    task = self.task_file_text(b["task_path"])
                if not task:
                    return self.send(400, {"error": "Paste the assignment brief, or choose the file it is in."})
                cid = dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + safe_name(title)
                c = COURSEWORK / cid
                c.mkdir(parents=True)
                (c / "task.md").write_text(task, encoding="utf-8")
                write_json(c / "status.json", {"kind": "coursework", "title": title, "created": now(), "state": "new"})
                write_json(c / "roster.json", {"students": []})
                return self.send(200, cw_summary(c))
            return self.send(404, {"error": "unknown action"})
        c = cw_dir(rest[0])
        cid = c.name
        action = rest[1] if len(rest) > 1 else ""
        busy = cid in CW_RUNS
        if method == "GET" and action == "":
            return self.send(200, cw_detail(c))
        if method == "POST" and action == "cancel":
            run = CW_RUNS.get(cid)
            if run:
                run["cancel"] = True
                for p in list(run["procs"]):
                    if p.poll() is None:
                        p.terminate()
            return self.send(200, {"ok": True})
        if busy and action not in ("reveal",):
            return self.send(409, {"error": "Wait for the current step to finish, or stop it."})
        if method == "PUT" and action == "task":
            b = self.body_json()
            if "title" in b:
                cw_set(c, title=(b.get("title") or "").strip()[:120] or "Coursework")
            if b.get("depth") in MARKING_DEPTHS:
                cw_set(c, depth=b["depth"])
            if b.get("task_path"):
                (c / "task.md").write_text(self.task_file_text(b["task_path"]), encoding="utf-8")
            elif "task" in b:
                (c / "task.md").write_text((b.get("task") or "").strip(), encoding="utf-8")
            return self.send(200, cw_detail(c))
        if method == "POST" and action == "rubric":
            provider, path = selected_engine(self.body_json())
            CW_RUNS[cid] = {"cancel": False, "procs": set()}
            cw_set(c, state="rubric", message="", progress={"done": 0, "total": 1, "phase": "Reading the rubric from the brief"})
            threading.Thread(target=extract_rubric, args=(cid, provider, path), daemon=True).start()
            return self.send(200, {"ok": True})
        if method == "PUT" and action == "rubric":
            b = self.body_json()
            rub = {"sections": b.get("sections") or [], "total": b.get("total")}
            if not valid_rubric(rub):
                return self.send(400, {"error": "Each section needs a name and a maximum mark above 0, and the total must be above 0."})
            old = load_rubric(c)
            new = norm_rubric(rub, source="manual" if old.get("source") == "general" and rub["sections"] else old.get("source"),
                              confirmed=bool(b.get("confirmed")))
            if [(x["name"], x["max"]) for x in old.get("sections", [])] != [(x["name"], x["max"]) for x in new["sections"]] \
                    or old.get("total") != new["total"]:
                keep = {x["key"] for x in new["sections"]} if new["sections"] else {"overall"}
                marks = read_json(c / "marks.json", {})
                for m in marks.values():  # marks for sections that changed no longer add up
                    m["sections"] = {k: v for k, v in m.get("sections", {}).items() if k in keep}
                    m["total"] = None
                write_json(c / "marks.json", marks)
                r = roster(c)
                for s in r["students"]:
                    if s.get("state") == "done":
                        s["state"] = "pending"
                save_roster(c, r)
            write_json(c / "rubric.json", new)
            return self.send(200, cw_detail(c))
        if method == "POST" and action == "submissions":
            paths = [p for p in self.body_json().get("paths") or [] if isinstance(p, str)]
            if not paths:
                return self.send(400, {"error": "Choose the submissions: files, folders or zip files."})
            CW_RUNS[cid] = {"cancel": False, "procs": set()}
            cw_set(c, state="importing", message="", progress={"done": 0, "total": 1, "phase": "Reading the submissions"})
            threading.Thread(target=import_submissions, args=(cid, paths), daemon=True).start()
            return self.send(200, {"ok": True})
        if method == "PUT" and action == "students":
            r = roster(c)
            names = {x.get("code"): (x.get("name") or "").strip()[:120] for x in self.body_json().get("students") or []}
            for s in r["students"]:
                if names.get(s["code"]) and names[s["code"]] != s["name"]:
                    s["name"] = names[s["code"]]
                    write_submission(c, s)  # the new name is the one replaced by a code
            save_roster(c, r)
            return self.send(200, cw_detail(c))
        if method == "POST" and action == "remove":
            codes = set(self.body_json().get("codes") or [])
            r = roster(c)
            for s in [s for s in r["students"] if s["code"] in codes]:
                folder = c / "submissions" / s["code"]
                if folder.is_dir() and not folder.is_symlink():
                    shutil.rmtree(folder)
            r["students"] = [s for s in r["students"] if s["code"] not in codes]
            save_roster(c, r)
            marks = {k: v for k, v in read_json(c / "marks.json", {}).items() if k not in codes}
            write_json(c / "marks.json", marks)
            return self.send(200, cw_detail(c))
        if method == "POST" and action == "mark":
            b = self.body_json()
            provider, path = selected_engine(b)
            if not load_rubric(c).get("confirmed"):
                return self.send(400, {"error": "Confirm the rubric first, so every student is marked on the same scale."})
            codes = [x for x in b.get("codes") or [] if isinstance(x, str)]
            r = roster(c)
            if not r["students"]:
                return self.send(400, {"error": "Add the submissions first."})
            if not codes and all(s.get("state") == "done" for s in r["students"]):
                return self.send(400, {"error": "Every submission is marked. Choose students to mark again."})
            CW_RUNS[cid] = {"cancel": False, "procs": set()}
            cw_set(c, state="marking", message="", progress={"done": 0, "total": 0, "phase": "Starting"})
            threading.Thread(target=mark_cohort, args=(cid, provider, path, codes), daemon=True).start()
            return self.send(200, {"ok": True})
        if method == "PUT" and action == "marks":
            rub = load_rubric(c)
            secs = {x["key"]: x for x in rubric_sections(rub)}
            marks = read_json(c / "marks.json", {})
            known = {s["code"] for s in roster(c)["students"]}
            for code, m in (self.body_json().get("marks") or {}).items():
                if code not in known or not isinstance(m, dict):
                    continue
                cur = marks.setdefault(code, {"sections": {}, "reasons": {}, "feedback": "", "flags": []})
                for key, v in (m.get("sections") or {}).items():
                    if key in secs and (v is None or (type(v) in (int, float) and 0 <= v <= secs[key]["max"])):
                        if v is None:
                            cur["sections"].pop(key, None)
                        else:
                            cur["sections"][key] = v
                if isinstance(m.get("feedback"), str):
                    cur["feedback"] = m["feedback"].strip()
                cur["total"] = sum(cur["sections"].values()) if len(cur["sections"]) == len(secs) else None
                cur["edited"] = True
            write_json(c / "marks.json", marks)
            return self.send(200, cw_detail(c))
        if method == "POST" and action == "export":
            path, problem = export_coursework(c)
            if problem:
                return self.send(400, {"error": problem})
            return self.send(200, {"path": str(path)})
        if method == "POST" and action == "reveal":
            code = self.body_json().get("code")
            target = c / "submissions" / code / "files" if code and re.fullmatch(r"S\d+", code) else c
            subprocess.run(["open", str(target if target.is_dir() else c)])
            return self.send(200, {"ok": True})
        if method == "POST" and action == "delete":
            trash = Path.home() / ".Trash" / f"Laurea-coursework-{cid}"
            shutil.move(str(c), str(trash))
            return self.send(200, {"ok": True, "moved_to": str(trash)})
        self.send(404, {"error": "unknown action"})

    @staticmethod
    def task_file_text(raw):
        """The brief's text from a file the tutor chose: PDF, Word, Markdown or plain text."""
        p = Path(raw).expanduser()
        if p.is_symlink() or not p.is_file() or p.suffix.lower() not in (".pdf", ".docx", ".md", ".txt"):
            raise ValueError("Choose the brief as a PDF, Word, Markdown or text file.")
        text = re.sub(r"^\[page \d+\]$", "", file_text(p), flags=re.M).strip()
        if not text:
            raise ValueError("No text could be read from that file. Paste the brief instead.")
        return text

    @staticmethod
    def rounds_info(d):
        """The versions in this examination's series, for the editor's rounds bar."""
        out = []
        for p in series_rounds(d):
            info = exam_summary(p)
            out.append({k: info.get(k) for k in ("id", "round", "state", "title", "recommendation", "tone", "kind",
                                                 "outcome")})
        return out if len(out) > 1 or doc_kind(d) != "examination" else []

    @staticmethod
    def notes_info(d):
        if (d / "response.md").is_file():
            return {"kind": "text", "name": "Pasted notes"}
        if (d / "response.pdf").is_file():
            return {"kind": "pdf", "name": status(d).get("response_name") or "response.pdf"}
        return None

    def api_exam(self, method, eid, rest, q):
        d = exam_dir(eid)
        st = status(d)
        action = rest[0] if rest else ""
        if method == "GET" and action == "" and is_review(d):
            info = exam_summary(d)
            started = (d / "venue.json").exists()
            venue = exam_venue(d) if started else (venue_by_id(st.get("venue") or settings().get("venue") or "")
                                                   or venue_by_id("generic-conference"))
            words = exam_summary_words(d) if (d / "scheme.json").exists() else current_summary_words()
            prop = read_json(d / "proposed.json", {})
            rounds = []
            for p in series_rounds(d):
                ps = review_summary_info(p, {"id": p.name, "state": status(p).get("state", "new"), "title": "",
                                             "recommendation": "", "tone": ""})
                rounds.append({k: ps.get(k) for k in ("id", "round", "state", "title", "recommendation", "tone")})
            response = None
            if (d / "response.md").is_file():
                response = {"kind": "text", "name": "Pasted response"}
            elif (d / "response.pdf").is_file():
                response = {"kind": "pdf", "name": st.get("response_name") or "response.pdf"}
            info.update(rounds=rounds, response=response)
            info.update(status=st, venue_form=venue, summary_words=words, proposed={}, applied={},
                        proposed_review={k: prop.get(k) for k in ("recommendation", "scores", "confidence")} if prop else None,
                        paper_calibration=next((e for e in read_json(PAPER_HISTORY, []) if e["exam_id"] == eid), None))
            rp = report_path(d)
            if rp.exists():
                info["review"] = parse_review(rp.read_text(encoding="utf-8"), venue)
                info["panel_review"] = review_panel(d, venue)
            mp = meta_path(d)
            meta = read_json(mp, {}) if mp else {}
            info["page_labels"] = meta.get("page_labels", [])
            if meta.get("label_source") == "heuristic-from-text":
                info["page_labels"] = repair_labels([str(l) for l in info["page_labels"]])
            return self.send(200, info)
        if method == "GET" and action == "" and is_document(d):
            info = exam_summary(d)
            spec = doc_spec(d)
            rp = report_path(d)
            info.update(status=st, doc_spec=doc_spec_info(spec), rounds=self.rounds_info(d), response=self.notes_info(d),
                        proposed={}, applied={}, page_labels=[])
            if rp.exists():
                info["document"] = parse_doc(rp.read_text(encoding="utf-8"), spec)
            mp = meta_path(d)
            meta = read_json(mp, {}) if mp else {}
            info["page_labels"] = meta.get("page_labels", [])
            if meta.get("label_source") == "heuristic-from-text":
                info["page_labels"] = repair_labels([str(l) for l in info["page_labels"]])
            if doc_kind(d) == "supervision":
                info["supervision"] = supervision_panel(d)
            return self.send(200, info)
        if method == "GET" and action == "":
            info = exam_summary(d)
            prop = load_proposal(d)
            info.update(summary_words=exam_summary_words(d) if (d / "scheme.json").exists() else current_summary_words())
            started = (d / "scheme.json").exists() or st.get("state") != "new"
            info.update(status=st, scheme=exam_scheme(d) if started else current_scheme(),
                        grading_scale=exam_grading_scale(d) if started else current_grading_scale(),
                        proposed=prop.get("proposed", {}), raw=prop.get("raw", {}),
                        applied=prop.get("applied", {}),
                        calibration=next((e for e in read_json(HISTORY, []) if e["exam_id"] == eid), None))
            rp = report_path(d)
            if rp.exists():
                info["report"] = parse_report(rp.read_text(encoding="utf-8"))
                info["has_docx"] = rp.with_suffix(".docx").exists()
            mp = meta_path(d)
            meta = read_json(mp, {}) if mp else {}
            info["page_labels"] = meta.get("page_labels", [])
            if meta.get("label_source") == "heuristic-from-text":  # guessed numbers: repair sequence breaks
                info["page_labels"] = repair_labels([str(l) for l in info["page_labels"]])
            if rp.exists():
                info["panel"] = panel_feedback(d, mp, info["scheme"])
                info["quotes"] = evidence_quotes(d, info["report"], mp)
            info["rounds"] = self.rounds_info(d)
            return self.send(200, info)
        if method == "GET" and action == "progress":
            since = int((q.get("since") or ["0"])[0])
            lines = (d / "progress.jsonl").read_text(encoding="utf-8").splitlines() if (d / "progress.jsonl").exists() else []
            all_items = [json.loads(x) for x in lines]
            run_start = max([i for i, it in enumerate(all_items) if it.get("text") in RUN_STARTS] or [0])
            return self.send(200, {"items": all_items[since:], "next": len(lines), "state": exam_summary(d)["state"],
                                   "run_kind": st.get("run_kind"), "started": st.get("started"),
                                   **phase_progress(all_items[run_start:], st.get("state") == "done", phases_for(d))})
        if action == "roast" and method == "GET":
            return self.send(200, {**roast_info(eid, d), "unavailable": roast_ready(d)})
        if action == "roast" and method == "POST":
            why = roast_ready(d)
            if why:
                return self.send(400, {"error": why})
            provider, path = selected_engine(self.body_json())
            start_roast(eid, d, provider, path)
            return self.send(200, {"ok": True})
        if method == "GET" and action == "pdf":
            return self.file(d / st["pdf"], "application/pdf")
        if method == "GET" and action == "download":
            p = report_path(d).with_suffix(".docx")
            return self.file(p, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", download=p.name)
        if method == "POST" and action in ("examine", "revise"):
            body = self.body_json()
            provider, path = selected_engine(body)
            with LOCK:
                if eid in RUNNING:
                    return self.send(409, {"error": "This examination is already running."})
                if action == "examine" and is_review(d):
                    venue = venue_by_id(body.get("venue") or "")
                    if venue is None:
                        return self.send(400, {"error": "Choose the venue the paper is for."})
                    (d / "progress.jsonl").unlink(missing_ok=True)
                    set_status(d, venue=venue["id"])
                    write_json(SETTINGS_FILE, {**read_json(SETTINGS_FILE, {}), "venue": venue["id"]})  # next review's default
                    words = current_summary_words()
                    write_json(d / "venue.json", venue)
                    write_json(d / "scheme.json", {"summary_words": words})
                    prompt = (f"Review the paper PDF `{st['pdf']}` in the current folder as a referee at its target venue, "
                              f"{venue['full_name']} (a {venue['kind']}), would, and write all outputs there. The venue's reviewer form is venue.json in "
                              f"this folder. The summary must be at most {words} words.")
                elif action == "examine" and doc_kind(d) == "corrections":
                    (d / "progress.jsonl").unlink(missing_ok=True)
                    level = st.get("level", "msc")
                    prompt = (f"Check the corrections in the corrected {LEVEL_WHAT.get(level, 'dissertation')} PDF "
                              f"`{st['pdf']}` in the current folder, at {level.upper()} level, and write all outputs there."
                              f"{identity_instruction()}")
                elif action == "examine" and doc_kind(d) == "supervision":
                    (d / "progress.jsonl").unlink(missing_ok=True)
                    level = body.get("level") or st.get("level", "msc")
                    level = level if level in LEVEL_WHAT else "msc"
                    draft_type = body.get("draft_type") or st.get("draft_type") or "chapter"
                    draft_type = draft_type if draft_type in DRAFT_TYPES else "chapter"
                    focus = (body.get("focus") if "focus" in body else st.get("focus")) or ""
                    focus = focus.strip()[:1000]
                    set_status(d, level=level, draft_type=draft_type, focus=focus)
                    scale = current_grading_scale()
                    write_json(d / "scheme.json", {"grading_scale": scale})
                    prompt = (f"Give feedback on the student's draft PDF `{st['pdf']}` in the current folder: a "
                              f"{DRAFT_TYPES[draft_type]} for a {LEVEL_WHAT[level]} at {level.upper()} level, draft "
                              f"{review_round(d)}. Write all outputs there. For the indicative grade band (supervisor "
                              f"only): {describe_grading_scale(scale)}"
                              + (f"\n\nThe supervisor asks you to focus on: {focus}" if focus else ""))
                elif action == "examine":
                    (d / "progress.jsonl").unlink(missing_ok=True)
                    level = body.get("level") or st.get("level", "msc")
                    level = level if level in LEVEL_WHAT else "msc"
                    set_status(d, level=level)
                    sc = current_scheme()
                    words = current_summary_words()
                    scale = current_grading_scale()
                    write_json(d / "scheme.json", {**sc, "summary_words": words, "grading_scale": scale})
                    prompt = (f"Examine the {LEVEL_WHAT[level]} PDF `{st['pdf']}` in the current folder at {level.upper()} level "
                              f"and write all outputs there. Use this marking scheme: {describe_scheme(sc)}. "
                              f"{describe_grading_scale(scale)} "
                              f"The summary must be at most {words} words.{identity_instruction()}")
                else:
                    instr = (body.get("instruction") or "").strip()
                    rp = report_path(d)
                    if not instr or not rp.is_file():
                        return self.send(400, {"error": "A report and a revision instruction are needed."})
                    if is_review(d):
                        prompt = (f"The reviewer asks for this change to `{rp.name}` in the current folder:\n\n{instr}\n\n"
                                  "Keep the template structure and the venue's options from venue.json, verify locations "
                                  "against the available evidence and rerun check_review.py.")
                    elif is_document(d):
                        who = "examiner" if doc_kind(d) == "corrections" else "supervisor"
                        prompt = (f"The {who} asks for this change to `{rp.name}` in the current folder:\n\n{instr}\n\n"
                                  "Keep the template structure, verify page references against the available evidence "
                                  f"and rerun check_doc.py --kind {doc_kind(d)}.")
                    else:
                        prompt = (f"The examiner asks for this change to `{rp.name}` in the current folder:\n\n{instr}\n\n"
                                  "Keep the template structure, verify page references against the available evidence and rerun "
                                  "check_report.py. If the change affects marks: " + describe_grading_scale(exam_grading_scale(d)))
                start_run(eid, prompt, action, provider, path)
            return self.send(200, {"ok": True})
        if method == "POST" and action == "response":
            # The authors' optional response to the previous review: a PDF, pasted text, or nothing (to clear it).
            if not (is_review(d) or is_document(d)) or review_round(d) < 2:
                return self.send(400, {"error": "Notes belong to a later version."})
            (d / "response.md").unlink(missing_ok=True)
            (d / "response.pdf").unlink(missing_ok=True)
            if (self.headers.get("Content-Type") or "").startswith("application/pdf"):
                n = int(self.headers.get("Content-Length") or 0)
                data = self.rfile.read(n) if 0 < n <= 100 * 1024 * 1024 else b""
                if not data.startswith(b"%PDF"):
                    return self.send(400, {"error": "that file is not a PDF"})
                (d / "response.pdf").write_bytes(data)
                set_status(d, response_name=urllib.parse.unquote(self.headers.get("X-Filename") or "response.pdf"))
            else:
                text = (self.body_json().get("text") or "").strip()
                if text:
                    (d / "response.md").write_text(text, encoding="utf-8")
            return self.send(200, {"ok": True})
        if method == "POST" and action == "cancel":
            with LOCK:
                proc = RUNNING.get(eid)
                if eid not in RUNNING:
                    return self.send(409, {"error": "This examination has already stopped."})
                set_status(d, state="cancelled", finished=now())
                if proc and proc.poll() is None:
                    proc.terminate()
            append_progress(d, {"kind": "warn", "text": "Cancelled by examiner"})
            return self.send(200, {"ok": True})
        if method == "PUT" and action == "report" and is_document(d):
            doc = self.body_json()["document"]
            report_path(d).write_text(write_doc(doc, doc_spec(d)), encoding="utf-8")
            out = check_doc(d)
            out["calibration"] = None
            return self.send(200, out)
        if method == "PUT" and action == "report" and is_review(d):
            b = self.body_json()
            venue = exam_venue(d)
            review = b["review"]
            report_path(d).write_text(write_review(review, venue), encoding="utf-8")
            out = check_review(d)
            with LOCK:
                review = parse_review(report_path(d).read_text(encoding="utf-8"), venue)
                cal = record_paper_calibration(d, review, note=b.get("note"))
            out["calibration"] = None
            out["paper_calibration"] = cal
            return self.send(200, out)
        if method == "PUT" and action == "report":
            b = self.body_json()
            rp = report_path(d)
            if "markdown" in b:
                rp.write_text(b["markdown"], encoding="utf-8")
                marks = {k: v.get("mark") for k, v in parse_report(b["markdown"])["criteria"].items()}
            else:
                r = b["report"]
                rp.write_text(write_report(r, exam_scheme(d)), encoding="utf-8")
                marks = {k: v.get("mark") for k, v in r["criteria"].items()}
            if "date_opt_out" in b:
                set_status(d, date_opt_out=bool(b["date_opt_out"]))
            out = check_report(d)
            with LOCK:
                cal = record_calibration(d, marks, note=b.get("note"))
            out["calibration"] = cal
            return self.send(200, out)
        if method == "POST" and action == "export":
            with LOCK:
                if eid in RUNNING:
                    return self.send(409, {"error": "Wait for the examination to finish before exporting."})
            path, problem = (export_review(d) if is_review(d) else export_document(d) if is_document(d)
                             else export_word(d))
            if problem:
                return self.send(400, {"error": problem})
            return self.send(200, {"path": str(path)})
        if method == "POST" and action == "reveal":
            word = report_path(d).with_suffix(".docx")
            subprocess.run(["open", "-R", str(word if word.is_file() else d / st["pdf"])])
            return self.send(200, {"ok": True})
        if method == "POST" and action == "delete":
            with LOCK:
                if eid in RUNNING:
                    return self.send(409, {"error": "stop the run first"})
                trash = Path.home() / ".Trash" / f"Laurea-{eid}"
                shutil.move(str(d), str(trash))
                forget_calibration(eid)
                forget_paper_calibration(eid)
            return self.send(200, {"ok": True, "moved_to": str(trash)})
        self.send(404, {"error": "unknown action"})


def main():
    EXAMS.mkdir(parents=True, exist_ok=True)
    install_examiner()
    ensure_personal_files()
    def alive(pid):
        try:
            os.kill(int(pid), 0)
            return True
        except (OSError, TypeError, ValueError):
            return False

    for d in EXAMS.iterdir():  # a run whose engine and assistant have both stopped cannot resume
        st = status(d) if d.is_dir() else {}
        if st.get("state") == "running" and not (alive(st.get("engine_pid")) or alive(st.get("pid"))):
            set_status(d, state="interrupted", message="The app was closed while this was running. Run it again.")
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    port = srv.server_address[1]
    print(f"PORT={port}", flush=True)
    print(f"Laurea engine on http://{HOST}:{port}", flush=True)
    def stop_assistants():
        processes = [*RUNNING.values(), SKILL_RUN["proc"], *SIGN_IN_PROCESSES.values(),
                     *[p for run in list(CW_RUNS.values()) for p in list(run["procs"])]]
        for proc in processes:
            if proc and proc.poll() is None:
                proc.terminate()

    def terminate(signum, frame):
        stop_assistants()
        sys.exit(0)

    signal.signal(signal.SIGTERM, terminate)
    parent = os.environ.get("DE_PARENT_PID")
    if parent:
        def watchdog():
            import time
            while True:
                time.sleep(2)
                if not alive(parent):
                    with LOCK:
                        stop_assistants()
                    os._exit(0)
        threading.Thread(target=watchdog, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
