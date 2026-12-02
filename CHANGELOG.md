# Changelog

## 1.3 (in development)

**Corrections checks**
- **Check the corrections in a corrected dissertation** against your report. Click **Add Corrected Version…** (⌥⌘N) on an examination and choose the corrected PDF; the check appears beneath the examination. Laurea maps what changed between the versions on your Mac and checks each required correction: Done, Partly done or Not done, with where. It notes new problems the corrections introduced and proposes an outcome (Corrections accepted, or Further corrections required with what remains). The mark agreed at the viva is not changed.
- The candidate's own list of corrections is optional: attach a PDF or paste it, and each claim in it is checked.
- The corrections report is signed and dated when you export it, like the examiner's report.

**Feedback on drafts (supervision)**
- **Give a supervisor's feedback on a student's draft** (**⌘N → Feedback on a Draft**): a proposal, chapters, a full draft or a progress report, at BSc, MSc or PhD level, with an optional note on what to focus on.
- The feedback is written to the student: where the draft stands against what the level expects, three to five priorities for the next draft, comments by section, line edits and questions for your next meeting. It never gives a mark or grade; an indicative grade on your scale is in **Internal notes**, for you only.
- **Drafts are versioned.** **Add Next Draft…** (⌥⌘N) gives feedback on the next draft with the earlier feedback as context: what improved, and which priorities are still open. The student's notes on what they changed are optional.
- Three readers (method, field and argument) read each draft, and the lead supervisor chooses the priorities.

