#!/usr/bin/env python3
"""Search the published literature for work related to a document, for judging how new it is.

Usage: python3 search_literature.py <work_dir> <queries.json> [--title TITLE] [--budget SECONDS]

queries.json: ["spiking neural network dedispersion", "real-time fast radio burst search", ...] - short topic searches,
never text from the document. Each search goes to OpenAlex (the most relevant works, and the most relevant of the last
three years) and to arXiv (the most relevant preprints). Only the search terms are sent.

Results accumulate in <work_dir>/related.json across calls (a second round of searches adds to the first), and
<work_dir>/related.md is rewritten each time: the works the document does not cite, most relevant first, with their
abstracts, then the cited works the search also found. Works the document cites are recognised from references.json
(extract_refs.py), by DOI, arXiv id or title; a work whose title matches --title (the document itself, as a preprint)
is left out. Prints a one-line summary. Standard library only; uses the system curl.
"""
import datetime as dt
import json
import math
import os
import re
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scholarly import fetch  # noqa: E402  (polite, paced and cached requests)
from verify_refs import contained, norm, sim  # noqa: E402  (the reference check's matching)

ATOM = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
OPENALEX_FIELDS = "id,doi,display_name,publication_year,authorships,primary_location,cited_by_count,abstract_inverted_index,type"
STOP = {"a", "an", "the", "of", "for", "and", "in", "on", "with", "to", "by", "using", "via", "from", "at", "as"}
MAX_LISTED = 30
ABSTRACT_CHARS = 700


def abstract_from(inverted):
    if not isinstance(inverted, dict):
        return ""
    words = sorted((pos, word) for word, positions in inverted.items() for pos in positions)
    return " ".join(word for _, word in words)


def openalex(query, recent=False):
    params = {"search": query, "per-page": "6" if recent else "10", "select": OPENALEX_FIELDS}
    if recent:
        params["filter"] = f"from_publication_date:{dt.date.today().year - 3}-01-01"
    body = fetch("https://api.openalex.org/works?" + urllib.parse.urlencode(params))
    out = []
    for w in (json.loads(body).get("results") or []) if body else []:
        if w.get("type") in ("paratext", "dataset", "erratum", "retraction", "peer-review"):
            continue
        loc = w.get("primary_location") or {}
        out.append({
            "title": re.sub(r"<[^>]+>", "", w.get("display_name") or "").strip(),
            "year": w.get("publication_year"),
            "authors": [(a.get("author") or {}).get("display_name", "") for a in (w.get("authorships") or [])][:8],
            "venue": ((loc.get("source") or {}).get("display_name") or ""),
            "doi": (w.get("doi") or "").replace("https://doi.org/", "").lower(),
            "arxiv": "",
            "cited_by": w.get("cited_by_count") or 0,
            "abstract": abstract_from(w.get("abstract_inverted_index")),
            "source": "OpenAlex",
        })
    return out


def arxiv(query):
    words = [w for w in re.findall(r"[\w\-]+", query.lower()) if w not in STOP]
    if not words:
        return []
    search = " AND ".join(f"all:{w}" for w in words[:8])
    body = fetch("https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
        {"search_query": search, "start": "0", "max_results": "8", "sortBy": "relevance"}))
    if not body:
        return []
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return []
    out = []
    for e in root.findall("a:entry", ATOM):
        ident = (e.findtext("a:id", "", ATOM) or "").rsplit("/abs/", 1)[-1]
        out.append({
            "title": re.sub(r"\s+", " ", e.findtext("a:title", "", ATOM)).strip(),
            "year": int((e.findtext("a:published", "", ATOM) or "0")[:4] or 0) or None,
            "authors": [a.findtext("a:name", "", ATOM) for a in e.findall("a:author", ATOM)][:8],
            "venue": (e.findtext("arxiv:journal_ref", "", ATOM) or "arXiv").strip(),
            "doi": (e.findtext("arxiv:doi", "", ATOM) or "").lower(),
            "arxiv": re.sub(r"v\d+$", "", ident),
            "cited_by": None,
            "abstract": re.sub(r"\s+", " ", e.findtext("a:summary", "", ATOM)).strip(),
            "source": "arXiv",
        })
    return out


def search(query):
    """[(weight, work)] for one search, from every source; a source that fails or refuses adds nothing. A work's
    weight falls with its rank, and counts most from the main relevance list, then arXiv, then the recent list."""
    found = []
    for share, source in ((1.0, lambda: openalex(query)), (0.5, lambda: openalex(query, recent=True)),
                          (0.7, lambda: arxiv(query))):
        try:
            found += [(share / (rank + 1), w) for rank, w in enumerate(source())]
        except (ConnectionError, ValueError, KeyError, TypeError, ET.ParseError):
            continue
    return found


def same(a, b):
    if a.get("doi") and a.get("doi") == b.get("doi"):
        return True
    if a.get("arxiv") and a.get("arxiv") == b.get("arxiv"):
        return True
    return bool(a.get("title")) and sim(a["title"], b.get("title")) >= 0.93


