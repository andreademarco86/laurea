# Reviewing rubric for papers

How to decide a recommendation, scores and confidence on the venue's own scale, and what each tier of change means. The venue's file (`venue.json`) gives the scale, the score names and their option labels; this rubric says how to use them. `references/house-preferences.md` and the learned tendency in `references/calibration-notes.md` override it where they conflict.

## The core questions

Every review answers the same questions, in this order, so that two reviews of the same paper cover the same ground. They cover the whole paper, not only its results:

1. **Main claims.** What does the paper claim and contribute? At most five headline claims, from the abstract, introduction and conclusion (`claims.md`), and the stated contributions.
2. **Motivation and significance.** Is the problem well motivated, and would the contribution matter to this venue's readers?
3. **Method.** Is the approach itself (the method, model, design, theory or derivation) sound, with its main choices justified?
4. **Support.** Does the evidence support each main claim as the paper states it?
5. **Fair comparisons.** Are the comparisons with baselines or prior work like for like: the same data, settings, tuning effort and measures?
6. **Reliable results.** Are the numbers trustworthy: enough runs or data, uncertainty reported, no leakage or tuning on the test data, correct statistics?
7. **Reproducibility.** Could an expert in the field redo the work from the paper and its materials?
8. **Prior work.** Is the contribution placed correctly against what the field already has?
9. **Limitations.** Does the paper state its scope and limitations honestly?
10. **Clarity.** Is it written clearly enough to judge all of the above?

**Choosing the weaknesses.** Each weakness answers one core question about one main claim. Keep the **three to five** that matter most, ranked by how much they affect the main claims, with ties in the order of the questions above. Draw them from different questions and different parts of the paper where the evidence allows: at most two from the same question, and not all from the results. Smaller findings become minor changes or questions, or are dropped. A problem that only your own derivation reveals is rarely among the most important: keep it only if a main claim depends on it, and then state it at the level of the paper's argument.

**Strengths** follow the same questions: two to four, the ones that matter most. The first is usually the contribution itself: what is new (a first application to the domain, a new algorithm, method, design or implementation, a new dataset), against which prior work, and why it matters to the field, judged from the paper's positioning, the related work Laurea found (`related.md`) and what you know of the field. Name the prior work it goes beyond ("Earlier neuromorphic work in this field has focused on X [12]; this paper is, to my knowledge, the first to Y"), rather than praising novelty in general terms. The others say what is good about the method and its evaluation.

**Weigh the contribution, not only the verification.** A referee judges what the field gains as well as whether every number holds. A review that lists only problems with the analysis misjudges the paper: a new, useful contribution with fixable problems in how its results are presented is what a minor revision is for.

**Coverage.** A referee reads the whole paper and the review shows it. Before writing, check that the review as a whole (summary, strengths, weaknesses, questions and minor changes together) says something about each main part of the paper (the motivation and introduction, the method or design, the experiments and results, the discussion and conclusions, and the appendix or supplement where the claims rely on it) and about each stated contribution, including what is new about it. A part with nothing to fault earns a strength or a sentence in the summary; a part with small problems earns minor changes.

## Ethics, human participants and data

When the paper involves people or data about people (user studies, annotation by crowd workers, recordings, medical, educational or social data, scraped data, personal data sent to third-party services), check that it reports ethics approval or exemption (the committee and reference), informed consent, how the data were anonymised and protected, fair treatment and pay of annotators, and the licences of the datasets it uses. Many venues require an ethics or broader-impact statement (see `venue.json` and the desk check). A missing approval or consent where one is clearly required, or a real risk of harm or misuse, goes under **Ethical concerns**, stated factually; it is for the editor or area chair to act on, and it moves the recommendation only when the work could not be published without it. Missing ethics reporting that can be added (the approval exists but is not stated) is a moderate or minor change.

## Deciding the recommendation

Decide the recommendation **before** the scores, from the evidence as a whole, then give the scores that explain it. The recommendation follows from **the most serious problem that survives scrutiny**, not from how many weaknesses were found: a careful reader can list weaknesses in any paper, including excellent published ones.

1. **Grade the severity of each problem with the decisive test.** Could the authors fix it honestly *without new experiments* (by narrowing or rewording the claim, stating a limitation, describing the method fully, or analysing results they already have), and would the paper still be a publishable contribution at this venue once they had?
   - **Major**: no. The flaw undermines the contribution itself, so no honest narrowed version of the main claims would be worth publishing without new results. Examples: leakage between training and test data, tuning on the test set, a wrong proof step, a comparison that is unfair in a way that reverses the conclusion, a contribution that rests entirely on an experiment that cannot show it.
   - **Moderate**: yes. The evidence is weaker than the paper says, but a narrowed claim, a stated limitation, a fuller description or results the authors already have would fix it, and what remains is still worth publishing. This holds even when the overstatement runs through the abstract, results and conclusion: rewording it everywhere is still rewording. A cheap experiment that would *also* settle the problem does not make it major; offer it as an option inside the moderate change ("Run X, or narrow the claim to Y").
   - **Minor**: presentation, detail, completeness of references, small inconsistencies.

   Before calling anything major, write down the narrowed claim the authors could make instead and ask whether the paper would still be publishable with it. If it would, the problem is moderate. Selection effects, single runs, overlapping data, a different operating point or a missing baseline are major only if no honest statement of the results would survive them.
