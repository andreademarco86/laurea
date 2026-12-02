#!/usr/bin/env python3
"""The abstracts of the works a document cites, so a reader can check that a citation supports what it is cited for.

Usage: python3 cited_abstracts.py <work_dir> [--budget SECONDS]

Reads <work_dir>/refcheck.json (from verify_refs.py) and, for every reference it verified (or found with small
differences), fetches the abstract from OpenAlex: by DOI, by OpenAlex id, or by title. Writes cited-abstracts.md:
each reference's number as the document lists it, the matched record and its abstract. Only the cited works'
identifiers and titles are sent. Requests are paced and cached by scholarly.py. Standard library only.
"""
import json
import os
import re
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scholarly import fetch  # noqa: E402
from verify_refs import sim  # noqa: E402

FIELDS = "display_name,publication_year,authorships,abstract_inverted_index"
ABSTRACT_CHARS = 900


def abstract_from(inverted):
    if not isinstance(inverted, dict):
        return ""
    words = sorted((pos, word) for word, positions in inverted.items() for pos in positions)
    return " ".join(word for _, word in words)


def lookup(record):
    """The OpenAlex work for a verified record: by DOI, by OpenAlex id, else by title (only a close match)."""
    url = (record.get("url") or "").strip()
    title = record.get("title") or ""
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", url, flags=re.I) if "doi.org/" in url.lower() else ""
    if doi:
        body = fetch("https://api.openalex.org/works/doi:" + urllib.parse.quote(doi, safe="/") + "?select=" + FIELDS)
        if body:
            return json.loads(body)
    m = re.search(r"openalex\.org/(W\d+)", url)
    if m:
        body = fetch(f"https://api.openalex.org/works/{m.group(1)}?select={FIELDS}")
        if body:
            return json.loads(body)
    if title:
        body = fetch("https://api.openalex.org/works?" + urllib.parse.urlencode(
            {"search": title, "per-page": "1", "select": FIELDS}))
        hits = (json.loads(body).get("results") or []) if body else []
        if hits and sim(hits[0].get("display_name") or "", title) >= 0.9:
            return hits[0]
    return None


def main():
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    work = args[0]
    budget = float(args[args.index("--budget") + 1]) if "--budget" in args else 120.0
    try:
        with open(os.path.join(work, "refcheck.json"), encoding="utf-8") as f:
            checked = json.load(f)
    except (OSError, ValueError):
        sys.exit("refcheck.json not found: run verify_refs.py first")
    start = time.time()
    found, entries = 0, []
    for r in checked:
        if r.get("status") not in ("verified", "mismatch", "retracted") or not r.get("record"):
            continue
        if time.time() - start > budget:
            break
        try:
            work_record = lookup(r["record"])
        except (ConnectionError, ValueError, KeyError, TypeError):
            work_record = None
        text = abstract_from((work_record or {}).get("abstract_inverted_index"))
        rec = r["record"]
        head = f"[{r['id']}] {rec.get('title') or ''} ({rec.get('year') or 'n.d.'})"
        if r.get("status") == "retracted":
            head += " - RETRACTED"
        if text:
            found += 1
            entries.append(f"{head}\n    Abstract: {text[:ABSTRACT_CHARS].rstrip()}{'…' if len(text) > ABSTRACT_CHARS else ''}")
        else:
            entries.append(f"{head}\n    No abstract available.")
    intro = ("# Abstracts of the cited works\n\nFor checking that a citation supports what the document cites it for. "
             "Numbers are the document's own reference numbers (or positions in its reference list). An abstract shows "
             "a work's main point and is silent on most details, so silence is not evidence of misattribution: flag "
             "only a clear mismatch.\n\n")
    with open(os.path.join(work, "cited-abstracts.md"), "w", encoding="utf-8") as f:
        f.write(intro + "\n\n".join(entries or ["No verified references to look up."]) + "\n")
    print(f"Read the abstracts of {found} cited works - see cited-abstracts.md")


if __name__ == "__main__":
    main()
