#!/usr/bin/env python3
"""Check the simple arithmetic a document states in its text: changes between two numbers and shares of a total.

Usage: python3 arith_check.py <work_dir>

Reads <work_dir>/pages.txt (from extract_pdf.py) and writes arith.md. In each sentence it looks for:
- a change between two numbers with its size stated: "from 0.80 to 0.92, a 15% improvement", "rises from 61.2% to
  64.0% (+2.8 points)", "from 120 ms to 40 ms, a 3x speed-up";
- a count with its share: "42 of 50 participants (84%)".
Each stated size is recomputed from the two numbers, allowing for the rounding of the numbers as printed: a relative
change (%), an absolute change (points), or a ratio (x, times). A percentage that matches the absolute change of two
percentages but not the relative change is listed separately: it is probably percentage points called a percentage.
Only clear mismatches are flagged; numbers the check cannot pair are left alone. Standard library only.
"""
import os
import re
import sys

PAGE = re.compile(r"^===== \[PDF p\.(\d+) \| printed p\.([^\]]+)\] =====$", re.M)
NUM = r"(\d+(?:\.\d+)?)"
CHANGE = re.compile(rf"\bfrom\s+(?:about\s+|approximately\s+|~)?{NUM}\s*(%|ms|s|seconds?|x)?\s+(?:to|down to|up to)\s+"
                    rf"(?:about\s+|approximately\s+|~)?{NUM}\s*(%|ms|s|seconds?|x)?", re.I)
STATED = re.compile(rf"(?<![\w.]){NUM}\s*(%|percent\b|percentage points?|pp\b|points?\b|×|x\b|-fold|fold\b|times\b)", re.I)
SHARE = re.compile(rf"\b{NUM}\s+(?:of|out of)\s+(?:the\s+)?{NUM}\b[^()]{{0,60}}\(\s*{NUM}\s*%\s*\)", re.I)
BOUND = re.compile(r"\b(?:below|above|under|over|than|least|most|minimum|maximum|up to|down to|within)\s*(?:about\s+)?$", re.I)
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")


def decimals(s):
    return len(s.split(".")[1]) if "." in s else 0


def bounds(s):
    """The interval a printed number could have been rounded from."""
    half = 0.5 * 10 ** -decimals(s)
    v = float(s)
    return v - half, v + half


def span(f, a, b):
    """Range of f(x, y) for x in a's rounding interval and y in b's (f is monotone in each)."""
    vals = [f(x, y) for x in bounds(a) for y in bounds(b) if x > 0]
    return (min(vals), max(vals)) if vals else (None, None)


def fits(value, stated):
    lo, hi = value
    if lo is None:
        return False
    s_lo, s_hi = bounds(stated)
    slack = 1e-9 + 0.01 * abs(float(stated))  # a little room for authors who round in steps
    return lo - slack <= s_hi and hi + slack >= s_lo


def check_sentence(sentence):
    """[(kind, detail)] for one sentence: kind is 'mismatch', 'points' or 'ok'."""
    out = []
    for m in CHANGE.finditer(sentence):
        a, b = m.group(1), m.group(3)
        if float(a) == 0 or float(a) == float(b):
            continue
        percent_pair = (m.group(2) == "%" or m.group(4) == "%")
        # The stated size nearest the pair, before or after it, that is not a bound ("never below 44%").
        candidates = []
        for s in STATED.finditer(sentence):
            if m.start() <= s.start() < m.end() or s.group(1) in (a, b):
                continue
            if BOUND.search(sentence[max(0, s.start() - 25):s.start()]):
                continue
            distance = s.start() - m.end() if s.start() >= m.end() else m.start() - s.end()
            if distance <= 120:
                candidates.append((distance, s))
        for _, s in sorted(candidates, key=lambda c: c[0])[:1]:
            value, unit = s.group(1), s.group(2).lower()
            relative = span(lambda x, y: abs(y - x) / x * 100, a, b)
            absolute = span(lambda x, y: abs(y - x), a, b)
            ratio = span(lambda x, y: max(x, y) / min(x, y) if min(x, y) > 0 else 0, a, b)
            if unit in ("%", "percent"):
                if fits(relative, value):
                    out.append(("ok", ""))
                elif percent_pair and fits(absolute, value):
                    out.append(("points", f"from {a} to {b} is {value} percentage points, called {value}% (the relative "
                                          f"change is {relative[0]:.1f}-{relative[1]:.1f}%)"))
                else:
                    out.append(("mismatch", f"from {a} to {b} is a change of {relative[0]:.1f}-{relative[1]:.1f}% "
                                            f"(absolute {absolute[0]:.2f}-{absolute[1]:.2f}), but the text says {value}%"))
            elif unit.startswith(("percentage point", "pp", "point")):
                if fits(absolute, value):
                    out.append(("ok", ""))
                else:
                    out.append(("mismatch", f"from {a} to {b} is {absolute[0]:.2f}-{absolute[1]:.2f} points, but the "
                                            f"text says {value} points"))
            else:  # x, ×, -fold, times
                if fits(ratio, value):
                    out.append(("ok", ""))
                else:
                    out.append(("mismatch", f"from {a} to {b} is a factor of {ratio[0]:.2f}-{ratio[1]:.2f}, but the "
                                            f"text says {value}x"))
    for m in SHARE.finditer(sentence):
        part, whole, pct = m.group(1), m.group(2), m.group(3)
        if float(whole) <= 0 or float(part) > float(whole):
            continue
        share = span(lambda x, y: x / y * 100, part, whole)
        out.append(("ok", "") if fits(share, pct) else
                   ("mismatch", f"{part} of {whole} is {share[0]:.1f}-{share[1]:.1f}%, but the text says {pct}%"))
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    work = sys.argv[1]
    with open(os.path.join(work, "pages.txt"), encoding="utf-8", errors="replace") as f:
        text = f.read()
    marks = list(PAGE.finditer(text))
    checked, flagged, points = 0, [], []
    for i, m in enumerate(marks):
        body = text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        body = re.sub(r"-\n(?=[a-z])", "", body).replace("\n", " ")
        for sentence in SENTENCE.split(body):
            for kind, detail in check_sentence(sentence):
                checked += 1
                where = f"PDF p. {m.group(1)} (p. {m.group(2).strip()})"
                quote = re.sub(r"\s+", " ", sentence.strip())[:220]
                if kind == "mismatch":
                    flagged.append(f"- {where}: {detail}.\n  \"{quote}\"")
                elif kind == "points":
                    points.append(f"- {where}: {detail}.\n  \"{quote}\"")
    lines = ["# Arithmetic in the text", "",
             f"Checked {checked} stated changes and shares against the numbers they describe, allowing for rounding. "
             "Text extraction can split or merge numbers, so confirm each one in the PDF before relying on it.", ""]
    lines += ["## Mismatches", ""] + (flagged or ["None found."]) + [""]
    lines += ["## Percentage points called percentages", ""] + (points or ["None found."]) + [""]
    with open(os.path.join(work, "arith.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Checked {checked} stated changes and shares: {len(flagged)} mismatches, {len(points)} percentage-point "
          "slips - see arith.md")


if __name__ == "__main__":
    main()
