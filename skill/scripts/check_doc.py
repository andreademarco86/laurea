#!/usr/bin/env python3
"""Structural checks for a corrections report (templates/corrections-report.md) or supervision feedback
(templates/supervision-feedback.md).

Usage: python3 check_doc.py <document.md> --kind corrections|supervision [--round N]
                            [--previous <examiner_report.md>] [--meta <work_dir>/meta.json]
For a corrections report, --previous is the examiner's report whose required corrections (S1…, C1…) it checks.
Exit code 1 if any ERROR is found; WARNINGs should be reviewed but do not fail.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from page_labels import repair_labels  # noqa: E402
from writing_checks import filler, long_sentences, process_mentions, stiff  # noqa: E402

PAGE_REF = re.compile(r"(?<![A-Za-z])pp?\.[ \t]?((?:\d{1,4}|[ivxlc]{1,7})(?:[ \t]?[-–][ \t]?(?:\d{1,4}|[ivxlc]{1,7}))?)(?![\w])", re.I)
LOCATION = re.compile(r"§\s?\d|(?<![A-Za-z])pp?\.\s?\d|\b(?:Table|Fig(?:ure)?\.?|Eq(?:uation)?\.?|Appendix|Section|Chapter|Ch\.)\s?[A-Z]?\d", re.I)
STATUS = re.compile(r"^\((S|C)(\d+)\)\s*\**(Done|Partly done|Not done)\b", re.I)

LAYOUT = {
    "corrections": {
        "header": ["Student name", "Dissertation title", "Degree", "Institution", "Examiner", "Outcome"],
        "sections": ["Summary", "Substantial corrections", "Minor corrections", "New issues",
                     "Further corrections required", "Declaration"],
    },
    "supervision": {
        "header": ["Student", "Draft", "Degree", "Version", "Supervisor"],
        "sections": ["Where the draft stands", "Priorities for the next draft", "Comments by section", "Line edits",
                     "Questions for our next meeting"],
    },
}
OUTCOMES = ("Corrections accepted", "Further corrections required")


def section(text, title):
    m = re.search(rf"^## \d+\.\s*{re.escape(title)}\s*$", text, re.M | re.I)
    if not m:
        return None
    nxt = re.search(r"^## ", text[m.end():], re.M)
    return text[m.end(): m.end() + nxt.start()] if nxt else text[m.end():]


def numbered(block):
    """Numbered items, with their continuation lines."""
    items, cur = [], None
    for line in (block or "").splitlines():
        m = re.match(r"^\s*\d+\.\s+(.*)$", line)
        if m:
            cur = m.group(1).strip()
            items.append(cur)
        elif cur is not None and line.strip():
            items[-1] += " " + line.strip()
    return items


def header(text, field):
    m = re.search(rf"^\|\s*\*\*{re.escape(field)}\*\*\s*\|\s*(.*?)\s*\|\s*$", text, re.M)
    return m.group(1).strip() if m else None


def words(text):
    return len(re.findall(r"[A-Za-z0-9][\w'’.%/-]*", re.sub(r"[*_`#>]", " ", text or "")))


def required_corrections(path):
    """How many substantial and minor corrections the examiner's report requires."""
    with open(path, encoding="utf-8") as f:
        report = f.read()
    def count(title):
        block = section(report, title)
        return 0 if block is None else len(numbered(block))
    return count("Substantial corrections"), count("Minor corrections")


def check_corrections(text, args, errors, warnings):
    outcome = header(text, "Outcome") or ""
    if outcome not in OUTCOMES:
        errors.append(f"Outcome is '{outcome}'; use one of: {', '.join(OUTCOMES)}")
    seen = {"S": {}, "C": {}}
    for title, letter in (("Substantial corrections", "S"), ("Minor corrections", "C")):
        for item in numbered(section(text, title)):
            m = STATUS.match(item)
            if not m or m.group(1).upper() != letter:
                errors.append(f"{title.lower()}: each item starts with ({letter}N) and its status (Done, Partly done "
                              f"or Not done): {item[:70]}...")
                continue
            n = int(m.group(2))
            if n in seen[letter]:
                errors.append(f"({letter}{n}) is checked twice")
            seen[letter][n] = m.group(3).capitalize()
            if not LOCATION.search(item) and m.group(3).lower() != "not done":
                warnings.append(f"({letter}{n}) does not say where the change is (§, page, table or figure)")
    if "--previous" in args:
        substantial, minor = required_corrections(args[args.index("--previous") + 1])
        for letter, total in (("S", substantial), ("C", minor)):
            missing = [f"{letter}{i}" for i in range(1, total + 1) if i not in seen[letter]]
            extra = [f"{letter}{i}" for i in seen[letter] if i > total]
            if missing:
                errors.append("required corrections not checked: " + ", ".join(missing))
            if extra:
                errors.append("checked corrections the examiner's report does not have: " + ", ".join(extra))
    open_substantial = [f"S{n}" for n, s in seen["S"].items() if s != "Done"]
    further = numbered(section(text, "Further corrections required"))
    if outcome == "Corrections accepted" and open_substantial:
        errors.append(f"the corrections are accepted, but {', '.join(open_substantial)} not done; accept only when "
                      "every substantial correction is done")
    if outcome == "Further corrections required" and not further:
        errors.append("further corrections are required, but none are listed under 'Further corrections required'")
    if outcome == "Corrections accepted" and further:
        warnings.append("the corrections are accepted, but further corrections are listed; one of them is wrong")
    summary = section(text, "Summary") or ""
    n = words(summary)
    if not 60 <= n <= 230:
        warnings.append(f"summary has {n} words; write 80-200")
    if PAGE_REF.search(summary) or "§" in summary:
        warnings.append("the summary has page or section references; they belong in the items below")
    if re.search(r"\b(?:\d+\s*/\s*(?:90|100)|marks?\b|grade\b)", summary, re.I):
        warnings.append("the summary mentions marks or grades; the mark agreed at the viva stands, so leave it out")
    if len(numbered(section(text, "New issues"))) > 5:
        warnings.append("more than five new issues; keep the ones the corrections actually introduced")


