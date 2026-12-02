"""Agreement: how the examiner's finished reports, reviews and documents compare with Laurea's original drafts.

For every finished item (one the examiner edited or exported), the original draft saved at the end of the run is
compared with the final version: how the verdict moved (marks, the recommendation, the corrections outcome), what
happened to each point section by section (kept, reworded, deleted, or added by the examiner), which required changes
moved between major, moderate and minor, which topics the examiner deletes most, and how all of this changes from one
version of the examining standards to the next. Nothing leaves the Mac, and no engine run is needed."""
import difflib
import re
from .core import EXAMS, crit, doc_kind, exam_scheme, read_json, report_path, status
from .reports import parse_report
from .reviews import exam_venue, parse_review
from .documents import DOC_SPECS, parse_doc

KINDS = {"dissertations": "examination", "papers": "review", "corrections": "corrections", "supervision": "supervision"}
ORIGINAL = {"examination": "report.original.md", "review": "review.original.md",
            "corrections": "document.original.md", "supervision": "document.original.md"}
KEPT, REWORDED = 0.9, 0.5  # word-sequence similarity for a point kept as it was, or reworded

# Topics of weaknesses and required changes, by their words; the first that matches.
TOPICS = [
    ("Statistics and uncertainty", r"\b(seeds?|variance|standard deviation|confidence interval|significan\w*|p-values?|"
                                   r"sample size|error bars?|uncertaint\w*|statistic\w*|bootstrap|single (?:run|split)|repeated runs)\b"),
    ("Ethics and data protection", r"\b(ethic\w*|consent|privacy|gdpr|personal data|participants?)\b"),
    ("Novelty and prior work", r"\b(novel\w*|prior work|related work|previous work|literature|cites?|citations?|"
                               r"state of the art|contribution)\b"),
    ("Baselines and comparisons", r"\b(baselines?|compar\w*|benchmarks?|ablations?)\b"),
    ("Reproducibility, code and data", r"\b(reproduc\w*|code|repositor\w*|release\w*|hyper-?parameters?|datasets?|"
                                       r"data availability)\b"),
    ("Claims and conclusions", r"\b(claims?|overclaim\w*|conclusions?|overstat\w*|generali[sz]\w*)\b"),
    ("Clarity and presentation", r"\b(unclear|clarit\w*|explain\w*|describ\w*|figures?|tables?|notation|writing|"
                                 r"typos?|captions?|structure|wording)\b"),
]


def topic(text):
    low = (text or "").lower()
    return next((name for name, pattern in TOPICS if re.search(pattern, low)), "Other")


