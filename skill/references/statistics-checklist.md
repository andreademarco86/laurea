# Statistics and uncertainty: checklist for every field

## Scope

Use for any work that reports measurements, experiments, simulations, user studies or comparisons, in every field, alongside the field's own checklist (which adds field-specific practice, such as error propagation and fits in `physics-checklist.md`, or significance tests for word error rates in `speech-language-checklist.md`). Judge proportionately: the more a conclusion rests on a small difference or a small sample, the more the statistics matter. Skip items that do not apply. Log every hit with section, page and severity.

## Data and design

- **Sample size stated** for every result: the number of runs, seeds, folds, test items, participants, observations or sources, so the reader can judge how much a number could move by chance.
- **The unit of analysis is right**: participants, not their individual responses; patients, not images; independent runs, not epochs. Repeated measures of the same unit are not independent samples.
- **Planned, not chosen afterwards**: the metrics, test sets and analyses were fixed before the results were seen, or the paper says which were exploratory. Many metrics or subsets tried and the best reported is selective reporting.
- **Training, tuning and test data kept apart**, so that the reported numbers are not fitted to the test set (the field checklist says how leakage arises there).

## Uncertainty

- **Every headline number has an uncertainty**: a standard deviation over runs or seeds, a confidence interval, a standard error, or an error bar, with what it is stated ("mean ± standard deviation over five seeds").
- **The right spread**: a standard deviation describes the variation; a standard error or confidence interval describes how well the mean is known. Bars on a plot are labelled with which they are.
- **Small samples handled honestly**: with three runs or a dozen participants, intervals are wide; say so rather than reporting means alone.
- **Systematic uncertainty** (calibration, model choice, the choice of test set) considered as well as random variation, where it can move the result.

## Comparisons and significance

- **A difference is compared with the noise**: a gain smaller than the run-to-run spread is not shown to be real. Close comparisons need a test, a confidence interval on the difference, or at least the spread of both.
- **The test suits the data**: paired tests for systems evaluated on the same items (matched pairs, bootstrap, permutation); non-parametric tests for ordinal ratings such as Likert items; the assumptions of a t-test or ANOVA at least plausible.
- **Multiple comparisons**: many systems, metrics, subgroups or hypotheses tested raise the chance of a false positive; correct for it (Bonferroni, Holm, false discovery rate) or say the results are exploratory.
- **Effect sizes, not only p-values**: how big the difference is, in the units that matter, alongside whether it is significant. "Significant" is used only with a test behind it, never to mean "large" or "important".
- **Null and negative results** reported as such, with the uncertainty that shows how large an effect could have been missed.

## Reporting

- **Numbers quoted to the precision the uncertainty allows**: no more significant figures than the error supports.
- **Percentages and percentage points kept distinct**: a rise from 80% to 84% is 4 percentage points, or 5% relative.
- **Averages say what is averaged** (macro or micro, per item or per class, mean or median), and skewed data use the median or show the distribution.
- **Correlation is not presented as causation**, and regression results state what was controlled for.

## Threats to validity

- Single runs or a single test split presented as conclusive.
- Error bars with no statement of what they show.
- A best-of-many result (seeds, configurations, prompts, metrics) presented as typical.
- Tests applied to non-independent samples, or ordinal data treated as interval data without comment.
- Many subgroup results with no correction, and the significant ones highlighted.
- Claims of "no difference" from an underpowered comparison.

## Level expectations

- **BSc**: results reported with their sample sizes, repeated runs or a measure of spread where results vary, and no claim of significance without a test.
- **MSc**: as BSc, with uncertainties on the headline results, a suitable test or interval for the key comparisons, and correct statistical language.
- **PhD**: statistics at the standard of the field's journals: planned analyses, appropriate tests with effect sizes, multiple comparisons handled, systematic uncertainties considered.
