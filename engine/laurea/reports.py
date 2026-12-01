"""Dissertation examiner's reports (parse, write, check, export to Word) and dissertation calibration."""
import datetime as dt
import re
import subprocess
from .core import (
    BUNDLED, CALIBRATION, CALIBRATION_HALF_LIFE, CRITERIA, DEFAULT_SCHEME, ENV, HEADER_FIELDS, HISTORY, LEVELS,
    PYTHON, SHRINK_K, SKILL, crit, current_scheme, diss_max, exam_scheme, meta_path, now, read_json, report_path,
    status, write_json,
)


# ---------------------------------------------------------------- report parse / write
def _num(s):
    m = re.search(r"(\d+(?:\.\d+)?)", s or "")
    return float(m.group(1)) if m else None


def _items(block, numbered=False):
    """Collect list items (with continuation lines) from a markdown block."""
    pat = r"^\s*\d+\.\s+(.*)$" if numbered else r"^\s*[-*]\s+(.*)$"
    out = []
    for line in block.splitlines():
        m = re.match(pat, line)
        if m:
            out.append(m.group(1).strip())
        elif out and line.strip() and line.startswith((" ", "\t")):
            out[-1] += " " + line.strip()
    return out


def _sections(md):
    """Report sections keyed by the first word of their title (summary, marking, viva, substantial, minor, declaration)."""
    parts = {}
    heads = list(re.finditer(r"^## \d+\.\s*(.*)$", md, re.M))
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(md)
        word = (h.group(1).split() or [""])[0].lower()
        parts[word] = md[h.end():end]
    return parts


def parse_report(md):
    r = {"header": {}, "criteria": {}, "questions": [], "substantial": [], "corrections": []}
    m = re.search(r'^title:\s*"?(.*?)"?\s*$', md[:300], re.M)
    r["doc_title"] = m.group(1) if m else "MSc Dissertation - Examiner's Report"
    for key, field in HEADER_FIELDS:
        m = re.search(rf"^\|\s*\*\*{re.escape(field)}\*\*\s*\|\s*(.*?)\s*\|\s*$", md, re.M)
        r["header"][key] = m.group(1).strip() if m else ""
    m = re.search(r"^\|\s*\*\*Viva mark\*\*\s*\|\s*(.*?)\s*\|\s*$", md, re.M)
    r["viva"] = _num(m.group(1).split("/")[0]) if m else None
    sec = _sections(md)
    r["summary"] = (sec.get("summary") or "").strip()
    crit = sec.get("marking") or ""
    for k, name, mx in CRITERIA:
        h = re.search(rf"^### \({k}\)[^\n]*?[-–—]\s*(\d+(?:\.\d+)?)\s*/\s*\d+\s*$", crit, re.M)
        if not h:
            r["criteria"][k] = {"mark": None, "strengths": [], "weaknesses": []}
            continue
        rest = crit[h.end():]
        nxt = re.search(r"^### ", rest, re.M)
        block = rest[: nxt.start()] if nxt else rest
        sw = re.split(r"^\*\*Weaknesses\*\*\s*$", block, maxsplit=1, flags=re.M)
        strengths = re.split(r"^\*\*Strengths\*\*\s*$", sw[0], maxsplit=1, flags=re.M)[-1]
        r["criteria"][k] = {"mark": _num(h.group(1)), "strengths": _items(strengths),
                            "weaknesses": _items(sw[1]) if len(sw) > 1 else []}
    qblock = sec.get("viva") or ""
    qs = list(re.finditer(r"^\*\*Q\d+\.\s*(.+?)\*\*\s*(.*)$", qblock, re.M))
    for i, q in enumerate(qs):
        end = qs[i + 1].start() if i + 1 < len(qs) else len(qblock)
        body = qblock[q.end():end]
        item = {"question": q.group(1).strip(), "refs": q.group(2).strip().strip("()"), "why": "", "expected": "", "weak": ""}
        for b in _items(body):
            mm = re.match(r"\*([^*]+?):?\*:?\s*(.*)", b)
            if not mm:
                continue
            label, txt = mm.group(1).lower(), mm.group(2).strip()
            if label.startswith("why"):
                item["why"] = txt
            elif label.startswith("expected"):
                item["expected"] = txt
            elif label.startswith("weak"):
                item["weak"] = txt
        r["questions"].append(item)
    r["substantial"] = _items(sec.get("substantial") or "", numbered=True)
    r["corrections"] = _items(sec.get("minor") or "", numbered=True)
    m = re.search(r"^Date:\s*(.*)$", sec.get("declaration") or "", re.M)
    d = (m.group(1).strip() if m else "")
    r["date"] = "" if re.fullmatch(r"_*", d) else d
    return r