def words(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def similarity(a, b):
    return difflib.SequenceMatcher(None, words(a), words(b), autojunk=False).ratio()


def match(original, final):
    """[(original point, final point or None, how)] and the final points the examiner added. how: kept, reworded or
    deleted. Each final point is matched at most once, best matches first."""
    pairs = sorted(((similarity(o, f), i, j) for i, o in enumerate(original) for j, f in enumerate(final)), reverse=True)
    used_o, used_f, out = set(), set(), {}
    for score, i, j in pairs:
        if score < REWORDED or i in used_o or j in used_f:
            continue
        used_o.add(i)
        used_f.add(j)
        out[i] = (j, "kept" if score >= KEPT else "reworded")
    matched = [(o, final[out[i][0]] if i in out else None, out[i][1] if i in out else "deleted")
               for i, o in enumerate(original)]
    added = [f for j, f in enumerate(final) if j not in used_f]
    return matched, added


def sections_of(kind, parsed):
    """{section name: [points]} for the kind of work, in reading order."""
    if kind == "examination":
        return {"Strengths": [p for c in parsed["criteria"].values() for p in c["strengths"]],
                "Weaknesses": [p for c in parsed["criteria"].values() for p in c["weaknesses"]],
                "Viva questions": [q if isinstance(q, str) else str(q.get("question", q)) for q in parsed.get("questions") or []],
                "Substantial corrections": parsed.get("substantial") or [],
                "Minor corrections": parsed.get("corrections") or []}
    if kind == "review":
        changes = parsed.get("changes") or {}
        return {"Strengths": parsed.get("strengths") or [], "Weaknesses": parsed.get("weaknesses") or [],
                "Questions": parsed.get("questions") or [], "Major changes": changes.get("major") or [],
                "Moderate changes": changes.get("moderate") or [], "Minor changes": changes.get("minor") or [],
                "Before you submit": parsed.get("submission") or []}
    spec = DOC_SPECS[kind]
    return {title: (parsed["sections"].get(key) or {}).get("items") or []
            for key, title, section_kind, _ in spec["sections"] if section_kind == "list"}


CRITICAL = {"Weaknesses", "Major changes", "Moderate changes", "Minor changes", "Substantial corrections",
            "Minor corrections", "Priorities for the next draft", "Comments by section", "New issues",
            "Further corrections required"}
TIERS = ("Major changes", "Moderate changes", "Minor changes")


def parse(kind, d, text):
    if kind == "examination":
        return parse_report(text)
    if kind == "review":
        return parse_review(text, exam_venue(d))
    return parse_doc(text, DOC_SPECS[kind])


def verdict(kind, d, original, final):
    """How the examiner moved the verdict: a number (marks or steps on the scale) and a short description."""
    if kind == "examination":
        keys = [k for k, _, _ in crit(exam_scheme(d))]
        o = {k: original["criteria"][k]["mark"] for k in keys}
        f = {k: final["criteria"][k]["mark"] for k in keys}
        if not all(isinstance(v, (int, float)) for v in list(o.values()) + list(f.values())):
            return None
        diff = {k: f[k] - o[k] for k in keys}
        total = sum(diff.values())
        return {"shift": total, "by_criterion": diff, "level": status(d).get("level") or "msc",
                "text": f"{sum(o.values())} → {sum(f.values())}" if total else "Marks unchanged"}
    if kind == "review":
        options = [str(o["value"]) for o in exam_venue(d)["recommendation"]["options"]]
        labels = {str(o["value"]): o["label"] for o in exam_venue(d)["recommendation"]["options"]}
        a, b = original.get("recommendation"), final.get("recommendation")
        if a not in options or b not in options:
            return None
        shift = options.index(a) - options.index(b)  # options are best first: positive = more favourable
        return {"shift": shift, "text": f"{labels[a]} → {labels[b]}" if shift else f"{labels[a]}, unchanged"}
    if kind == "corrections":
        a, b = original["header"].get("outcome", ""), final["header"].get("outcome", "")
        return {"shift": 0 if a == b else (1 if "accepted" in b.lower() else -1),
                "text": f"{a} → {b}" if a != b else (a or "No outcome")}
    return None


def item(d):
    """The comparison for one finished item, or None."""
    kind = doc_kind(d)
    original_path = d / ORIGINAL.get(kind, "")
    final_path = report_path(d)
    if not original_path.is_file() or not final_path.is_file() or status(d).get("state") == "running":
        return None
    original_text = original_path.read_text(encoding="utf-8")
    final_text = final_path.read_text(encoding="utf-8")
    exported = final_path.with_suffix(".docx").is_file()
    if original_text == final_text and not exported:
        return None  # not looked at yet
    try:
        o, f = parse(kind, d, original_text), parse(kind, d, final_text)
    except (KeyError, ValueError, TypeError, AttributeError):
        return None
    st = status(d)
    sections, deleted_points, moves = [], [], []
    so, sf = sections_of(kind, o), sections_of(kind, f)
    tiers = [t for t in TIERS if t in so]
    counts = {name: {"name": name, "original": len(points), "kept": 0, "reworded": 0, "deleted": 0, "moved": 0,
                     "added": 0} for name, points in so.items()}
    for name, points in so.items():
        if name in tiers:
            continue
        matched, added = match(points, sf.get(name) or [])
        for point, _, how in matched:
            counts[name][how] += 1
            if how == "deleted":
                deleted_points.append((name, point))
        counts[name]["added"] = len(added)
    if tiers:  # required changes: matched across the tiers, so a change the examiner moved is "moved", not deleted
        original = [(t, p) for t in tiers for p in so.get(t) or []]
        final = [(t, p) for t in tiers for p in sf.get(t) or []]
        matched, _ = match([p for _, p in original], [p for _, p in final])
        used = set()
        for (tier, point), (_, found, how) in zip(original, matched):
            if how == "deleted":
                counts[tier]["deleted"] += 1
                deleted_points.append((tier, point))
                continue
            index = next(i for i, (t, p) in enumerate(final) if p == found and i not in used)
            used.add(index)
            new_tier = final[index][0]
            if new_tier == tier:
                counts[tier][how] += 1
            else:
                counts[tier]["moved"] += 1
                moves.append(f"{tier.split()[0]} → {new_tier.split()[0].lower()}")
        for i, (tier, _) in enumerate(final):
            if i not in used:
                counts[tier]["added"] += 1
    sections = list(counts.values())
    return {"id": d.name, "kind": kind, "title": f.get("paper") or (f.get("header") or {}).get("student")
            or (f.get("header") or {}).get("title") or st.get("original_name") or st.get("pdf", ""),
            "date": (st.get("finished") or st.get("started") or d.name[:8])[:10], "exported": exported,
            "standards": st.get("standards") or "", "verdict": verdict(kind, d, o, f),
            "sections": sections, "moves": moves,
            "deleted_topics": [topic(p) for name, p in deleted_points if name in CRITICAL],
            "critical_topics": [topic(p) for name, points in so.items() if name in CRITICAL for p in points]}


def agreement(kind_key):
    """The summary for one kind of work: dissertations, papers, corrections or supervision."""
    kind = KINDS.get(kind_key, "examination")
    items = []
    for d in sorted(EXAMS.iterdir()) if EXAMS.is_dir() else []:
        if d.is_dir() and not d.is_symlink() and doc_kind(d) == kind:
            try:
                it = item(d)
            except OSError:
                it = None
            if it:
                items.append(it)
    sections = {}
    for it in items:
        for s in it["sections"]:
            acc = sections.setdefault(s["name"], {"name": s["name"], "original": 0, "kept": 0, "reworded": 0,
                                                  "deleted": 0, "moved": 0, "added": 0})
            for k in ("original", "kept", "reworded", "deleted", "moved", "added"):
                acc[k] += s[k]
    topics = {}
    for it in items:
        for t in it["critical_topics"]:
            topics.setdefault(t, {"topic": t, "original": 0, "deleted": 0})["original"] += 1
        for t in it["deleted_topics"]:
            topics.setdefault(t, {"topic": t, "original": 0, "deleted": 0})["deleted"] += 1
    moves = {}
    for it in items:
        for m in it["moves"]:
            moves[m] = moves.get(m, 0) + 1
    shifts = [it["verdict"]["shift"] for it in items if it["verdict"]]
    by_criterion = {}
    for it in items:
        for k, v in ((it["verdict"] or {}).get("by_criterion") or {}).items():
            by_criterion.setdefault(k, []).append(v)
    versions = {}
    for it in items:
        v = versions.setdefault(it["standards"] or "earlier", {"version": it["standards"] or "earlier", "items": 0,
                                                              "first": it["date"], "shifts": [], "original": 0,
                                                              "deleted": 0})
        v["items"] += 1
        v["first"] = min(v["first"], it["date"])
        if it["verdict"]:
            v["shifts"].append(it["verdict"]["shift"])
        v["original"] += sum(s["original"] for s in it["sections"] if s["name"] in CRITICAL)
        v["deleted"] += sum(s["deleted"] for s in it["sections"] if s["name"] in CRITICAL)

    def mean(xs):
        return round(sum(xs) / len(xs), 2) if xs else None

    return {
        "kind": kind_key, "items": len(items), "exported": sum(1 for it in items if it["exported"]),
        "verdict": {"n": len(shifts), "mean_shift": mean(shifts), "mean_abs": mean([abs(x) for x in shifts]),
                    "changed": sum(1 for x in shifts if x),
                    "by_criterion": {k: mean(v) for k, v in sorted(by_criterion.items())}},
        "sections": list(sections.values()),
        "topics": sorted(topics.values(), key=lambda t: (-t["deleted"], -t["original"])),
        "moves": [{"move": k, "count": v} for k, v in sorted(moves.items(), key=lambda kv: -kv[1])],
        "versions": [{"version": v["version"], "items": v["items"], "first": v["first"], "mean_shift": mean(v["shifts"]),
                      "deleted_share": round(v["deleted"] / v["original"], 2) if v["original"] else None}
                     for v in sorted(versions.values(), key=lambda v: v["first"])],
        "recent": [{"id": it["id"], "title": it["title"][:120], "date": it["date"],
                    "verdict": (it["verdict"] or {}).get("text", ""),
                    "deleted": sum(s["deleted"] for s in it["sections"]),
                    "added": sum(s["added"] for s in it["sections"])}
                   for it in sorted(items, key=lambda it: it["date"], reverse=True)[:12]],
    }
