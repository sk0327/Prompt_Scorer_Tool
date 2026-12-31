# Prompt Quality Scorer: project report

## Summary
The tool scores a set of generated prompts and explains each problem. On synthetic data the rule-based checks
find the planted faults they cover, and rarely flag clean prompts. Contradiction and human-likeness are built
but have never been run with a real model or compared with human ratings.

## Results
Method: rule checks plus word-overlap similarity. No language model.

| Set | Prompts | Faults found, checks that ran | Faults found, counting contradiction | Clean prompts wrongly flagged |
|---|---|---|---|---|
| dev (used while building) | 155 | 78 of 78 (100%) | 78 of 92 (85%) | 3 of 63 (5%) |
| spread | 12 | 1 of 1 | 1 of 1 | 0 of 11 |
| holdout (run once at the end) | 57 | 24 of 24 (100%) | 24 of 30 (80%) | 0 of 27 (0%) |
| dev, automatic rules only | 155 | 78 of 78 (100%) | 78 of 92 (85%) | 29 of 63 (46%) |

Targets in the brief: at least 80% of planted faults found, no more than 10% of clean prompts flagged.
Both are met with hand-written rules. The holdout figure is exactly at the 80% line until contradiction is run.
The 10% target is NOT met with automatic rules.

### Why these numbers are optimistic
- All data is synthetic, and the same author wrote the prompts and the rules.
- The holdout prompts for the added domains were written alongside their rules, and were visible during the
  work. Some were lengthened to fit the word limits. The repetition and similarity rules were changed after
  they were written. Holdout scores were not used to change anything.
- A fair test needs prompts written by someone else.

## What works
| Check | How it works |
|---|---|
| Persona use | Number matching for age, budget and size; patterns or synonyms for profiles |
| Intent and trigger | Patterns per domain, or automatic rules |
| Spread | Flags a value used in more than 60% of prompts; counts per value are reported, including unused ones |
| Repetition | Openings, closing questions, 5-word phrases, and a first word opening over 20% of a persona's prompts |
| Similarity | Word-count cosine within a group, plus 70% shared content words across the whole set |
| Length | Word limits for keyword, standard and conversational prompts |

- Goes further than the current set check: it keeps both of its rules and adds those above.
- Every finding names the prompt (or the persona or set) and says what is wrong.
- Thresholds are in configuration. Rule checks give the same result for the same input.
- A check that fails, or a model that is unavailable, is skipped and reported.
- Command line (`pqs`), Python package, tests, and an optional web app.

## What does not work yet
- **Contradiction:** no model replies have been collected, so it has found nothing so far.
- **Human-likeness:** no model ratings and no human ratings yet, so it is unvalidated.
- **Sentence embeddings:** the brief suggests them. The default compares words, so a paraphrase with different
  words is missed. The model option exists (`pip install .[model]`, similarity method "model") but has not been run.
- **New domains:** without hand-written rules, nearly half of clean prompts are flagged.
- **English only:** other languages skip the text checks and say so.
- **First-word rule:** with small persona groups, two prompts can exceed 20%, so it reports often.
- **Spread:** only over-use is flagged. Unused values are listed but not flagged.

## What to try next
1. Run the model checks on dev, then holdout, and record recall and false flags.
2. Collect ratings from two or more people and compare them with the model.
3. Have someone else write a new test set, and report on that.
4. Calibrate the embedding model on dev and compare it with word overlap.
5. Grow the synonym lists or write rules for each new domain before relying on its scores.

## Test bench
The web app's test bench reads free text with rules of thumb that are separate from the scored checks, so
they do not change the results above. On the 155 dev prompts it guessed the domain correctly for most
(128 of 155) and spotted 7 of the 14 planted contradictions, with no false alarms. That is measured on the
project's own data, so expect less on other text. The written review on the
test bench is also rule-based and has not been checked against human judgement.

## Scope note
The brief lists a user interface as out of scope. The web app was added later on request. The package and
command line work without it.

## Libraries, models and licences
| Item | Used for | Licence |
|---|---|---|
| pydantic | input format | MIT |
| pytest | tests | MIT |
| Flask | web app (optional) | BSD-3-Clause |
| gunicorn | web server (optional) | MIT, not verified here |
| sentence-transformers | embeddings (optional, not run) | Apache-2.0, not verified here |
| all-MiniLM-L6-v2 | embedding model (optional, not run) | Apache-2.0 |
| Bricolage Grotesque, Instrument Sans | web fonts from Google Fonts | SIL OFL, not verified here |

## Data and keys
All prompts and personas are synthetic. The web app calls no AI service and needs no API key.
Do not upload client data to a public deployment.

## Open questions from the brief
Where the code will live, which model and budget, who gives the human ratings, and whether English is enough.
