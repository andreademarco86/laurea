# Developing Laurea

## Build from source

Install Apple’s Command Line Tools, then run:

```bash
git clone https://github.com/andreademarco86/laurea.git
cd laurea
bash mac/build.sh
```

The build produces a universal app at `mac/build/Laurea.app` and a DMG in `dist/`. It bundles the tracked examiner skill, precompiled PDFKit helpers and a unique `build-id`. The version is set in `mac/build.sh`. Python’s standard library is sufficient. If `pypdf` or PyMuPDF is installed, the extraction script can also use it.

### Release checklist

1. On `development`, run `bash dev/check.sh --build`. All checks must pass.
2. Smoke-test the built app with a fresh data directory (see below):
   - **Dissertation**: set up an engine, examine one short PDF, check the internal notes and a highlighted page reference, edit and save, try exporting before adding the viva mark (it should ask for it), export an undated report, export with the date turned off, and switch examinations during an export.
   - **Paper**: review one short paper for a journal, change the recommendation and check that the summary's closing sentence follows, export it, then add a revised version and check that the new round answers the previous review.
   - **Corrections and drafts**: add a corrected version of an examined dissertation and check its corrections; give feedback on a short draft, then add a next draft.
   - **Coursework**: create an assignment from a short brief, confirm the rubric, add three or four small submissions (a folder and a zip), mark them, edit a mark and export the Excel file.
   - Check that `refcheck.md` appears in a run's work folder.