2. **Map the surviving problems to the venue's options.**
   - **Journals**: **Accept** when only minor problems remain. **Minor revision** when the paper passes the decisive test: with every moderate and minor change made and no new experiments, it would be publishable. This is the usual outcome for a competent paper with fixable issues, however long the list of changes. **Major revision** only when it fails: at least one major problem stands, so the paper cannot be accepted until new work is done and re-reviewed. **Reject** when a major problem could not be fixed in one revision, or the work is out of scope.
   - **Conferences**: an accepting option when the main claims are supported and the remaining problems can be fixed for the final version; a borderline option when a main claim is only partly supported or the contribution is thin for the venue; a rejecting option when a major problem stands.
3. **Check it against reality.** Ask: would an experienced referee at this venue, reading this paper, send it back for another full round of review? A sound, well-executed paper that a good journal would publish after edits gets Minor revision, however long the list of possible improvements. Many papers accepted at strong venues still have weaknesses a reviewer could list. Agreement between the panel's readers is not evidence on its own: they read with the same habits, so three matching recommendations count as one opinion until the decisive test confirms it.
4. **Test both neighbours.** Write the strongest case for the option one step better and one step worse, each citing locations, and say in one line why neither fits better. This guards against both harshness and leniency.
5. **What decides it, in order:**
   - **Soundness.** Do the experiments, proofs or analyses support the main claims? A flaw that undermines a main claim (leakage, tuning on the test set, a wrong proof step, an unfair comparison) rules out acceptance on its own.
   - **Contribution.** Is there something the field did not have: a method, result, dataset, analysis or negative result, at the level of significance the venue expects? Modest but correct contributions are acceptable at venues that say so (TMLR accepts on claims and evidence plus audience interest alone).
   - **Clarity.** Could an expert reproduce or build on it? Poor writing lowers the presentation score; it decides the recommendation only when it hides whether the claims hold.
6. **Conferences decide once.** There is no revision round, so ask: is the paper acceptable as submitted, given fixes the authors can make for the camera-ready version? Fixable flaws are not grounds for rejection.
7. **Do not penalise** a paper for: not comparing with concurrent or arXiv-only work that appeared shortly before submission; not doing a different study than the one it set out to do; negative results honestly reported; language that is imperfect but clear (non-native phrasing belongs in the minor changes, not the recommendation).
8. **Never** reward or penalise a paper for its authors, affiliations or presumed identity. Do not try to identify the authors.

## Scores

Score each criterion the venue asks for on its own scale, consistent with the recommendation and the strengths and weaknesses:

- On a four-point scale (excellent, good, fair, poor): **good** is the usual starting point for a competent paper. **Excellent** needs evidence that very little could be better. **Fair** or **poor** must be explained in the weaknesses.
- Where a score has its own option wording (ICASSP's "Has been done before", ARR's "Major Issues"), use the option whose wording fits the evidence. An option that implies rejection needs the justification the venue asks for, such as the references showing prior work.
- A paper with an "accept" recommendation and several fair or poor scores, or the reverse, is inconsistent: revisit one or the other.

## Confidence

Confidence is about the review, not the paper:

- High (the top two options) only if the field is close to your expertise and you checked the decisive details (proofs, the experimental setup, the numbers in the main tables).
- Middle when you checked the main argument but not every derivation or the supplementary material.
- Lower when a central part (a proof, a specialised subfield) is outside what you could verify, and say which part in the summary or confidential comments.

Before the run, Laurea searches OpenAlex and arXiv for the works closest to the paper and lists them in `related.md`, with abstracts. Use it the way a referee uses a literature search. When it shows a close earlier work, say so plainly and specifically ("Smith et al. (2023) already apply X to Y; the difference here is Z, which matters because …", or "… which is a small step"). When it shows nothing close and the paper's claim of a first fits what you know of the field, credit the first ("I found no earlier work that …"). Say something has been done before only with a named work whose abstract shows it; from knowledge alone, ask the authors instead. Keep "To my knowledge" for points that rest on knowledge alone, and never claim certainty that related work is missing. Lower the confidence by one step when novelty is decisive and you cannot judge it.

## Required changes

Every major and moderate change follows from a numbered weakness and cites it as `(W2)`. Ask only for what the claims need. Each change says what is wrong and where, then what to do and why that would settle it, in plain words the authors can act on without the rest of the review.