**Coursework marking**
- **Mark a whole cohort's coursework** against your rubric (**⌘N → Mark Coursework**). Give the brief, pasted or as a file; Laurea reads its rubric (sections and maximum marks, or one overall mark) for you to check and confirm.
- **Add the submissions as they come**: one zip of the whole cohort with a folder per student, a VLE export (one folder or file per student, including Moodle's naming), a zip per student, or loose files. Each student's folder layout is kept, without tooling folders such as `__pycache__` or `venv`. Reports (PDF, Word, RTF, OpenDocument, PowerPoint), Jupyter notebooks (with their text outputs), code and text are read on your Mac.
- **The marker works through each student's files like a tutor**: a contents page lists them with the report first, and the marker reads the report, then the code and notebooks it describes, and checks by reading that the results plausibly come from the code handed in. Student code is never run: Claude and Gemini marking runs have no shell at all, and Codex's offline sandbox cannot start Python, compilers or Java. A missing deliverable is flagged for you.
- **Names stay on your Mac.** Each submission is sent for marking with a code such as S01; names, student numbers and email addresses are replaced first, and come back only in the app and the Excel file.
- Each submission is marked on its own against the confirmed rubric, two at a time: a mark per section and feedback of at most 50 words to the student. Marking is **Light** by default (Claude Sonnet, or your chosen model at low effort), to keep a cohort quick and cheap; **Thorough** uses the model and effort in Settings. A moderation pass then compares each mark with the rest of the cohort, and near-identical submissions are found on your Mac. Both are prompts for you to look at, never verdicts, and no mark is changed.
- Edit marks and feedback in a table, mark any student again, and **Export Excel…** (⇧⌘E): a row per student with the marks per section, the total and the feedback, and a sheet of flags.

**Astronomical instrumentation**
- **Five instrumentation journals** for paper reviews: JATIS (SPIE), the Journal of Astronomical Instrumentation (World Scientific), PASP, Experimental Astronomy (Springer) and RAS Techniques and Instruments, each with its reviewer guidance and its rules on reviewers using AI tools, checked in December 2026. MNRAS now shows the Royal Astronomical Society's rule, which forbids sharing a manuscript with any AI tool.
- **An instrumentation checklist** for papers and dissertations on telescopes and optics, detectors and receivers, digital back ends, real-time signal processing and detection pipelines, and space payloads. It covers requirements and budgets, simulated versus measured performance, verification against each requirement, injection-recovery tests, fair comparisons at the full data rate, and the maturity reached.

**More thorough reviews and examinations**
- **Before you submit**: paper reviews end with a desk check against the venue's page limit, anonymity rules and required statements (the NeurIPS checklist, the ACL Limitations section, an ICML impact statement, a journal's data availability statement), the problems that get a paper sent back without review. Page limits for NeurIPS, ICML, ICLR, CVPR, ECCV, AAAI, ACL Rolling Review, Interspeech and ICASSP were checked against their current calls.
- **Citation support**: Laurea fetches the abstracts of the cited works it verified, and reviewers check that the citations behind the main claims, contributions and comparisons say what they're cited for, flagging only a clear mismatch.
- **Linked code and data are looked at**: when a document links a repository, Laurea clones it shallowly on your Mac (nothing is run) and the reviewers check the reproducibility claims against it. This check previously never ran in the app.
- **A second opinion from another engine**: when you're signed in to two engines, the other one independently checks the flagged marks of an examination and the disputed points of a paper review. On by default; **Settings → Engine** turns it off.
- **Agreement** (**Calibration → Agreement**): how your finished reports, reviews and documents compare with Laurea's drafts, kind by kind: how far you moved the verdict; what happened to each point (kept, reworded, deleted, moved between tiers, or added by you); the topics you delete most; and the same by version of the standards, which each run now records, so you can see whether a change helped. Computed on your Mac from files Laurea already keeps.
- **Clearer calibration charts.** Learned offsets are drawn one row per criterion, with the name, a bar either side of zero, and the value in separate columns, so labels and numbers no longer overlap in a narrow window. Your Adjustments has one bar per examination, even when two share a title, with a zero line and a caption.
- **Two ML4Astro venues**: the ML4ASTRO International Conference's proceedings (Springer) and the ML4Astro workshop at ICML.
- **Statistics in every field**: a shared checklist for sample sizes, uncertainties, the right test for the data, multiple comparisons, effect sizes and percentages versus percentage points, applied alongside each field's own.
- **Arithmetic is recomputed**: the changes and shares stated in the text ("from 0.80 to 0.92, a 15% improvement", "a 3x speed-up", "42 of 50 (84%)") are checked on your Mac, allowing for rounding, with percentage points called percentages listed separately.
- **Key equations, within reason**: the methods and soundness readers check the at most three equations the main results rest on, for units, a simple case and consistency with the method, and follow short derivations, never every equation.
- **Long theses read with a plan**: over about 120 pages, or for any PhD, each reader keeps a log per chapter and judges only when it covers them all; long papers get the same per section.
- **LLM and generative-AI work** gets its own checklist: pinned models and prompts, benchmark contamination, retrieval and generation evaluated separately, LLM judges validated against people, variance, cost and failure analysis.
- **Ethics for human participants**: approval, consent and data protection are checked whenever the work involves people or personal data, in examinations, paper reviews and supervision feedback (where approval before data collection is a priority).
- **Dissertations**: the examiner's instructions now agree that an MSc needs some element of its own that is new to its context, and the chair checks that the report covers every chapter and aim before writing.

**Novelty against the literature**
- **Laurea searches the literature for related work before the panel starts**, for dissertations, papers and drafts: a few short topic searches, then follow-ups from what they found, in OpenAlex and arXiv. The reviewers get the closest works with their abstracts, marked when the document doesn't cite them, so novelty is no longer judged only from the document's own references and the model's memory.
- **Each contribution gets a verdict**: already done, a variant of earlier work, a known method in a new setting, a new combination, or new, naming the work it's compared with. A review says something has been done before only when a named work's abstract shows it (otherwise it asks the authors), and credits real novelty plainly.
- Only the search terms leave your Mac, and each is checked first: no title, authors' names, long numbers or wording copied from the document.
- **Polite requests to the databases**, for the reference check and the literature search: each service is asked at a pace within its published limits (arXiv once every five seconds), even across runs at the same time; a "slow down" reply is waited out; a service that refuses twice is left alone for 15 minutes; and answers are cached on your Mac (lookups for 30 days, searches for a day), so running again doesn't repeat them.