def _fmt(x):
    return f"{x:g}" if isinstance(x, (int, float)) else str(x)


def write_report(r, scheme=None):
    sc = scheme or dict(DEFAULT_SCHEME)
    D, V = diss_max(sc), sc["viva"]

    def one(s):
        return re.sub(r"\s*\n\s*", " ", (s or "").strip())

    marks = {k: (r["criteria"].get(k, {}).get("mark") or 0) for k, _, _ in CRITERIA}
    total = sum(marks.values())
    viva = r.get("viva")
    h = r["header"]
    doc_title = (r.get("doc_title") or "MSc Dissertation - Examiner's Report").replace('"', "'")
    L = ['---', f'title: "{doc_title}"', '---', '', '| | |', '|---|---|']
    for key, field in HEADER_FIELDS:
        L.append(f"| **{field}** | {one(h.get(key, '')).replace('|', '/')} |")
        if key == "examiner":
            pass
    L += [f"| **Recommended dissertation mark** | **{_fmt(total)} / {D}** |",
          f"| **Viva mark** | {'**' + _fmt(viva) + f' / {V}**' if viva is not None else f'______ / {V}'} |",
          f"| **Final mark** | {'**' + _fmt(total + viva) + ' / 100**' if viva is not None else '______ / 100'} |",
          "", "## 1. Summary", "", (r.get("summary") or "").strip(), "", "## 2. Marking scheme", "",
          "| Criterion | Max | Mark |", "|---|:---:|:---:|"]
    for k, name, mx in crit(sc):
        L.append(f"| ({k}) {name} | {mx} | {_fmt(marks[k])} |")
    L += [f"| **Total** | **{D}** | **{_fmt(total)}** |", ""]
    for k, name, mx in crit(sc):
        c = r["criteria"].get(k, {})
        L += [f"### ({k}) {name} - {_fmt(marks[k])}/{mx}", "", "**Strengths**", ""]
        L += [f"- {one(s)}" for s in c.get("strengths", []) if one(s)]
        L += ["", "**Weaknesses**", ""]
        L += [f"- {one(s)}" for s in c.get("weaknesses", []) if one(s)]
        L.append("")
    L += ["## 3. Viva questions", ""]
    for i, q in enumerate([q for q in r.get("questions", []) if one(q.get("question"))], 1):
        refs = one(q.get("refs"))
        L += [f"**Q{i}. {one(q['question'])}**" + (f" ({refs})" if refs else ""), "",
              f"- *Why asked:* {one(q.get('why'))}",
              f"- *Expected / acceptable answer:* {one(q.get('expected'))}",
              f"- *Weak answer:* {one(q.get('weak'))}", ""]
    L += ["## 4. Substantial corrections", ""]
    substantial = [c for c in r.get("substantial", []) if one(c)]
    L += [f"{i}. {one(c)}" for i, c in enumerate(substantial, 1)] or ["None required."]
    L += ["", "## 5. Minor corrections", ""]
    L += [f"{i}. {one(c)}" for i, c in enumerate([c for c in r.get("corrections", []) if one(c)], 1)]
    L += ["", "## 6. Declaration", "", "&nbsp;", "", "Signature: ![Signature](signature.png){width=4.5cm}", "",
          "&nbsp;", "", f"Date: {one(r.get('date')) or '______________________________'}", ""]
    return "\n".join(L)


def check_report(d):
    """Run the report checker. The Word file is produced only when the examiner exports the final report, so any
    earlier one no longer matches and is removed."""
    rp = report_path(d)
    rp.with_suffix(".docx").unlink(missing_ok=True)
    args = [PYTHON, str(BUNDLED / "scripts" / "check_report.py"), str(rp)]
    mp = meta_path(d)
    if mp:
        args += ["--meta", str(mp)]
    chk = subprocess.run(args, capture_output=True, text=True, env=ENV)
    return {"check_ok": chk.returncode == 0, "check": (chk.stdout + chk.stderr).strip(),
            "render_ok": True, "render": ""}


SIGNATURE = SKILL / "templates" / "signature.png"