3. Update `CHANGELOG.md` (the release's heading loses "in development") and the version in `mac/build.sh`.
4. Merge `development` into `main`, tag the merge `vX.Y` and push the tag.
5. Create the GitHub Release from the tag, using the changelog entry as the notes. Upload `dist/Laurea X.Y.dmg` **renamed to `Laurea.dmg`**: the README download link uses that filename to serve the latest release.

## Repository layout

| Path | Purpose |
|---|---|
| `mac/Sources/` | SwiftUI interface. `AppModel` holds selection, saving and messages; `CourseworkStore`, `EngineStore`, `StandardsStore` and `CalibrationStore` hold their areas' state; `ExaminationActions.swift` has the examination, review and document actions; `Library.swift` the window's columns, the New… window and the shared header |
| `mac/build.sh` | Universal build, ad hoc signing and DMG packaging |
| `engine/server.py` | Entry point of the loopback service the app starts |
| `engine/laurea/` | The engine, one module per area, each importing only from those listed before it: `core` (paths, settings, scheme and grading scales), `assistants` (Claude Code, Codex and Gemini CLI: install, sign in, run), `reports`, `reviews`, `documents`, `standards`, `references`, `runs`, `coursework` and `api` (the HTTP API and `main`) |
| `skill/SKILL.md` | Examiner workflow: three independent readings, the chair, report content and writing style |
| `skill/references/` | Marking rubric and default grading scale, field checklists and house preferences |
| `skill/templates/` | Report template (owned by the app: the editor, checker and Word export depend on its sections) |
| `skill/workflows/` | Workflows for corrections checks and supervision feedback (their layouts are in `skill/templates/`) |
| `skill/paper/` | Paper review workflow (`SKILL.md`), its rubric, the review template, and `venues.json`, the venue database |
| `skill/scripts/` | PDF extraction and rendering, integrity, report and review checks, Word generation and benchmarking |
| `dev/` | Offline checks (`check.sh`, `engine_checks.py`) and the sample report fixture |

## Local development

- **Check before committing or merging** with `bash dev/check.sh` (about 15 seconds). It type-checks the Swift with the Command Line Tools (catching APIs such as `@State` that need Xcode's macro plugin), compiles the engine and skill scripts, checks shell syntax, validates the bundled skill, runs the report checker and Word writer on `dev/fixtures/sample-report.md`, and runs offline engine logic checks in a temporary data folder. It uses no PDFs, network or assistant sessions. Add `--build` to also build the DMG.
- **The standards live in the app.** Laurea reads `skill/` from the app bundle (or the repository when the engine runs from source). The data directory holds only examinations, settings, signature, calibration and taught revisions. When a build with a new `build-id` first runs, it clears taught revisions, the teaching chat and copies left by older versions. From source, the `build-id` is a hash of the standards, so editing them has the same effect.
- **Test with a fresh data directory** to see a first run:
  ```bash
  LAUREA_DATA_DIR=/path/to/laurea-test-data mac/build/Laurea.app/Contents/MacOS/Laurea
  ```
- **Gemini CLI** is installed from the official npm package into `bin/gemini-cli` with a launcher, using Node.js 20+ (Laurea downloads the LTS release when none is found). Its sign-in lives in `engine-accounts/gemini/.gemini`. Each run gets a private `GEMINI_CLI_HOME` holding Laurea's settings for that run (allowed tools and scripts, sandboxed shell, no telemetry, extensions or MCP servers) and a copy of the sign-in; a refreshed sign-in is copied back and the folder is deleted. Runs decline Google's consent prompt, so an expired sign-in fails at once instead of waiting.
- **Add a field** by following the template in [the field guide](skill/references/domains.md).
- **Add or update a venue** in [`skill/paper/venues.json`](skill/paper/venues.json). Each venue has a stable `id` (never change one: reviews refer to it), its kind, its recommendation scale best first with a `tone` per option (`accept`, `borderline`, `revise` or `reject`), its scores and confidence scale, `form_fields` that record the venue's own form fields and their guidance for the reviewer, and its reviewer `policy` (`permitted`, `disclose`, `restricted`, `prohibited` or `unknown`, with a plain-language summary). The policy is reference data: the app shows one general note on refereeing instead of each venue's policy. Set `form` to `published` only when the scale and fields come from the venue's own public pages, `partial` when the form is not public, and list the `sources`. Journals that share a publisher's process can refer to a shared form with `{"$ref": "ieee"}`. Update `checked` at the top, then run `bash dev/check.sh`: it validates every venue.
- **Run the engine on its own** with `DE_PORT=8765 python3 engine/server.py`. It listens on `127.0.0.1`. Send the `X-DE-App` header with the value of `DE_APP_TOKEN`, which defaults to `1` for a standalone engine.
- **Capture screenshots** with `DE_SNAPSHOT_DIR=/path/to/screenshots mac/build/Laurea.app/Contents/MacOS/Laurea`. Add `DE_SNAPSHOT_DARK=1` for dark mode, and `LAUREA_DATA_DIR=/path/to/data` to use a made-up data folder instead of your own. The sidebar is also captured on its own (`1-sidebar.png`), since a window capture can't draw its translucent background.
- **Replace an engine function in a check** in the module that calls it (for example `server.coursework.run_stream`): `server` re-exports every name for convenience, but replacing it there changes nothing.
- **Corrections checks and supervision feedback** are examination folders with `kind: corrections` or `kind: supervision`, and plain section documents: `DOC_SPECS` in the engine gives their header and sections, `templates/corrections-report.md` and `templates/supervision-feedback.md` their layout, `workflows/` their method, and `check_doc.py` checks them. A corrections check joins its examination's series (`series`, `round`, `previous`), as a student's drafts join theirs.
- **Coursework** lives in `coursework/<id>/` in the data folder: `status.json`, `task.md` (the brief), `rubric.json`, `roster.json` (each student's code, real name and files), `submissions/<code>/` (`files/` as handed in; `submission/`, each readable file as text with names replaced by codes, in the student's layout, plus `CONTENTS.md`, the reading guide with documents first; and `submission.md`, the same text in one file for the similarity check), `marks.json` and `flags.json`. A marking run sees only `task.md`, `rubric.json`, `workflows/coursework.md` and one student's `submission/` folder. `write_xlsx.py` writes the Excel export with the standard library.
- **House rules** (`references/house-preferences.md`) have an **All work** section and one per kind of work (Dissertations, Paper reviews, Supervision, Coursework); keep those headings. Each workflow reads its own section and All work; the coursework marker gets them as `house-rules.md` in its folder (`house_rules()` in the engine). Teaching sends the kind of work as `scope`, which is recorded with each change.
- **Desk check** (paper reviews): `desk_check.py` writes `desk.md` from `pages.txt` and `venue.json`; a venue's optional `submission` object in `venues.json` holds its page limit (`pages`, `limit`), required statements (`required`: name, regex `match`, why), `source` and `checked` date. The review's last section, `Before you submit`, holds the items (`submission` in the API).
- **Agreement**: `engine/laurea/agreement.py` compares each finished item's original draft (`report.original.md`, `review.original.md`, `document.original.md`) with its final version, matching points by word-sequence similarity (kept ≥ 0.9, reworded ≥ 0.5), required changes across tiers (moved), and topics by keyword; `GET /api/agreement?kind=` serves the summary. Each run records `standards` (a fingerprint of the standards in use) in `status.json`.
- **Roast mode** (an easter egg, kept out of the README): typing `roast` outside a text field on a finished dissertation or paper review cooks a fresh, savage stand-up roast (about 1,000 words) each time, shown in a dialog (`Roast.swift`, with a Canvas fire drawn from the clock). `engine/laurea/roast.py` makes one medium-effort pass with the opening pages, a spread of later pages and Laurea's own report or review, roasting the work and the author as the work reveals them (in the third person, by first name at most; identity, background, language, appearance and private life are off limits), and keeps the latest roast as `roast.md` in the item's folder (it is not reopened: every trigger cooks a new one) (`GET`/`POST /api/exams/<id>/roast`). Nothing is exported. The snapshot run captures it as `12-roast-cooking.png` and `12-roast.png` with a made-up roast.
- **Arithmetic**: `arith_check.py` (run by the panel as a shared fact) recomputes stated changes (relative %, points, ratios) and shares from `pages.txt`, using the rounding intervals of the printed numbers, and writes `arith.md`; it pairs each change with the nearest stated size and skips bounds ("never below 44%").
- **Cited abstracts**: after the reference check, `cited_abstracts.py` fetches the abstracts of the verified references from OpenAlex into `cited-abstracts.md`.
- **Repositories**: `check_repositories()` runs `repo_probe.py` on the Mac when `pages.txt` links GitHub, GitLab, Bitbucket, Hugging Face, Zenodo or OSF, before the panel.
- **Second opinions**: `second_engine()` picks another signed-in engine (unless `second_opinion` is off in settings); it reviews an examination's flagged criteria (`review_disputed_criteria`) and a paper review's disputed points (`review_disputed_points`), and the result is added to the run's closing message.
- **Related work**: after the reference check, `search_related()` in `engine/laurea/references.py` asks a light pass for four to eight topic searches from the opening pages, keeps only those `clean_queries()` allows (2-8 words, no quotes, title, long numbers or copied wording), and runs `search_literature.py`, which queries OpenAlex (relevance, and the last three years) and arXiv, merges duplicates, marks the works the document cites (from `references.json`) and leaves out the document itself. A second light pass sees the results and adds up to four follow-up searches. The output is `related.md` (and `related.json`) in the work folder. arXiv's API sometimes refuses automated requests; the search then relies on OpenAlex, which indexes arXiv preprints.
- **Requests to scholarly databases** all go through `skill/scripts/scholarly.py`: a minimum gap per service (`GAP`, from each service's published limits), shared across threads and, through lock files in `cache/scholarly/` in the data folder, across runs; `Retry-After` honoured on 429 and 5xx; a service that refuses twice rests for 15 minutes; and a response cache (30 days for lookups, a day for searches). Add a new service's gap there.
- **Reference checks**: before a run, `extract_refs.py` reads the bibliography from `pages.txt` and `verify_refs.py` checks it against Crossref, OpenAlex and arXiv (only the cited works' bibliographic details are sent), writing `refcheck.md` into the work folder.
- **Paper reviews** share the extraction, rendering and checking scripts with examinations. A review's folder has `kind: review` in `status.json`, a `venue.json` snapshot of its venue, `<stem>_paper_review.md` and `<stem>_review_work/`. A revised version is the next round of the same paper: its `status.json` has `series` (the first round's id), `round` and `previous`. Before its run, the engine copies the earlier rounds' final reviews into `<work>/previous/`, maps the text changes with `version_diff.py`, and adds the optional `response.pdf` or `response.md` as `response.txt`. Paper calibration is one tendency across venues, stored as a share of each scale's span in `paper-calibration-history.json`.
- **Run the skill in Claude Code** by linking `skill/` to `~/.claude/skills/dissertation-examiner`, then `/dissertation-examiner path/to/thesis.pdf --level msc`. Without Laurea's run instructions it uses the defaults: the University of Malta scale, the default weights and a 350-word summary. Standalone runs can enable external research for citation verification and repository checks.

## Benchmark draft marks

After saving final reports, run:

```bash
python3 skill/scripts/benchmark.py "$HOME/Library/Application Support/Laurea/examinations"
```

The script compares draft and final marks and writes `benchmark.md` with error, bias, grade agreement (on each examination's grading scale) and rank agreement by criterion and degree level. To measure a change to the standards, repeat the benchmark after re-examining the same dissertations.
