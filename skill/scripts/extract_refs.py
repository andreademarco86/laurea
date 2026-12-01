#!/usr/bin/env python3
"""Find the reference list in a document's extracted text and split it into references, for verify_refs.py.

Usage: python3 extract_refs.py <work_dir>

Reads <work_dir>/pages.txt (from extract_pdf.py) and writes <work_dir>/references.json:
  [{"id": "1", "raw": "the reference as printed", "title": "...", "authors": [...], "year": 2021,
    "doi": "...", "arxiv": "...", "type": "article|web|software"}, ...]
Titles are a best guess; verify_refs.py also matches on the whole reference, so a missing title is fine.
Works on this Mac only; standard library only. Prints the number of references found.
"""
import json
import os
import re
import sys

HEADING = re.compile(r"^\s*(?:(?:chapter\s+)?\d+(?:\.\d+)*\.?\s+)?(references|bibliography|works cited|literature cited|"
                     r"references and notes|reference list|cited literature)\s*:?\s*$", re.I)
END = re.compile(r"^\s*(?:appendix|appendices|annex|supplementary (?:material|information)|acknowledg(?:e)?ments?|"
                 r"author contributions|data availability)\b", re.I)
PAGE_HEADER = re.compile(r"^===== \[PDF p\.\d+ \| printed p\.[^\]]+\] =====$")
NUMBERED = re.compile(r"^\s*(?:\[(\d{1,4})\]|(\d{1,4})\.\s|\((\d{1,4})\)\s)")
AUTHOR_START = re.compile(r"^\s*(?:[A-Z][\w'’\-]+(?:\s[A-Z][\w'’\-]+)?,\s+(?:[A-Z]\.|[A-Z][a-z]+)|"
                          r"[A-Z][\w'’\-]+\s+[A-Z]\.(?:\s?[A-Z]\.)*[,\s]|[A-Z][\w'’\-]+\s+et al\.)")
YEAR = re.compile(r"\b((?:19|20)\d{2})[a-z]?\b")
DOI = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>]+)", re.I)
ARXIV = re.compile(r"(?:arxiv[:\s]*|arxiv\.org/(?:abs|pdf)/)(\d{4}\.\d{4,5})(?:v\d+)?", re.I)


def reference_block(text):
    """The text after the last references heading that is followed by a list, up to an appendix or the end."""
    lines = [l for l in text.splitlines() if not PAGE_HEADER.match(l.strip())]
    starts = [i for i, l in enumerate(lines) if HEADING.match(l) and len(l.strip()) < 60]
    for start in reversed(starts):
        body = []
        for line in lines[start + 1:]:
            if END.match(line) and len(line.strip()) < 80 and body:
                break
            body.append(line)
        if len(YEAR.findall("\n".join(body))) >= 3:
            return body
    return []


def split_entries(lines):
    lines = [l.rstrip() for l in lines if l.strip() and not re.fullmatch(r"\s*\d{1,4}\s*", l)]
    numbered = sum(1 for l in lines if NUMBERED.match(l))
    entries, cur = [], []
    for line in lines:
        starts_new = NUMBERED.match(line) if numbered >= 3 else (
            AUTHOR_START.match(line) and cur and YEAR.search(" ".join(cur)))
        if starts_new and cur:
            entries.append(cur)
            cur = []
        cur.append(line.strip())
    if cur:
        entries.append(cur)
    out = []
    for e in entries:
        text = ""
        for part in e:
            text = text[:-1] + part if text.endswith("-") and part[:1].islower() else (text + " " + part).strip()
        if len(text) >= 25:
            out.append(text)
    return out[:400]


def title_of(raw, year):
    quoted = re.search(r"[“\"]([^”\"]{12,300})[”\"]", raw)
    if quoted and len(quoted.group(1).split()) >= 3:
        return quoted.group(1).strip().rstrip(",.")
    colon = re.match(r"^(.{5,250}?[A-Z]\.,?):\s+(.+?)(?:\.\s|\?\s|$)", raw)  # Authors: Title. Venue (Springer, LNCS)
    if colon and len(colon.group(2).split()) >= 3:
        return colon.group(2).strip()
    if year:  # APA-like: Authors (Year). Title. Venue
        m = re.search(rf"\(\s*{year}[a-z]?\s*\)\.?\s*(.+?)(?:\.\s|\?\s|$)", raw)
        if m and len(m.group(1).split()) >= 3:
            return m.group(1).strip()
    return ""


def authors_of(raw):
    head = re.split(r"\(\s*(?:19|20)\d{2}|[“\"]|\.\s[A-Z][a-z]+\s[a-z]", raw, maxsplit=1)[0]
    names = re.findall(r"([A-Z][\w'’\-]+),\s+(?:[A-Z]\.|[A-Z][a-z]+)", head)
    if not names:
        names = re.findall(r"(?:[A-Z]\.\s?)+([A-Z][\w'’\-]+)", head)
    return names[:6]


def parse(raw, i):
    raw = NUMBERED.sub("", raw, count=1).strip()
    year = YEAR.search(raw)
    year = int(year.group(1)) if year else None
    doi = DOI.search(raw)
    doi = doi.group(1).rstrip(".,;)") if doi else ""
    arxiv = ARXIV.search(raw)
    kind = "article"
    if not doi and re.search(r"https?://|www\.", raw):
        kind = "software" if re.search(r"github\.com|gitlab|pypi\.org|zenodo", raw, re.I) else "web"
        if year and re.search(r"\b(?:proceedings|journal|conference|trans\.|transactions|vol\.|pp\.)", raw, re.I):
            kind = "article"
    return {"id": str(i), "raw": raw[:600], "title": title_of(raw, year), "authors": authors_of(raw), "year": year,
            "doi": doi, "arxiv": arxiv.group(1) if arxiv else "", "type": kind}


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    work = sys.argv[1]
    with open(os.path.join(work, "pages.txt"), encoding="utf-8", errors="replace") as f:
        text = f.read()
    refs = [parse(raw, i) for i, raw in enumerate(split_entries(reference_block(text)), 1)]
    with open(os.path.join(work, "references.json"), "w", encoding="utf-8") as f:
        json.dump(refs, f, indent=2, ensure_ascii=False)
    print(len(refs))


if __name__ == "__main__":
    main()
