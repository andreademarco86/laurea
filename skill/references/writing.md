# Writing points people can read

This applies to every strength, weakness and change in a paper review, and every strength, weakness and correction in a dissertation report. Its readers (the authors, the editor, the examination board, the student) have read the document once. They have not seen your notes, your calculations or anyone else's view. Write every point so that they understand it on a first reading, as an experienced human referee or examiner writes: plainly, in whole thoughts, as if explaining it to a colleague across a table.

## Tone

Write for the editor or examiner: a scientist who knows the field broadly but not this subfield, reading quickly. Aim a little simpler than feels necessary. Plain, friendly and direct, as you would explain it to a colleague over coffee, but never chatty or vague.

- **Everyday words first.** Where an everyday word says the same thing, use it, and give the document's own term in brackets the first time: "false alarms (unmatched candidates)", "finds" for "recovers", "the setting chosen" for "the operating point".
- **Say what it means.** After a number or a technical fact, say in plain words what follows from it: "so the two percentages are not directly comparable".
- **Avoid the stiff phrases** that make reviews hard to read. The checker flags them.

| Stiff | Plain |
|---|---|
| "leaves open whether", "remains open" | "doesn't show whether", "we don't yet know" |
| "I would read these results as…" | "These results show…", "To me this means…" |
| "establish", "cannot establish" | "show", "doesn't show" |
| "burden", "operating point" | "number of false alarms", "the settings chosen" |
| "attribute the gap to" | "say the gap comes from" |
| "insufficient to infer", "the evidence permits" | "not enough to show", "the evidence supports" |

## The shape of a point

1. **A headline sentence** that says the point in plain words, as you would say it aloud: about 6-15 words, with no numbers, symbols or references. "The comparison with the baseline is not like for like." "The test set shares speakers with the training set." "The ablations are well designed."
2. **What the document claims or does**, and where. "The authors conclude that their model is as accurate as the baseline (p. 7)."
3. **The evidence**: the one or two facts or numbers that show the point, each with what it measures. "But Table 3 shows that it needs about three times the compute per image."
4. **Why it matters**, spelled out. Say the reasoning an expert might take for granted, in one sentence. "A detector allowed more false alarms will always find more true events, so equal recall does not mean equal sensitivity."
5. In a change or correction: **what to do**, and why that would settle it.

**Length.** In a paper review, three to five sentences. In a dissertation report, a strength or weakness is much shorter: **one or two sentences, about 20-45 words**, the headline and the single most important reason, with one reference. The board reads many of them, most of its members are not specialists in the topic, and the details belong in the corrections and the viva.

**One problem per point**: if you reach for "also", or a second problem, split the point or drop the weaker part.

## Argue at the level of the paper's reasoning

Raise each problem as a problem with the document's argument, not as a step in your own working. If you checked something by calculation, give its result and what it means in one plain sentence, and leave the derivation out.

> Working shown: "The 95% interval uses the binomial standard error √(p(1−p)/n) with n = 12,000 frames, but frames within an utterance are correlated, so the effective n is closer to the 400 utterances and the interval would be roughly 5.5 times wider."
>
> Argument: "The confidence intervals are too narrow. Table 4 treats each of the 12,000 frames as an independent sample, but frames from the same recording are closely related. Counted by recording, the intervals would be several times wider, enough to cover the 1.2-point gain that the paper presents as clear."

## Words

- **The document's own names for things.** Explain a term in a few plain words the first time it appears. Never use a term the document doesn't, or shorthand from your notes.
- **People and things do things.** "The authors compare", "Table 4 shows", "I could not find". Not abstract nouns as subjects ("the generalisability of the evaluation remains open") or noun stacks ("single-split test accuracy variance reporting").
- **Say what you think as you would say it aloud.** "I am not convinced that…", "It is not clear to me how…", "I would like to see…", "This is a careful piece of work". Not "I would read it as evidence for that case".
- **Few numbers.** Only the two or three that make the point, each with what it measures.
- **Short references** where the sentence uses them: one or two per point, not a list of every page the point touches.

## Examples

A weakness, at three levels:

> Too technical: "Similar recovery comes with substantially different candidate loads. Exact mode and the baseline produce about 484 and 77 unmatched candidates per file. I would read these results as recovery at two stated operating points; they leave open completeness at the same candidate burden."
>
> Plain, but still precise: "The comparison with the baseline isn't like for like. Both searches find about 99% of the injected signals, but the new method raises about six times as many false alarms (unmatched candidates: 484 against 77 per file). A search that accepts more false alarms will usually find more real signals, so the two percentages don't show that the methods are equally sensitive. A fair comparison would set both to a similar number of false alarms."
>
> Too simple: "The comparison is unfair because the new method has more false alarms."

The middle one is the target: plain words, the reasoning spelled out, and every fact the reader needs.


A weakness:

> Hard to read: "Similar aggregate accuracy is an incomplete account of the baseline comparison. The method uses 3.1× the inference compute, and with different augmentation and tuning these results cannot establish equivalent efficiency or attribute the gap to the attention module (Fig. 4, p. 6, Tables 2–3, p. 7, pp. 8, 12, Supplementary Fig. 1)."
>
> Readable: "The efficiency comparison is not like for like. The authors conclude that their model matches the baseline at a lower cost (p. 7). But Table 3 shows that it needs about three times the compute per image, and the two models were trained with different augmentation. So the results cannot show what the attention module itself adds."

A strength:

> Hard to read: "The per-stage accounting renders the dominance of off-chip access in the energy budget legible (Table 2, Supplementary Table S2)."
>
> Readable: "The energy budget is easy to follow. The authors break it down stage by stage, so it is clear that most of the energy goes on reading off-chip memory, and they explain why (Table 2)."

Dissertation points, short and plain:

> Hard to read: "Absence of a speaker-disjoint partition compromises the generalisability inference (§4.2, p. 33, Table 5.1, pp. 41–43)."
>
> Readable: "The test set shares speakers with the training set. The model may partly be recognising voices, so the reported accuracy is probably too optimistic (§4.2, p. 33)."

> Too long and technical: "The user study leaves the principal effectiveness questions unresolved. The method specifies logging of interaction traces, but only self-reported acceptance measures were retained for analysis. These responses support conclusions about initial acceptance, while recommendation accuracy and the effect of personalisation remain unquantified (§4.6, p. 52 and §5.3, p. 61)."
>
> Readable: "The user study shows that people liked the app, not that its recommendations helped them. Only questionnaire answers were kept, so the personalisation was never measured in use (§5.3, p. 61)."

> Strength: "The software was tested carefully. Unit tests cover the main features, and end-to-end tests check that the parts work together (§5.1, p. 58)."

A change:

> Hard to read: "Label the theoretical curve as an idealised reference and describe the mechanism without assigning it the entire plotted gap (Fig. 3, p. 24). (W3)"
>
> Readable: "Please compute the theoretical curve in Fig. 3 in the same way as the measured points, or say clearly that it is an idealised upper bound. If a large gap remains after that, the explanation the paper gives for it will be much more convincing. (W3)"