def cited_in(work, refs):
    """The id of the reference in the document that is this work, or None."""
    for r in refs:
        if work.get("doi") and (r.get("doi") or "").lower() == work["doi"]:
            return r.get("id")
        if work.get("arxiv") and r.get("arxiv") and r["arxiv"] in work["arxiv"]:
            return r.get("id")
        if r.get("title") and sim(r["title"], work["title"]) >= 0.9:
            return r.get("id")
        if contained(work["title"], r.get("raw")) >= 0.9 and len(norm(work["title"]).split()) >= 4:
            return r.get("id")
    return None


def merge(works, query, found):
    for weight, w in found:
        if not w.get("title"):
            continue
        match = next((x for x in works if same(x, w)), None)
        if match is None:
            match = dict(w, queries=[], score=0.0)
            works.append(match)
        else:  # keep the published record's details, and the arXiv id
            for k in ("doi", "arxiv", "venue", "abstract", "cited_by"):
                if not match.get(k) or (k == "venue" and match[k] == "arXiv" and w.get(k)):
                    match[k] = w.get(k) or match.get(k)
        if query not in match["queries"]:
            match["queries"].append(query)
        match["score"] = round(match["score"] + weight, 3)


def describe(w):
    names = [a for a in w.get("authors") or [] if a]
    who = (names[0].split()[-1] + (" et al." if len(names) > 2 else f" and {names[1].split()[-1]}" if len(names) == 2 else "")) if names else "Unknown authors"
    ids = []
    if w.get("doi"):
        ids.append(f"doi:{w['doi']}")
    if w.get("arxiv"):
        ids.append(f"arXiv:{w['arxiv']}")
    extra = f" · cited {w['cited_by']} times" if isinstance(w.get("cited_by"), int) else ""
    venue = f" {w['venue']}." if w.get("venue") else ""
    return f"{who} ({w.get('year') or 'n.d.'}). {w['title']}.{venue} {' / '.join(ids)}{extra}".strip()


def write_markdown(work_dir, data):
    works = data["works"]
    def standing(w):  # found by more searches first; then relevance, with a little weight for being well cited
        return -len(w["queries"]), -(w["score"] + min(0.6, math.log10(1 + (w.get("cited_by") or 0)) * 0.2))
    uncited = sorted((w for w in works if not w.get("cited")), key=standing)
    cited = [w for w in works if w.get("cited")]
    lines = ["# Related work found by Laurea's literature search", "",
             f"Searched OpenAlex and arXiv on {data['date']} for: " + "; ".join(f'"{q}"' for q in data["queries"]) + ".",
             "Only these search terms were sent, never text from the document.", "",
             "These are candidates, not verdicts. Read a work's abstract before relying on it, and use only what the "
             "abstract shows: a title alone does not show what a paper did. A work found by several searches is more "
             "likely to be close. Refer to a work here by its number (R1, R2, …) in your notes, and by authors and year "
             "in the review.", ""]
    if not works:
        lines += ["The searches found nothing, or the databases could not be reached. Judge the related work from the "
                  "document and your knowledge of the field, and say so."]
    lines += ["## Not cited by the document, most relevant first", ""]
    for i, w in enumerate(uncited[:MAX_LISTED], 1):
        lines.append(f"R{i}. {describe(w)} · found by: " + ", ".join(f'"{q}"' for q in w["queries"]))
        if w.get("abstract"):
            text = w["abstract"][:ABSTRACT_CHARS].rstrip() + ("…" if len(w["abstract"]) > ABSTRACT_CHARS else "")
            lines.append(f"    Abstract: {text}")
        lines.append("")
    if not uncited:
        lines += ["None.", ""]
    if cited:
        lines += ["## Cited by the document, and found by the search", ""]
        lines += [f"- {describe(w)} (reference [{w['cited']}])" for w in cited[:20]]
        lines.append("")
    with open(os.path.join(work_dir, "related.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines).rstrip() + "\n")
    return len(uncited), len(cited)


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        sys.exit(__doc__)
    work_dir, queries_file = args[0], args[1]
    title = args[args.index("--title") + 1] if "--title" in args else ""
    budget = float(args[args.index("--budget") + 1]) if "--budget" in args else 90.0
    with open(queries_file, encoding="utf-8") as f:
        queries = [q for q in json.load(f) if isinstance(q, str) and q.strip()]
    path = os.path.join(work_dir, "related.json")
    data = {"date": dt.date.today().isoformat(), "queries": [], "works": []}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    refs = []
    if os.path.exists(os.path.join(work_dir, "references.json")):
        with open(os.path.join(work_dir, "references.json"), encoding="utf-8") as f:
            refs = json.load(f)
    queries = [q for q in queries if q not in data["queries"]]
    start = time.time()
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [(q, pool.submit(search, q)) for q in queries]
        for q, fut in futures:
            left = budget - (time.time() - start)
            try:
                found = fut.result(timeout=max(left, 1))
            except Exception:
                found = []
            merge(data["works"], q, found)
            data["queries"].append(q)
    data["works"] = [w for w in data["works"] if not (title and sim(w["title"], title) >= 0.9)]  # the document itself
    for w in data["works"]:
        w["cited"] = cited_in(w, refs)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    uncited, cited = write_markdown(work_dir, data)
    print(f"Found {uncited} related works the document does not cite, and {cited} it cites - see related.md")


if __name__ == "__main__":
    main()
