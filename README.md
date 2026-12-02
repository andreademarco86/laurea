# Laurea

Laurea is a macOS app for dissertation examiners and paper reviewers.
- It drafts examiner's reports for **BSc, MSc and PhD** dissertations, with suggested marks on your institution’s grading scale, page-referenced feedback, viva questions and corrections. You review the draft, decide the marks and export a signed Word report.
- It reviews **journal and conference papers** before submission, as a referee at the target venue would, on that venue's own form and scale: a recommendation, scores, strengths and weaknesses, questions for the authors and required changes.
- It checks the **corrections** in a corrected dissertation against your report, drafts a supervisor's **feedback on a student's draft**, and **marks a cohort's coursework** against your rubric, into an Excel sheet.

**[Download the latest Laurea for macOS (.dmg)](https://github.com/andreademarco86/laurea/releases/latest/download/Laurea.dmg)** · [Release notes](https://github.com/andreademarco86/laurea/releases/latest) · [Changelog](CHANGELOG.md)

Requires **macOS 14 Sonoma or later** on Apple silicon or Intel, Apple’s Command Line Tools, and one of:
- a Claude account with access to Claude Code;
- a ChatGPT account with access to Codex;
- a Google account for Gemini CLI. Google AI Pro and Ultra give higher daily limits. Whether a Google Workspace or school account works depends on your organisation’s Gemini settings.

Examination, revision and teaching use your signed-in plan’s allowance and any extra usage enabled on that account. [Claude plan usage](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan) · [Codex subscription sign-in](https://learn.chatgpt.com/docs/auth?surface=cli) · [Gemini CLI quotas](https://github.com/google-gemini/gemini-cli/blob/main/docs/resources/quota-and-pricing.md)

## Install and sign in

1. Download `Laurea.dmg`, open it and drag **Laurea** into **Applications**.
2. Install Apple’s Command Line Tools if needed by running `xcode-select --install` in Terminal.
3. Open Laurea. This build is ad hoc signed. If macOS blocks the first launch and you trust the GitHub download, use **System Settings → Privacy & Security → Open Anyway**. [Apple’s instructions](https://support.apple.com/en-us/102445)
4. In the Setup Assistant, choose **Claude**, **ChatGPT** or **Gemini**, click **Install** if needed and click **Sign In…**. Complete the provider’s sign-in in your browser, then return to Laurea. Gemini CLI runs on Node.js: Laurea uses your Mac’s Node.js 20 or later if you have it, or installs its own copy.
5. Set your name, institution, marking weights and optional signature. You can change these later in **Settings**.

To update, quit Laurea and replace the copy in **Applications**. Your examinations, settings, signature and calibration are kept. A new version starts from its own standards, so anything taught in an earlier version is cleared.

## Find your way around

The window has three columns, as in Mail. On the left are the kinds of work: **Dissertations**, **Paper Reviews**, **Supervision** and **Coursework** (**⌘1** to **⌘4**). At the bottom, above the engine status, are **Standards** and **Calibration** (**⌘5** and **⌘6**). The middle column lists the chosen kind's work, with search and a **+** button to add more, and the right column is the editor.

Press **⌘N** to choose what to start, or drop PDFs on a list to add them there. The **Assessment** menu holds the main action for what's open: examine, review, check, give feedback or mark (**⌘R**), revise (**⇧⌘R**), and add the next version (**⌥⌘N**). **File** has **Save** (**⌘S**), **Export** (**⇧⌘E**), **Show in Finder** and **Move to Trash** (**⌘⌫**). **View** shows or hides the PDF (**⌥⌘P**).

## Review a dissertation

1. Drop a PDF on the **Dissertations** list, or press **⌘N** and choose **Examine a Dissertation**. Choose **BSc**, **MSc** or **PhD** and click **Examine**. The list shows the examination’s progress.
2. Open the draft when it’s ready. Click any page reference to check it against the dissertation: the PDF panel opens at that page with the quoted passage, or the figure or table label, highlighted. References to sections, chapters, appendices, figures, tables and algorithms (such as **§3.5**, **Fig. 7** or **Table 2**, or **Methods** in a bracketed list) are links too: the PDF opens where the heading or caption is, and highlights it. If neither appears, Laurea lightly highlights the sentence that best matches the comment, but only when one sentence clearly stands out.
3. Edit the text, and raise or lower individual marks with their arrows; **Your Adjustment** shows how far the total has moved from the proposed mark. The header shows the percentage and grade on your scale: for the final mark once you add the viva mark, and for the dissertation mark until then. Press **⇧⌘R** to request a revision.
4. Add the viva mark after the oral. Press **⌘S** to save as you go. When the report is final, click **Export Word Report…** at the end of the report (or press **⇧⌘E**). Laurea produces the Word report only then: signed with your signature, with the viva and final marks, from the report as you left it, saves it with the examination and shows it in Finder. Export asks for the viva mark and your signature if either is missing. **Date the report** under **Declaration** is on by default, so an undated report is dated on the day you export it. Pick another date, or turn it off to sign and date by hand.

## Review a paper

1. Press **⌘N** and choose **Review a Paper**, or drop a paper PDF on the **Paper Reviews** list.
2. Choose the target venue: a conference such as NeurIPS, ICML, ICLR, ACL Rolling Review, CVPR or Interspeech, or a journal such as TMLR, IEEE TPAMI, Pattern Recognition, the Physical Review journals, Journal of Physics Communications or MNRAS, or an astronomical instrumentation journal such as JATIS, the Journal of Astronomical Instrumentation, PASP, Experimental Astronomy or RAS Techniques and Instruments. For machine learning in astronomy there are the ML4ASTRO conference proceedings and the ML4Astro workshop at ICML. **Other conference** and **Other journal** use general scales. Click **Review Paper**.
3. Check the draft. Click the venue's scale to change the recommendation (a dot marks the proposal); the summary's closing sentence follows it. Adjust the scores and confidence, and edit the text as you would a report; page references open the paper at the cited page.
The review ends with **Before you submit**: a desk check against the venue's page limit, its anonymity rules (author names, self-references, acknowledgements, personal repository links) and the statements it requires, such as the NeurIPS checklist or the Limitations section ACL venues require. These are the problems that get a paper sent back without review. Page limits for the main conferences were checked against their current calls; for other venues, check the call.
4. Click **Export Review** (**⇧⌘E**) for a Word copy of the review.
5. When the paper is revised, click **Add Revised Version…** (**⌥⌘N**) in its review and choose the new PDF. Laurea re-reviews it as the next round, with the earlier reviews as context, and maps what changed. Attaching the authors' response to the previous review is optional. The new review starts with how each earlier point was answered. The list shows the paper's rounds together.

The review contains:
- a summary close to its word limit, ending in an overall assessment, with no page references;
- numbered strengths and weaknesses (W1, W2, …), most important first, each with its location;
- three to six questions for the authors whose answers could change the assessment;
- required changes in three tiers, each tied to a weakness: **major** (new work that a main claim needs, in its smallest form, usually one to three), **moderate** (rework with what the authors already have, including narrowed claims) and **minor** (quick fixes);
- limitations and broader impact, ethical concerns, and confidential comments to the area chair or editor;
- the recommendation, scores and confidence on the venue's own scale.

It is written in your voice as an anonymous reviewer. Three reviewers read each paper independently, looking closely at **soundness**, **novelty** and **clarity**; an area chair settles disagreements, and their ratings are under **Internal notes**. The recommendation follows the most serious problem that survives scrutiny, not the number of weaknesses, and the required changes match it: a minor revision asks for no new experiments. Novelty is judged without web access, so the review never claims for certain that related work is missing.

## Check corrections

1. Open the examination and click **Add Corrected Version…** (**⌥⌘N**) above the marks, then choose the corrected PDF. The check appears beneath the examination in the list.
2. Optionally attach the candidate's list of corrections (a PDF or pasted text), then click **Check Corrections**.
3. Laurea checks every substantial and minor correction from your report against the corrected version: **Done**, **Partly done** or **Not done**, with where the change is. It notes any new problems the corrections introduced and proposes an outcome: **Corrections accepted** or **Further corrections required**, listing what remains. The mark agreed at the viva is not changed.
4. Edit as you would a report, then click **Export Corrections Report** (**⇧⌘E**) for the signed, dated Word copy. A further corrected version can be checked the same way.

## Give feedback on a draft

1. Press **⌘N** and choose **Feedback on a Draft**, or drop a draft PDF on the **Supervision** list.
2. Choose the level (**BSc**, **MSc** or **PhD**), what the draft is (a proposal, one or more chapters, a full draft or a progress report) and, if you like, what the feedback should focus on. Click **Give Feedback**.
3. The feedback is written to the student, as their supervisor: where the draft stands against what the level expects, three to five priorities for the next draft, comments by section, line edits and questions for your next meeting. It never gives a mark or grade. An indicative grade, for you only, is under **Internal notes**.
4. When the next draft arrives, click **Add Next Draft…** (**⌥⌘N**). The new feedback says what improved and which earlier priorities are still open. You can attach the student's notes on what they changed.
5. Click **Export Feedback** (**⇧⌘E**) for a Word copy to send.

## Mark coursework

1. Press **⌘N** and choose **Mark Coursework**, or click **+** in the **Coursework** list. Give the assignment a title, and paste its brief or choose the brief's file (PDF, Word, Markdown or text).
2. Laurea reads the rubric from the brief: the sections and their maximum marks. If the brief gives none, each student gets one overall mark (out of 100, or a total you set). Check the rubric, edit or add sections, and click **Confirm Rubric**.
3. Click **Add Submissions…** and choose the submissions: one zip of the whole cohort with a folder per student, a folder exported from your VLE (one folder or file per student, including Moodle's naming), a zip per student, or the students' files. Each student's folder layout is kept, and tooling folders such as `__pycache__` and `venv` are left out. Reports (PDF, Word, RTF, OpenDocument, PowerPoint), Jupyter notebooks (with their text outputs), code and text files are read. Check the student names, and edit any that are wrong.
4. Click **Mark All**. Each submission is marked on its own against the confirmed rubric, by a single marker that works through the student's files as a tutor would: the report first, then the code and notebooks it describes, checking one against the other. Each student gets a mark per section and feedback of at most 50 words. Student code is never run: it is marked by reading it, and assignments without code are marked on their documents alone. Marking is **Light** by default: a faster, lighter engine setting (Claude Sonnet, or your chosen model at low effort), which suits most coursework and uses far less of your plan. Choose **Thorough**, beside the button, for demanding work such as final-year projects: it uses the model and effort in Settings. Then the whole cohort's marks are compared, and near-identical submissions are found on your Mac. Both appear under **For You to Check**, as prompts to look, never verdicts.
5. Edit any mark or feedback in the table (right-click a student to mark them again), then click **Export Excel…** (**⇧⌘E**). The workbook has a row per student with the marks per section, the total and the feedback, and a second sheet of flags.

Student names, student numbers and email addresses never leave your Mac: each submission is sent for marking with a code such as S01, and the names come back only in the app and the Excel file. Marking reads text, code and notebook outputs; figures and images are not viewed.

## What the report contains

- **Summary**:
  - Close to its word limit (350 words by default), in three paragraphs: what the work is, what drives the mark, and a closing assessment of the dissertation as a whole.
  - No page references; the details are in the criteria.
  - Refers to “the candidate”, never the student by name.
- **Marks and comments**: marks for five weighted criteria, each with page-referenced strengths and weaknesses, most important first.
- **Viva questions**:
  - 3–5 for a BSc, 4–6 for an MSc and 8–10 for a PhD, each with why it is asked and what good and weak answers look like.
  - They are broad questions about methodology, outcomes, knowledge of the field and limitations, not small details.
- **Substantial corrections**: rework that needs real effort but no new research, each following from a weakness. There may be none.
- **Minor corrections**: quick fixes, written plainly for the student: what is wrong, then what to do.
- **Declaration**: your signature and the date.

The report is written in your voice as the examiner. It gives marks only, never a grade or classification. In the editor, the summary, strengths and weaknesses, viva questions and corrections each fold away.

## How Laurea examines

Laurea extracts the PDF text and checks for hidden text on your Mac. It then reads the bibliography and checks every reference against **Crossref, OpenAlex and arXiv**: whether the cited work exists, whether its authors and year match, and whether it has been retracted. Only the cited works' bibliographic details are sent, never anything else from the document. The examination engine then reads the dissertation, reviews its figures and tables with the reference check in hand, and drafts the report. Laurea produces the Word file locally.

Three examiners read each dissertation independently. Each reads all of it but looks closely at a different part:
- **Methods**: the method and results.
- **Field**: the literature and the work’s place in its field.
- **Holistic**: the argument as a whole and whether the conclusions follow.

Each gives an overall grade before marking the criteria, deciding the grade the evidence supports and then a mark within its range. The chair weights each criterion towards the examiner who leads on it. Any criterion where they disagree by a grade or more, or agree on a grade other than the starting grade, is settled by weighing the case for the grade above against the case for the grade below. Marks follow the most serious problems that survive, not how many were found.

Open **Internal notes** at the bottom of the report editor to see:
- each examiner’s marks and overall grade;
- the chair’s marks before calibration;
- a one-line view from each examiner;
- the ruling on each disputed criterion.

The exported report presents only the agreed findings and marks.

**Thoroughness** is under **Settings → Engine**:
- **Adaptive** is the default. It maps the front matter at Light effort and examines at Standard. For a dissertation, it asks for a focused Thorough second opinion, shown under **Internal notes**, when the examiners’ marks differ by more than 15% of a criterion’s maximum or cite conflicting evidence.
- **Standard** is a fixed single pass.
- **Light** suits simple revisions.
- **Thorough** gives deeper technical analysis throughout.

Revisions reuse the existing report and evidence, reopening only the pages the change needs.

## Settings

- **General**: your name, institution and signature, and links to your examinations, standards and calibration notes.
- **Marking**:
  - The marking scheme: each criterion’s weight is its maximum mark, and the criteria and the viva add up to 100.
  - Your **Grading Scale**: **University of Malta** by default, or **International**. You can edit the grades, their lower bounds and what each means.
  - The summary length.

  Each examination keeps the weights, scale and summary length it started with.
- **Engine**: the signed-in subscription (Claude, ChatGPT or Gemini), model and thoroughness. Gemini offers **Adaptive** and **Standard** thoroughness.

## Examining standards and calibration

**Novelty is judged against the literature, not only the document's own references.** Before the panel starts, Laurea searches OpenAlex and arXiv for the closest earlier and recent work, in two rounds: a few topic searches, then follow-ups based on what they found. The reviewers see these works with their abstracts, marked when the document doesn't cite them. Each contribution is then judged as already done, a variant of earlier work, a known method in a new setting, a new combination, or new. A review says something has been done before only when a named work shows it, and credits the novelty plainly when nothing close turns up. This adds about a minute to a run.

**More checks before the panel starts, all on your Mac:**
- **Citations that support their claims**: Laurea fetches the abstracts of the cited works it verified, so the reviewers can check that the citations behind the main claims say what they're cited for.
- **Linked code and data**: when a document links a repository, Laurea clones it shallowly (never running anything) so the reviewers can check the reproducibility claims against what's there.
- **A second opinion from another engine**: if you're signed in to two engines, the other one independently checks the points the panel disagreed on: flagged marks for dissertations, and the area chair's disputed points for papers. Turn it off in **Settings → Engine**.

The panel also checks ethics approval, consent and data protection whenever the work involves people or personal data, and applies a dedicated checklist to work built on large language models or other generative AI. Every piece of work with results gets a statistics check (sample sizes, uncertainties, fair comparisons, multiple comparisons), and the changes and shares stated in the text ("from 0.80 to 0.92, a 15% improvement", "42 of 50 (84%)") are recomputed on your Mac. The few equations the main results rest on are checked for units, simple cases and consistency, and long theses are read chapter by chapter, with a log for each chapter, before anything is judged.

Laurea covers AI and machine learning, computing and ICT, speech and language processing, physics, astronomy and astronomical instrumentation, and related computational fields. [Full list of supported fields](skill/references/domains.md)

In **Standards** (**⌘5**), describe how you want each kind of work done, in plain words: for example, always asking a viva question about reproducibility, or not marking coursework down for code style. Choose the kind of work at the top (**Dissertations**, **Paper Reviews**, **Supervision** or **Coursework**), or open it from the work you're on with **Assessment → Edit Standards for …**. Your request changes that kind's standards. Standing rules can also apply to all work. Your changes are saved on your Mac, are listed by kind of work in **History**, and can be undone until you install a new version of Laurea.

**Calibration** (**⌘6**) learns from how you change the proposed marks, separately for each degree level and criterion. For papers, it learns one tendency across all venues from how you change the proposed recommendation (**Calibration → Papers**).

**Calibration → Agreement** shows how your finished work compares with Laurea's drafts, for dissertations, paper reviews, corrections checks and supervision feedback: how far you move the marks, recommendation or outcome; what happened to Laurea's points in each section (kept, reworded, deleted, or moved between major, moderate and minor); which topics you delete most (statistics, novelty, baselines, reproducibility, clarity, claims, ethics); and how this changes from one version of the standards to the next. An item counts once you've edited or exported it. It needs no engine time, and about ten finished items make a pattern.
- An adjustment needs at least three examinations in which you changed that mark in the same direction.
- Marks you accept unchanged don’t count towards that minimum, but can strengthen an adjustment that points the same way.
- Recent decisions carry more weight, and the evidence in the current dissertation takes priority.

Use **Evidence for learned offsets** to see how many examinations support each adjustment.

## Your data

Laurea sends the material needed for each examination, review or revision to your selected provider. To check references, it sends only the cited works' titles, authors, years, venues, DOIs and arXiv ids to Crossref, OpenAlex and arXiv. To find related work for judging novelty, it sends short topic searches (such as "spiking neural network dedispersion") to OpenAlex and arXiv; Laurea checks each search first, so it never carries the title, authors' names or wording copied from the document. To check citation support, it asks OpenAlex for the abstracts of cited works by their DOI or title. When a document links a code or data repository, Laurea downloads it from its public link (shallowly, nothing is run). Paper reviews are meant for checking a paper before submission. Using one to referee someone else's submission is your responsibility: many venues don't allow sharing submissions under review, or ask you to declare it. Your account’s training and retention settings apply. App runs disable web searches and local provider session history. For coursework, only the brief, the rubric and each student's coded submission are sent: names, student numbers and email addresses are replaced on your Mac first. Examinations, coursework, settings, your signature, calibration history and anything you teach are stored on your Mac in `~/Library/Application Support/Laurea`; the standards themselves are part of the app. [Claude data usage](https://code.claude.com/docs/en/data-usage) · [ChatGPT and Codex data controls](https://help.openai.com/en/articles/7730893-data-controls-in-chatgpt) · [Gemini Code Assist for individuals privacy notice](https://developers.google.com/gemini-code-assist/resources/privacy-notice-gemini-code-assist-individuals)

## Troubleshooting

- **The engine cannot start.** Install Apple’s Command Line Tools. The engine log is at `~/Library/Application Support/Laurea/engine.log`.
- **Examination stops before starting.** Open **Settings → Engine** and check that the selected engine is installed and signed in.
- **Gemini asks you to sign in again.** Open **Settings → Engine** and click **Sign In…**. If a Google Workspace or school account cannot sign in, your organisation has not enabled Gemini CLI for it; use a personal Google account.
- **Export asks for your signature.** Add it in **Settings → General**, then export again.
- **Export says the Word report could not be produced.** Read the message, fix any problem it lists, save with **⌘S**, then export again.
- **The checker says a cited page doesn’t exist.** For PDFs without built-in page numbers, Laurea reads them from the page text and repairs numbers that break the sequence. If a page is still missing, check the citation against the PDF.

[Build from source and development guide](DEVELOPMENT.md)
