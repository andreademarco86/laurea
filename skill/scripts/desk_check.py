#!/usr/bin/env python3
"""Facts for a pre-submission desk check of a paper against its target venue: length, anonymity and required
statements. It reports what it finds, with pages; the reviewer decides what matters and writes "Before you submit".

Usage: python3 desk_check.py <work_dir> --venue <venue.json>

Reads <work_dir>/pages.txt (from extract_pdf.py) and writes <work_dir>/desk.md:
- Length: the PDF page where the references start, against the venue's page limit (venue.json "submission").
- Anonymity (double-anonymous venues only): author-like lines, email addresses and affiliations on the first page;
  self-references such as "our previous work"; acknowledgements or funding; links to personal repositories.
- Required statements: each one the venue lists (e.g. a checklist or a Limitations section), found or not, and for
  journals a data availability statement, which most journals expect.
Text extraction cannot see layout, so every finding is a pointer to check, not a verdict. Standard library only.
"""
import json
import os
import re
import sys

PAGE = re.compile(r"^===== \[PDF p\.(\d+) \| printed p\.([^\]]+)\] =====$", re.M)
REFERENCES = re.compile(r"^\s*(?:\d+\.?\s+)?(references|bibliography|works cited|literature cited)\s*$", re.I | re.M)
SELF = re.compile(r"\b(our (?:previous|prior|earlier|recent) (?:work|paper|study|studies|results)|"
                  r"in our (?:previous|prior|earlier) (?:work|paper)|we (?:previously|have previously) (?:shown|proposed|"
                  r"presented|introduced|reported|developed|described)|(?:as|which) we (?:showed|proposed|reported) in)\b", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
AFFILIATION = re.compile(r"\b(University|Universit[àa]|Institute|Department|Dept\.|Laborator(?:y|ies)|College|"
                         r"Observatory|Inc\.|Ltd|GmbH|Corporation|Research Center|Centre)\b")
ACKS = re.compile(r"^\s*(?:\d+\.?\s+)?(acknowledge?ments?|funding|financial support)\s*$", re.I | re.M)
REPO = re.compile(r"(?:https?://)?(?:www\.)?(github\.com|gitlab\.com|bitbucket\.org|huggingface\.co)/([\w.-]+)(?:/[\w.-]+)?", re.I)
ANONYMOUS_REPO = re.compile(r"anonymous\.4open\.science|anonymous|anon[-_]", re.I)
DATA_AVAILABILITY = re.compile(r"^\s*(?:\d+\.?\s+)?(data availability|data and code availability|availability of data)", re.I | re.M)


def pages(text):
    """[(pdf_page, printed_label, text)] from pages.txt."""
    marks = list(PAGE.finditer(text))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.append((int(m.group(1)), m.group(2).strip(), text[m.end():end]))
    return out


def length_facts(doc, submission):
    lines = []
    start = None
    for pdf, label, body in doc:
        m = None
        for m in REFERENCES.finditer(body):
            pass  # the last references heading on the page
        if m:
            before = body[:m.start()].strip()
            start = (pdf, label, len(before.splitlines()), len(body.strip().splitlines()))
            break
    total = len(doc)
    if start is None:
        lines.append(f"- No references heading found; the PDF has {total} pages.")
    else:
        pdf, label, above, page_lines = start
        whole = pdf - 1
        share = above / max(page_lines, 1)
        lines.append(f"- The references start on PDF page {pdf} (printed p. {label}), "
                     f"{'at the top of the page' if share < 0.15 else f'about {round(share * 100)}% of the way down'}: "
                     f"the text before them fills about {whole + share:.1f} pages. The PDF has {total} pages in all.")
    pages_allowed = (submission or {}).get("pages")
    if pages_allowed and start is not None:
        used = start[0] - 1 + start[2] / max(start[3], 1)
        verdict = ("over the limit" if used > pages_allowed + 0.05 else
                   "at the limit" if used > pages_allowed - 0.25 else "within the limit")
        lines.append(f"- Limit: {submission.get('limit')} By this count the main text is {verdict}. Check it in the PDF: "
                     "sections the venue does not count (for example a Limitations or ethics statement) may sit before "
                     "the references.")
    elif submission and submission.get("limit"):
        lines.append(f"- Limit: {submission['limit']}")
    else:
        lines.append("- The venue list gives no page limit for this venue; check the current call for papers or author "
                     "instructions.")
    return lines


def anonymity_facts(doc):
    lines = []
    first = doc[0][2] if doc else ""
    head = "\n".join(first.strip().splitlines()[:25])
    emails = EMAIL.findall(head)
    affiliations = sorted({m.group(1) for m in AFFILIATION.finditer(head)})
    if emails:
        lines.append(f"- Email addresses on the first page: {len(emails)}.")
    if affiliations:
        lines.append("- Affiliation words on the first page: " + ", ".join(affiliations) + ".")
    if re.search(r"\banonymous\b", head, re.I):
        lines.append("- The first page names the authors as anonymous.")
    for pdf, label, body in doc:
        for m in SELF.finditer(body):
            snippet = re.sub(r"\s+", " ", body[max(0, m.start() - 60):m.end() + 60]).strip()
            lines.append(f"- Self-reference, PDF p. {pdf} (p. {label}): \"…{snippet}…\"")
        for m in ACKS.finditer(body):
            lines.append(f"- An '{m.group(1)}' section, PDF p. {pdf} (p. {label}).")
        for m in REPO.finditer(body):
            if not ANONYMOUS_REPO.search(m.group(0)):
                lines.append(f"- A repository link that may identify the authors, PDF p. {pdf}: {m.group(0)}")
    return lines[:25] or ["- No signs of the authors' identity found in the text."]


def statement_facts(doc, venue):
    text = "\n".join(body for _, _, body in doc)
    lines = []
    for need in (venue.get("submission") or {}).get("required") or []:
        found = re.search(need.get("match") or re.escape(need.get("name", "")), text, re.I | re.M)
        lines.append(f"- {need.get('name')}: {'found' if found else 'NOT FOUND'}. {need.get('why', '')}".rstrip())
    if venue.get("kind") == "journal":
        found = DATA_AVAILABILITY.search(text)
        lines.append(f"- Data availability statement: {'found' if found else 'not found'} "
                     "(most journals expect one; check the journal's instructions).")
    return lines or ["- The venue list names no required statements for this venue."]


def main():
    args = sys.argv[1:]
    if not args or "--venue" not in args:
        sys.exit(__doc__)
    work = args[0]
    with open(args[args.index("--venue") + 1], encoding="utf-8") as f:
        venue = json.load(f)
    with open(os.path.join(work, "pages.txt"), encoding="utf-8", errors="replace") as f:
        doc = pages(f.read())
    submission = venue.get("submission") or {}
    double = venue.get("anonymity") == "double"
    out = ["# Desk check", "",
           f"Facts for checking the paper against {venue.get('full_name') or venue.get('name')} before submission. "
           "Text extraction cannot see layout, so each is a pointer to check in the PDF, not a verdict.", "",
           "## Length", "", *length_facts(doc, submission), ""]
    out += ["## Anonymity", ""]
    out += (anonymity_facts(doc) if double else
            [f"- {venue.get('name')} uses {venue.get('anonymity', 'single')}-anonymous review: the authors may be named."])
    out += ["", "## Required statements", "", *statement_facts(doc, venue), ""]
    if submission.get("source"):
        out += [f"Venue requirements from {submission['source']} (checked {submission.get('checked', 'recently')}).", ""]
    with open(os.path.join(work, "desk.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print("Desk check written to desk.md")


if __name__ == "__main__":
    main()
