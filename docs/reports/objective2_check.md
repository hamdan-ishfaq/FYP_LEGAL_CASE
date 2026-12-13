# Objective 2: hand check of the structure labels

**Date:** 2026-12-13 · **Sample:** 30 argument labels and 30 citation-treatment labels drawn at
random (seed 7) from the FST judgments in `data/build/structure.db` (D-013). The sample with
every label is in `objective2_sample.txt`.

A label counts as right only when the sentence really is that side's argument (or the court's
use of the case) and the sentence is complete enough to read on its own.

| Label | Right | Share | Errors found |
|---|---|---|---|
| Argument and its side (appellant / department) | 22 / 30 | 73% | 3 sentences are the court's narrative or a quotation, not an argument (A03, A16, A20); 2 follow-on sentences kept the wrong side (A14, A24); 2 fragments cut by sentence splitting (A10, A28); 1 unclear (A18) |
| Treatment of a cited case (followed / distinguished / cited by a side) | 29 / 30 | 97% | 1 counsel's argument labelled as the court following the case (T17: "Reliance was placed on …" in a summary of the appellant's case) |

## What this means

- Citation treatment is reliable enough to show in the app and to use in briefs.
- Argument side labels are right about three times in four. The common error is a follow-on
  sentence ("He further asserted …") inherited from the wrong speaker, and court narrative
  inside the arguments section. The app shows each label with its sentence, so a user can see
  the mistake; the labels are not used for any automatic decision.
- Next (FYDP-II): ask the model to confirm the side only for follow-on sentences, which is
  where most errors are, and recheck on a fresh sample.

This is a first check by one reviewer; a second team member should re-mark the same 60 labels
so agreement can be reported.