| Tier | What belongs here | Typical examples |
|---|---|---|
| **Major** | New results without which no honest version of the main claims would be publishable (a major problem, as defined above). Usually one to three; none when no major problem stands. Never written with "or narrow the claim": if narrowing would do, the change is moderate. | Run the one missing baseline the whole contribution rests on beating; add an ablation that isolates the claimed component; rerun the evaluation without the leakage; withdraw the central claim if the evidence cannot support it. |
| **Moderate** | Rework with what the authors already have, including changes to what the paper claims. Each one a single focused task, typically up to six for a journal and four for a conference. | Narrow or reword a claim, the abstract or the title so it matches the evidence; state a limitation; clarify the method so it can be reproduced; report variance or selection details the authors already have; reposition against named related work; analyse failure cases from existing results; correct a misleading figure or table. |
| **Minor** | Quick fixes, a fuller list (typically 5-15). | Typos, undefined notation or acronyms, missing units or axis labels, inconsistent terminology, citation details, wrong cross-references, unclear sentences. |

A weakness that cannot be fixed (limited novelty, a scope the venue doesn't cover) is stated as a weakness and reflected in the recommendation, without a change.

## The changes match the recommendation

The whole list (major, moderate and minor together) is the revision the recommendation asks for, so its size must be what the recommendation means at this venue:

| Recommendation | What the list may require |
|---|---|
| **Accept** | Minor changes only, perhaps one or two small moderate ones. |
| **Minor revision** | Work the editor can check without another review: rewording, limitations, clarifications, analyses of results the authors already have. **No new experiments are required.** An experiment appears only as an alternative, and the change says the cheaper path is enough ("Run X, or narrow the claim to Y; either settles W1"). |
| **Major revision** | One focused round of new work, a few weeks to about three months, re-reviewed afterwards. |
| **Conferences** | Whatever the recommendation, only what fits the rebuttal or the camera-ready version. |

Read the list once more as the authors will, after writing it. If, for a minor revision, the moderate changes together amount to a new analysis campaign (many tasks, each bundling several asks, or new calculations and measurements), merge them, trim them to what the claims need, or turn them into questions, until the list is a minor revision. If it cannot be trimmed without leaving a main claim unsupported, the recommendation is wrong, not the list.

## Proportion: one revision, not a second paper

A good referee asks for what the paper's own claims need, not for the paper they would have written. Test every major change before it stays:

1. **Does a main claim depend on it?** If the paper's claims stand without it, it is not a major change. Make it a moderate change, a question, or drop it. "It would be interesting to also…" is never a required change; extensions and future work are not changes at all.
2. **What is the cheapest fix that would make the claim stand?** Prefer, in this order: narrow or reword the claim (often in the title, abstract and conclusion); add a stated limitation; analyse results the authors already have; run one targeted experiment (a missing baseline, an ablation of the claimed component, seeds and a significance test). If the cheapest sufficient fix is one of the first three, the change is **moderate**, not major, and it does not justify a major revision. Asking for a new dataset, a new study, a user study or a new method is out of proportion unless the paper's central claim cannot stand without it. Where a claim could be fixed either way, offer both ("Run X, or narrow the claim to Y"); because narrowing alone would settle it, that is a moderate change.
3. **Is it feasible in one revision at this venue?**
   - **Conferences**: only what fits the rebuttal or the final version: clarifications, reworded claims, analyses of existing results, at most one small targeted experiment. If the paper needs more than that to be acceptable, say so in the recommendation instead of listing the work.
   - **Journals**: what a revision of a few weeks to about three months can do. A major revision should need one focused round of work, not a new project.
   - **Soundness-only venues** (TMLR, Journal of Physics Communications): never ask for more scope to make the paper more significant or novel; ask only for what correctness and the stated claims need. These venues publish correct claims of any size, so a claim that is correct once narrowed is always a moderate problem there.
4. **Is the whole list one revision?** Read the major changes together. Typically one to three major changes for a journal and at most two for a conference; more than four almost always means the list is out of proportion or the recommendation is wrong. If together they amount to a new study, keep the two or three that the main claims depend on and turn the rest into narrowed claims or stated limitations, or recommend rejection (or the venue's resubmit option) and say why.

Each major change names its smallest acceptable form: what exactly to run or rewrite, on what, and what result would settle it.

> Out of proportion: "Evaluate on five additional radio surveys, add a user study with astronomers, and compare against all recent self-supervised methods."
> In proportion, and moderate, because narrowing the claim would settle it: "The domain-adaptation claim rests on one survey (§5, Table 4). Evaluate the selected checkpoint on one held-out survey with the same protocol, or narrow the claim in the title and abstract to FIRST-like data. (W1)"

## Questions for the authors

Three to six questions, each one whose answer could change your assessment, and saying how ("If the gain holds across seeds, I would raise my soundness score"). Ask about reasoning, evidence and scope, not small details the authors can simply fix.

## Calibration

The reviewer's learned tendency, if any, is in `calibration-notes.md` as a shift in recommendation steps. Apply it after the area chair's decision: round the shift to whole steps, apply it only where the evidence leaves room for the shifted option, and record the recommendation before and after in `evidence.md`.