def check_supervision(text, args, errors, warnings):
    rnd = int(args[args.index("--round") + 1]) if "--round" in args else 1
    overview = section(text, "Where the draft stands") or ""
    n = words(overview)
    if not 80 <= n <= 280:
        warnings.append(f"'Where the draft stands' has {n} words; write 100-250")
    if rnd > 1 and not (section(text, "Since the last draft") or "").strip():
        errors.append("this is a later draft: say what improved and what is still open in a 'Since the last draft' section")
    priorities = numbered(section(text, "Priorities for the next draft"))
    if not 3 <= len(priorities) <= 5:
        warnings.append(f"{len(priorities)} priorities; give three to five, most important first")
    edits = numbered(section(text, "Line edits"))
    if len(edits) > 20:
        warnings.append(f"{len(edits)} line edits; keep the fifteen that matter most")
    questions = numbered(section(text, "Questions for our next meeting"))
    if not 2 <= len(questions) <= 4:
        warnings.append(f"{len(questions)} questions for the meeting; two to four is usual")
    body = re.sub(r"^\|.*$", "", text, flags=re.M)
    grades = sorted({m.group(0).strip() for m in re.finditer(
        r"\b(?:grade[sd]?|marks?|marked|percent|\d{1,3}\s?%|distinction|merit|first[- ]class|2:[12]|upper second|"
        r"lower second|pass mark)\b", body, re.I)})
    if grades:
        warnings.append("the feedback seems to give a mark or grade (" + ", ".join(grades[:5]) + "); keep the indicative "
                        "grade for the supervisor's notes only")
    if not re.search(r"\byou(?:r)?\b", overview, re.I):
        warnings.append("write 'Where the draft stands' to the student ('you', 'your draft')")


def main():
    args = sys.argv[1:]
    if not args or "--kind" not in args:
        sys.exit(__doc__)
    path, kind = args[0], args[args.index("--kind") + 1]
    if kind not in LAYOUT:
        sys.exit(f"unknown kind {kind}")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    errors, warnings = [], []
    left = re.findall(r"\{\{[^}]*\}\}", text)
    if left:
        errors.append(f"{len(left)} unfilled template placeholder(s), e.g. {left[0][:60]}")
    for field in LAYOUT[kind]["header"]:
        if header(text, field) is None:
            errors.append(f"header row '{field}' missing")
    for title in LAYOUT[kind]["sections"]:
        if section(text, title) is None:
            errors.append(f"section '## N. {title}' missing")
    (check_corrections if kind == "corrections" else check_supervision)(text, args, errors, warnings)

    body = re.sub(r"^(?:\||#).*$", "", text, flags=re.M)
    hits = filler(body)
    if hits:
        warnings.append("filler/AI-sounding phrasing, rewrite plainly: " + ", ".join(f"'{k}' x{v}" for k, v in hits.items()))
    plain = stiff(body)
    if plain:
        warnings.append("stiff phrasing, say it plainly (see references/writing.md): " + "; ".join(f"{k} (x{v})" for k, v in plain.items()))
    process = process_mentions(body, ["panel", "chair", "readers", "reviewers", "examiners", "three readers"])
    if process:
        warnings.append("the document refers to a process behind it (" + ", ".join(process) + "); write in your own voice")
    long_s = long_sentences(body)
    if long_s:
        warnings.append(f"{len(long_s)} sentence(s) over 40 words, e.g. '{long_s[0][:80]}...'")

    if "--meta" in args:
        with open(args[args.index("--meta") + 1], encoding="utf-8") as f:
            meta = json.load(f)
        labels = meta.get("page_labels", [])
        if meta.get("label_source") == "heuristic-from-text":
            labels = repair_labels([str(l) for l in labels])
        labels = {str(l).lower() for l in labels if l}
        bad = set()
        for m in PAGE_REF.finditer(text):
            for part in re.split(r"[ \t]?[-–][ \t]?", m.group(1)):
                if labels and part.lower() not in labels:
                    bad.add(part)
        if bad:
            errors.append("cited pages not found among the PDF's printed page numbers: " + ", ".join(sorted(bad)))

    for w in warnings:
        print("WARNING:", w)
    for e in errors:
        print("ERROR:", e)
    print("OK" if not errors else f"{len(errors)} error(s)")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
