# Checking corrections on a corrected dissertation

The candidate was examined, and the examiner required corrections. This is the corrected version. Check, correction by correction, whether each was made, and say whether the corrections can be accepted. **The mark agreed at the viva stands: never re-mark, and never comment on the mark.**

## Inputs

In `<work>/previous/` (`<work>` is the extraction folder):
- `examiner-report.md`: the examiner's report as finalised. Its **substantial corrections** are S1, S2, … and its **minor corrections** C1, C2, …, in the order listed. Its weaknesses explain what lay behind them.
- `round-N-corrections.md`, if any: earlier corrections reports for this dissertation, newest last.
- `version-changes.md`: where the text changed since the previous version (added, removed and rewritten passages, with pages). It is a map to find changes, not evidence that they are right.
- `candidate-corrections.txt`, if given: the candidate's own list of what they changed. Check each claim in it; never accept one on its word.

The corrected dissertation is in `pages.txt`, with page images through `render_pages.py`.

`references/house-preferences.md` holds the examiner's standing rules: follow those under **All work** and **Dissertations**. They override this workflow where they conflict.

## Workflow

1. **List the required corrections** in `<work>/checklist.md`: every substantial correction (S1…) and minor correction (C1…) from `examiner-report.md`, in order. If an earlier corrections report exists, start from it: corrections it marked Done stay Done unless the new version undid them, and the corrections it listed under "Further corrections required" are the focus now.
2. **Check each one.** Find where it was addressed, using `version-changes.md`, the candidate's list and the pages, and read the changed passages, including figures and tables where the correction concerns them. Decide:
   - **Done**: the change does what the correction asked, in substance. A different wording or approach from the one suggested is fine if it fixes the problem.
   - **Partly done**: some of it is done, or it is done in one place but not in another where it also applied.
   - **Not done**: no change, or a change that does not address the problem.

   Record the status, where (`§x.y, p. N`), and one line on why, in `checklist.md`.
3. **Look for new issues** the corrections introduced: new errors, contradictions with the rest of the dissertation, claims the new text cannot support, broken cross-references or numbering. Only real problems, at most five; never re-examine parts the corrections did not touch.
4. **Decide the outcome.**
   - **Corrections accepted**: every substantial correction is Done, and the minor ones are Done or incomplete only in trivial ways.
   - **Further corrections required**: otherwise. List exactly what remains in "Further corrections required", each as a correction the candidate can act on (what is still wrong, where, and what to do), at most as demanding as the original correction.
5. **Write the report** from `templates/corrections-report.md` as `<stem>_corrections_report.md` next to the PDF. Keep its headings and header rows.
   - The header comes from `examiner-report.md` (student, title, degree, institution) and the examiner's name from the task.
   - **Summary**: 80-200 words in your own voice. Say what the corrected version changed overall, whether the corrections are complete, and the outcome. No page references, no marks.
   - **Substantial corrections** and **Minor corrections**: one item for every S and C in `examiner-report.md`, in order and with its number, starting with its status: `(S1) Done: what was required, in a few words. What changed and where (§x.y, p. N).` One or two plain sentences.
   - **New issues**: each with its location, or `None.`
   - **Further corrections required**: `None required.` when the corrections are accepted.
6. **Check** it and fix every ERROR and every WARNING:

```bash
python3 $SKILL/scripts/check_doc.py "<report.md>" --kind corrections --previous "<work>/previous/examiner-report.md" --meta "<work>/meta.json"
```

Finish with a short chat message: the outcome, how many corrections are Done, Partly done and Not done, and anything you could not check.

## Writing

Follow `references/writing.md`: plain words, short points, one problem per point. The report is for the examiner, the board and the candidate, so it should be clear on a first reading.