def export_word(d):
    """Produce the final Word report, after the examiner's review and the viva: it needs the viva mark (so the
    final mark is filled in) and the examiner's signature. Returns (path, None) or (None, message)."""
    rp = report_path(d)
    if not rp.is_file():
        return None, "There is no report to export yet."
    if parse_report(rp.read_text(encoding="utf-8")).get("viva") is None:
        return None, "Add the viva mark after the oral, then export. The Word report includes the viva and final marks."
    if not SIGNATURE.is_file() or SIGNATURE.is_symlink():
        return None, "Add your signature in Settings → General, then export. The Word report is signed."
    out = rp.with_suffix(".docx")
    out.unlink(missing_ok=True)
    r = subprocess.run([PYTHON, str(BUNDLED / "scripts" / "md_to_docx.py"), str(rp), str(out),
                        "--resource-path", str(SIGNATURE.parent)], capture_output=True, text=True, env=ENV, cwd=str(d))
    if r.returncode != 0 or not out.is_file():
        out.unlink(missing_ok=True)
        return None, "The Word report could not be produced: " + (r.stderr or r.stdout).strip()[-400:]
    return out, None


# ---------------------------------------------------------------- calibration
def snapshot_proposal(d):
    """Store Claude's proposed marks (and the raw marks before learned offsets) for this examination."""
    rep_marks = {k: v.get("mark") for k, v in parse_report(report_path(d).read_text(encoding="utf-8"))["criteria"].items()}
    work = meta_path(d).parent if meta_path(d) else None
    pm = read_json(work / "proposed_marks.json", {}) if work else {}
    applied = {k: (pm.get("applied_offsets") or {}).get(k, 0) or 0 for k, _, _ in CRITERIA}
    # trust the report's marks as the proposal; raw = proposal - offsets Claude says it applied
    raw = {k: (rep_marks[k] - applied[k]) if rep_marks.get(k) is not None else None for k, _, _ in CRITERIA}
    write_json(d / "proposed.json", {"proposed": rep_marks, "raw": raw, "applied": applied, "scheme": exam_scheme(d), "at": now()})


def load_proposal(d):
    p = read_json(d / "proposed.json", {})
    if p and "proposed" not in p:  # older format: plain {k: mark}
        p = {"proposed": p, "raw": dict(p), "applied": {k: 0 for k in p}}
    return p


def compute_offsets(entries, level="msc", scheme=None):
    """Learned offsets in marks for `scheme` (default: the current one). Each past adjustment is stored relative
    to the criterion's maximum at the time, so offsets carry over when the examiner changes the weights."""
    sc = scheme or current_scheme()
    inc = [e for e in entries if e.get("include", True) and e.get("level", "msc") == level]
    n = len(inc)
    offs = {}
    support = {}
    today = dt.date.today()
    for k, _, _ in CRITERIA:
        samples = []
        for entry in inc:
            final, raw = entry.get("final", {}).get(k), entry.get("raw", {}).get(k)
            maximum = (entry.get("maxima") or DEFAULT_SCHEME).get(k, DEFAULT_SCHEME[k])
            if final is None or raw is None or maximum <= 0:
                continue
            # Accepting a mark that already included an offset is weak confirmation of that offset: half weight.
            accepted_offset = final == entry.get("proposed", {}).get(k) and final != raw
            try:
                age = max(0, (today - dt.date.fromisoformat(entry.get("date", ""))).days)
            except (ValueError, TypeError):
                age = CALIBRATION_HALF_LIFE
            samples.append((max(-0.20, min(0.20, (final - raw) / maximum)),
                            0.5 ** (age / CALIBRATION_HALF_LIFE) * (0.5 if accepted_offset else 1.0), not accepted_offset))
        # Direction and agreement come only from the examiner's own adjustments.
        independent = [(delta, w) for delta, w, own in samples if own]
        own_weight = sum(w for _, w in independent)
        direction = sum(delta * w for delta, w in independent) / own_weight if own_weight else 0
        agreeing = [w for delta, w in independent if delta * direction > 0]
        agreement = sum(agreeing) / own_weight if own_weight else 0
        ready = len(agreeing) >= 3 and agreement >= 2 / 3
        # Accepted inherited marks then shape the size, but only when they point the same way.
        sized = independent + [(delta, w) for delta, w, own in samples if not own and delta * direction > 0]
        weight = sum(w for _, w in sized)
        mean = sum(delta * w for delta, w in sized) / weight if weight else 0
        learned = max(-0.10, min(0.10, mean * weight / (weight + SHRINK_K))) if ready else 0
        offs[k] = round(learned * sc[k], 1)
        support[k] = {"examples": len(independent), "agreeing": len(agreeing), "ready": ready}
    shifts = [(sum(v or 0 for v in e["final"].values()) - sum(v or 0 for v in e["proposed"].values()))
              / diss_max(e.get("maxima") or DEFAULT_SCHEME) * diss_max(sc) for e in inc]
    return {"level": level, "n": n, "offsets": offs, "support": support, "total": round(sum(offs.values()), 1),
            "dissertation_max": diss_max(sc), "mean_shift_vs_proposal": round(sum(shifts) / n, 1) if n else 0.0}