**Citation checks**
- **Every reference is checked before the panel starts**, for dissertations, papers and drafts. Laurea reads the bibliography on your Mac and checks each reference against Crossref, OpenAlex and arXiv: whether the cited work exists, whether its authors and year match, and whether it has been retracted. Only the cited works' bibliographic details are sent (titles, authors, years, venues, DOIs and arXiv ids), never anything else from the document.
- The examiners and reviewers judge the references with this check in hand: a reference that isn't found is a reason to look closer, not proof of fabrication, and a retracted work is flagged.
- It works with numbered (IEEE-style) and author-year bibliographies, and never holds a run up for more than a few minutes.

**Across the app**
- **A three-column window, as in Mail.** The left column lists the kinds of work (Dissertations, Paper Reviews, Supervision, Coursework, ⌘1 to ⌘4) with their counts, and, at the bottom above the engine status, Standards and Calibration (⌘5, ⌘6). The middle column lists the chosen kind's work, with search and a **+** button. PDFs dropped on a list are added there; dropped elsewhere, Laurea asks what they are. Examinations show their corrections checks beneath them.
- **One New… window** (⌘N) with a card for each kind of work, replacing the separate shortcuts for papers, drafts and coursework.
- **Tidier menus.** **File** has New…, Save, Export, Show in Finder and Move to Trash. **View** has the kinds of work and the PDF. The **Assessment** menu holds the main action for what's open (examine, review, check, give feedback or mark, ⌘R), Revise and Add Next Version.
- **Section, figure and table references are links**, like page references: §3.5, Chapter 4, Appendix B, Fig. 7, Table II, Alg. 1, and named sections such as Methods or Results in a bracketed list of locations. The PDF opens at the heading or caption, highlighted. Laurea finds them on your Mac from the PDF's bookmarks, headings and captions, skipping contents pages and lists of figures; a reference it cannot find stays plain text.
- **The same header and toolbar everywhere**: every report, review, document and coursework opens with the same header (a tile, the title, status pills and whether it's saved). The toolbar is always the main action, then Export, Save and the PDF.
- **Standards for every kind of work.** Examining Standards is now **Standards**, with a switch at the top for Dissertations, Paper Reviews, Supervision and Coursework. The suggestions, the request and the history follow the kind of work you choose. **Assessment → Edit Standards for …** opens it on the work you're on.
- **Standing rules per kind of work.** Your house rules have a section for each kind of work and one for all work, and every run reads its own: corrections checks, supervision feedback and coursework marking now follow them too. Teaching can also change the corrections, supervision and coursework instructions, while what Laurea reads back from each run stays protected.

**Development**
- `dev/check.sh` also compiles the engine and scripts with macOS's own Python 3.9, which the app falls back on.
- **The engine is split into modules** in `engine/laurea/`, one per area (core, assistants, reports, reviews, documents, standards, references, runs, coursework, api), each importing only from those before it. `engine/server.py` is the entry point. Python no longer writes `.pyc` files into the app bundle, and quitting also stops coursework marking runs.
- **The app's state is split by area**: `AppModel` keeps selection, saving and messages; `CourseworkStore`, `EngineStore`, `StandardsStore` and `CalibrationStore` hold their own state; examination actions are in `ExaminationActions.swift`, and the window's columns in `Library.swift`.

## 1.2

**Paper reviews**
- **Review journal and conference papers before submission**, beside examining dissertations. Laurea reviews a paper as a careful referee at your target venue would, on that venue's own form and scale, so you can see what to fix first. One short note where a review starts says that using a review to referee someone else's submission is your responsibility under the venue's rules.
- **Venues**, with reviewer forms and recommendation scales checked against each venue's published guidelines in November 2026:
  - **Conferences**: NeurIPS, ICML, ICLR, ACL Rolling Review (ACL, EMNLP, NAACL), CVPR, ICCV/ECCV, AAAI, IJCAI, Interspeech and ICASSP.
  - **Journals**: TMLR, JMLR, IEEE TPAMI, TNNLS and TASLP, Pattern Recognition, Computer Speech & Language, Computer Physics Communications, Astronomy and Computing, the Physical Review journals, Journal of Physics Communications, MNRAS, ApJ/AJ, A&A and Machine Learning: Science and Technology.
  - **Other conference** and **Other journal**, with general scales.

  Where a venue does not publish its form, Laurea says so and follows its recent practice. Each review keeps the form it was written for.
- **The review**: a summary ending in an overall assessment; numbered strengths and weaknesses (W1, W2, …), each with its location; questions for the authors; required changes in three tiers (major, moderate and minor), each tied to a weakness; limitations, ethical concerns and confidential comments to the area chair or editor; and the recommendation, scores and confidence on the venue's scale. It is written in your voice as an anonymous reviewer.
- **A panel for papers**: soundness, novelty and clarity reviewers each read the whole paper, stay in their own focus and give a recommendation before their scores. The novelty reviewer maps the prior work, what exactly is new against it and why it matters. An area chair settles disagreements with an advocate and a critic; **Internal notes** show each reviewer's ratings and the rulings.
- **Reviews credit what is new.** The first strength is usually the contribution, named against the prior work it goes beyond, and the summary starts from what the paper adds to the field. A first that the paper claims is credited unless the reviewer knows of earlier work.
- **Consistent, whole-paper reviews.** Every review answers the same core referee questions in the same order (main claims, motivation and significance, method, support, fair comparisons, reliable results, reproducibility, prior work, limitations, clarity) and keeps the three to five weaknesses that matter most, drawn from different questions and parts of the paper. A coverage check makes sure the review speaks to every main section and stated contribution, so two runs on the same paper raise the same main problems.
- **Recommendations follow the most serious problem**, not the number of weaknesses. One test separates minor from major revision: with every change made except new experiments (narrowed claims, stated limitations, analyses of existing results), would the venue publish the paper? Agreement among the panel's reviewers doesn't count as evidence on its own.
- **The required changes match the recommendation.** A major change is new work that a main claim needs, in its smallest form, usually one to three, so the list is one revision rather than a second paper. A minor revision asks only for work the editor can check, with any experiment offered as an alternative ("run X, or narrow the claim to Y"), and its summary never says new results are required.
- **The review editor** shows the venue's scale as a strip you click to change the recommendation, with the proposal marked, and the scores and confidence beside what was proposed. Changing the recommendation updates the summary's closing sentence to match. **Export Review** (⇧⌘E) saves the review as a Word document.
- **Revised versions, round by round.** Add a revised version of a paper (**Add Revised Version…**, ⌥⌘N) and Laurea re-reviews it as the next round. Before the run, it gathers the earlier reviews as you finalised them and maps what changed between the versions, on your Mac. The new review answers every earlier point (Addressed, Partly addressed or Not addressed, with where it is now), keeps the bar where it was, and raises new major points only for problems the revision introduced or serious flaws missed before. A response to the previous review is optional: attach a PDF or paste it, and each claim in it is checked against the paper. The sidebar groups a paper's rounds, and the review lets you step between them.
- **Calibration for papers**: one learned tendency across venues, from recommendations you change consistently (at least three reviews moved the same way), under **Calibration → Papers**.
- **The review checker** enforces the venue's options, the three tiers and their links to weaknesses, locations and the writing rules, and flags anything that could reveal who you are. It also flags a recommendation that disagrees with the summary or the required changes, a major change that narrowing the claim would settle, a minor revision that requires an experiment, and more weaknesses or changes than one revision holds.

**How dissertations are examined**
- **Marks follow the most serious problems, not how many the panel found.** A weakness is major only when the main results cannot be trusted however carefully they are stated (leakage, tuning on test data, a wrong metric). Claims that go beyond sound results, and acknowledged limits of scope normal at the level (a small pilot, one dataset, limited compute), are moderate. The starting grade already allows for some moderate weaknesses, so they move a criterion down only when together they show its core is not met.
- An overclaim is penalised once, where it is made, and the amount and difficulty of the work count in Method and Solution.
- When the three examiners agree on a grade other than the starting grade, the chair tests it with an advocate and a critic, as for a dispute, and checks the total against what an experienced examiner at the level would call the work.
- **Novelty by level**: none is required at BSc; an MSc should have some new element of the candidate's own (an application new to the domain, a new combination of methods, a new dataset or evaluation, or a measured improvement), and one with nothing added is held back in (c) and (e); a PhD needs an original contribution to knowledge.
- **Reports credit what the work contributes.** The Field examiner maps the existing work and what the candidate contributes against it, at the level of the degree, and the summary's judgement starts from what the work adds. Each examiner stays in their own focus.
- **Shorter, plainer strengths and weaknesses**: one or two sentences each, a plain headline and the main reason, written for an examination board that is mostly not specialist in the topic. The details go in the corrections and the viva.
- **Broader viva questions**: mostly about the whole dissertation or a whole chapter (aims, approach and alternatives, how the candidate knows it works, results, the field, limitations, what they would do differently), each one short question, with at most two on a specific part.
- The report header always carries your name and institution from **Settings**, whichever engine drafts the report.

**Writing, in reports and reviews**
- **Written the way a human examiner or referee writes.** Every point opens with a plain headline sentence, then says what the work claims, the evidence and why it matters, one problem at a time, argued at the level of the work's reasoning rather than the examiner's own calculations. Plain, everyday words come first, with the document's own term in brackets, for a reader outside the subfield. Substantial corrections and required changes make sense on their own.
- A shared writing guide with examples sets the shape and the tone, and a rewrite pass puts every point into it before the check. The checkers flag stiff phrasing ("leaves open", "establish", "operating point"), long or number-heavy openings, crowded numbers and long lists of references.

**Across the app**
- The sidebar has **Examinations** and **Paper Reviews** sections. **New Examination** (⌘N) adds a dissertation and **New Paper Review** (⇧⌘N) adds a paper; dropped PDFs ask which they are. The welcome screen offers both.
- **Examining Standards** cover paper reviews too: teach preferences for either.
- Numbered lists in exported Word documents keep counting when their items are separated by blank lines, instead of restarting at 1.

## 1.1

**How dissertations are examined**
- **Gemini support.** Sign in with a Google account to examine with Gemini CLI; Google AI Pro and Ultra give higher daily limits. Laurea installs Gemini CLI (and Node.js if needed) from the official sources and checks every download against its published hash. Runs are locked down like the other engines: only file tools in the examination folder and Laurea’s own scripts, shell commands sandboxed without network, no web search, extensions, MCP servers or telemetry, and no local session history.
- **Your institution’s grading scale.** Each criterion is decided as a grade on your scale, then marked within that grade’s range. The case for the grade above is tested as seriously as the case for the grade below. Choose **University of Malta** (the default) or **International** in **Settings → Marking**, or edit the grades and what each means. Each examination keeps the scale it started with.
- **A more independent panel.** Three examiners each read the whole dissertation and look closely at a different part:
  - **Methods**: the method and results.
  - **Field**: the literature and the work’s place in its field.
  - **Holistic**: the argument as a whole.

  Each keeps their own evidence and gives an overall grade before marking the criteria. The chair weights each criterion towards the examiner who leads on it. Where the examiners disagree by a grade or more, the chair weighs the case for the grade above against the case for the grade below.
- **Adaptive thoroughness** is the new default. It maps the front matter at Light effort and examines at Standard. It asks for a focused Thorough second opinion only where the examiners’ marks differ by more than 15% of a criterion’s maximum, or where conflicting evidence could change a mark.
- PDFs are prepared on your Mac before the examination starts: text extraction and the hidden-text scan run locally.
- Isolated figures and tables are viewed as cropped images for closer inspection.
- Revisions reuse the existing report and evidence, reopening only the source pages the change needs.
- The examining standards were rewritten around grades and tidied to about half their former length, with the same workflow.

**The report**
- **Summary**:
  - Close to the word limit, as a readable overview with no page references.
  - Three paragraphs: what the work is, what drives the mark, and a closing assessment of four to six plain sentences on the dissertation as a whole.
  - Never names the student; it says “the candidate” where needed.
- **The examiner’s own voice**: a measured first person (“In my view”). The report never mentions a panel, chair or review behind it.
- **Strengths and weaknesses**:
  - Written as natural academic prose, with the reference at the end.
  - Most important point first.
  - Clear English that isn’t perfect costs little or nothing; awkward phrasing becomes minor corrections instead.
- **Viva questions by level**:
  - 3–5 for a BSc, 4–6 for an MSc, 8–10 for a PhD.
  - Broad, open questions about methodology, outcomes, knowledge of the field, what the dissertation leaves unclear, and limitations.
  - They may focus on a subsection, but never on a specific value or small detail.
- **Substantial corrections**: a new section, before the minor corrections, for rework that takes real effort but no new research. Each follows from a weakness in the report. It can be “None required.”
- **Plain corrections**: each says what is wrong, then what to do, starting with a verb.
- The report checker enforces these rules: it flags a named student or page references in the summary, mentions of a panel or chair, vague corrections, and the wrong number of viva questions for the level.

**Reviewing a draft**
- **Page references highlight what they cite.** Clicking any page reference opens the PDF with the quoted passage, or the figure or table label, highlighted. If neither appears, the sentence that best matches the comment is lightly highlighted, but only when one sentence clearly stands out.
- The editor shows the percentage and grade, for example “72% · B”: for the final mark once the viva mark is in, otherwise for the dissertation mark. The report itself gives marks only.
- **Internal notes** show each examiner’s marks and overall grade, the chair’s marks before calibration, a one-line view from each, and the chair’s ruling on each disputed criterion. They stay in Laurea.
- The summary, the strengths and weaknesses for criteria (a)–(e) (now under one heading), the viva questions and the corrections each fold away.
- **Marks are adjusted one criterion at a time.** The overall calibration slider is gone: it spread whole marks by weight, so small criteria rarely moved. Raise or lower each mark with its arrows; **Your Adjustment** shows the change from the proposed total, and calibration learns from these per-criterion changes as before.
- Typing and mark changes stay responsive: a keystroke redraws only its own field, and a mark change redraws only the marks. Marks, adjustments and results line up in fixed columns.
- Running examinations show their progress in the sidebar. Selected sidebar rows stay readable.
- Settings are arranged in **General**, **Marking** and **Engine** tabs that scroll. The unused default-degree setting has been removed.
- The report’s Markdown source stays internal; you work in the editor.
- A new app icon: a round gold laurel emblem around a checked page, on an indigo-violet background, sized to the macOS icon grid.

**Exporting**
- **The Word report comes last.** Laurea no longer writes a Word file during the examination or on save. **Export Word Report…**, at the end of the report and in the toolbar, produces it after your review and the viva: signed, with the viva and final marks, saved with the examination and shown in Finder. It asks for the viva mark and your signature if either is missing.
- **Date the report** is on by default: the declaration is dated on the day you export, not when the draft is written. Pick another date, or turn the toggle off to sign and date by hand.
- Export always produces the Word report from the current report, and never from another examination.
- Saving is safe while you keep editing: newer edits are never cleared or overwritten.
- The signature appears only in the exported document, not in the editor.
- **More reliable page numbers** for PDFs without built-in page labels: a number taken from a table row or contents entry no longer replaces the real page number, so citations and the checker agree with the PDF.

**Calibration**
- A learned offset needs at least three examinations in which you changed that mark in the same direction. Marks you accept unchanged can strengthen an offset but cannot create or reverse one. Recent decisions carry more weight.
- **Evidence for learned offsets** shows how many examinations support each adjustment.

**Installation and data**
- Laurea reads its examining standards and tools from the app itself. Application Support holds only your examinations, settings, signature, calibration and anything you teach.
- Installing a new version clears earlier teaching and the Examining Standards chat, and removes copies left by older versions, so the standards always match the app. Settings, signature, calibration and examinations are kept.

**Development**
- `dev/check.sh` runs fast offline checks: the Swift type-check, Python, skill validation, the report checker, the Word writer and engine logic. Add `--build` to build the DMG as well. It uses no PDFs, network or assistant sessions.
- `benchmark.py` measures grade agreement on each examination’s own grading scale.

## 1.0

The first release:
- Drafts examiner’s reports for BSc, MSc and PhD dissertations: marks for five weighted criteria, page-referenced strengths and weaknesses, a summary, viva questions with expected answers, and minor corrections.
- A Setup Assistant for the Claude or ChatGPT engine, a report editor with a PDF viewer, overall calibration, and signed Word export.
- Examining Standards for teaching standing preferences, with undoable history.
- Learned calibration for each degree level.
- Hidden-text and instruction-like-text checks.