def calibration_offsets_text(entries, scheme, levels=LEVELS):
    parts = []
    for level, name in levels:
        c = compute_offsets(entries, level, scheme)
        if c["n"] == 0:
            parts.append(f"### {name}\n\nNo {name} examinations recorded yet: apply no offsets.")
            continue
        rows = "\n".join(f"| ({k}) {cname} (/{mx}) | {c['offsets'][k]:+.1f} |" for k, cname, mx in crit(scheme))
        parts.append(f"### {name}\n\nLearned from repeated, consistent examiner mark decisions among {c['n']} {name} examination(s), "
                     f"with more weight for recent decisions. Offsets are in marks for the current marking scheme. "
                     f"If this examination uses different weights, scale each offset by (this examination's maximum / the maximum shown). "
                     f"Add these to your raw marks:\n\n"
                     f"| Criterion | Offset |\n|---|---:|\n{rows}\n| **Total** | **{c['total']:+.1f} / {c['dissertation_max']}** |")
    return "\n\n".join(parts)


def write_calibration_notes(entries):
    off_txt = calibration_offsets_text(entries, current_scheme())
    lines = []
    for e in sorted(entries, key=lambda e: e["date"]):
        if not e.get("include", True):
            continue
        ch = ", ".join(f"({k}) {_fmt(e['proposed'].get(k))}->{_fmt(e['final'].get(k))}" for k, _, _ in CRITERIA
                       if e["proposed"].get(k) != e["final"].get(k)) or "no changes"
        note = f" | {e['note']}" if e.get("note") else ""
        lines.append(f"- {e['date']} | {e.get('level', 'msc').upper()} | {e.get('label', '')} | {ch} | "
                     f"total {_fmt(sum(v or 0 for v in e['proposed'].values()))}"
                     f"->{_fmt(sum(v or 0 for v in e['final'].values()))}{note}")
    hist_txt = "\n".join(lines) or "- (none yet)"
    txt = CALIBRATION.read_text(encoding="utf-8") if CALIBRATION.exists() else (
        "# Calibration notes (examiner's own)\n\nWritten by the Laurea app each time the examiner saves a report "
        "(do not edit by hand).\nPersonal data: not tracked in git. The examiner's hand-written rules live in house-preferences.md.\n")

    def put(txt, tag, body, heading):
        b, e = f"<!-- auto:{tag}:begin -->", f"<!-- auto:{tag}:end -->"
        if b in txt and e in txt:
            return txt[: txt.index(b) + len(b)] + "\n" + body + "\n" + txt[txt.index(e):]
        return txt.rstrip("\n") + f"\n\n## {heading}\n\n{b}\n{body}\n{e}\n"

    txt = put(txt, "offsets", off_txt, "Learned offsets")
    txt = put(txt, "history", hist_txt, "Past adjustments")
    if not CALIBRATION.exists() or CALIBRATION.read_text(encoding="utf-8") != txt:
        CALIBRATION.write_text(txt, encoding="utf-8")


def record_calibration(d, final_marks, note=None, include=None):
    prop = load_proposal(d)
    if not prop or any(final_marks.get(k) is None for k, _, _ in CRITERIA):
        return None
    entries = read_json(HISTORY, [])
    e = next((x for x in entries if x["exam_id"] == d.name), None)
    if e is None:
        e = {"exam_id": d.name, "include": True}
        entries.append(e)
    try:
        h = parse_report(report_path(d).read_text(encoding="utf-8"))["header"]
        e["label"] = (h.get("student") or "") + (f" - {h['title'][:60]}" if h.get("title") else "")
    except Exception:
        pass
    e["level"] = status(d).get("level", "msc")
    if "date" not in e or e.get("final") != final_marks:
        e["date"] = dt.date.today().isoformat()
    e.update(proposed=prop["proposed"], raw=prop["raw"],
             applied=prop.get("applied", {}), final=final_marks, maxima=exam_scheme(d))
    if note is not None:
        e["note"] = note.strip()
    if include is not None:
        e["include"] = include
    write_json(HISTORY, entries)
    write_calibration_notes(entries)
    return compute_offsets(entries, e["level"], exam_scheme(d))


def forget_calibration(eid):
    entries = [x for x in read_json(HISTORY, []) if x["exam_id"] != eid]
    write_json(HISTORY, entries)
    write_calibration_notes(entries)
