# English-to-CBit Translation Acceptance

## Purpose

The acceptance corpus is a repeatable probe of the real ACE + English Resource
Grammar (ERG) integration. It records parser evidence and the translator's
current decision for each input. It is not a claim that every sentence should
translate: `NEEDS_REVIEW` is correct whenever the current transfer cannot
preserve the meaning safely.

The corpus contains 120 manually selected sentences in twelve groups:

| Prefix | Area | Cases |
|---|---|---:|
| B | Basic sentence structures | 10 |
| P | Properties and descriptions | 10 |
| Q | Determiners, quantity and number | 10 |
| N | Negation and polarity | 10 |
| R | Relationships between events | 10 |
| PR | Pronouns and reference | 10 |
| QN | Questions | 10 |
| S | Commands, requests and speech acts | 10 |
| M | Modality and uncertainty | 10 |
| T | Time and location | 10 |
| C | Complex constructions | 10 |
| A | Ambiguity and semantic traps | 10 |

Case IDs are stable identifiers. Preserve them when changing the corpus.

## Run order

Run from the repository root with the project virtual environment active.

First verify that the translation package and its tests import:

```bash
python -m unittest discover -s tests/translation -p 'test_*.py'
```

Then run the complete repository suite. The translation test directory is a
Python test package so recursive unittest discovery includes it:

```bash
python -m unittest discover -s tests
```

Finally run the real ACE/ERG corpus and preserve MRS and DMRS evidence:

```bash
python scripts/translation_acceptance.py \
  --output /tmp/eru-translation-acceptance.json
```

To inspect only selected cases:

```bash
python scripts/translation_acceptance.py \
  --case N01 --case R01 --case QN08 --case S03 \
  --output /tmp/eru-translation-targeted.json
```

The script uses the default local ACE and ERG paths documented by the
translator. Override them with `--ace` and `--grammar` if necessary.

## Polarity and modifier separation

Negation is represented in the proposition metadata as
`{"polarity": "NEGATIVE"}`. Tense and supported aspect values are represented
in the CBit `MODIFIER` slot. These are separate semantic dimensions in the
draft representation, so a negative past-tense event must retain both rather
than being rejected because the modifier slot cannot contain two values.
The transfer must not encode negation a second time as `MODIFIER=NEGATED`.

This does not relax other limits: combinations of tense and progressive aspect
still require review until the approved CBit representation can preserve both
without overloading a single modifier field.

## Result interpretation

- `TRANSLATED`: the selected parse was transferred into the current CBit
  draft representation. This does not mean the sentence's claim is true.
- `NEEDS_REVIEW`: the parser ran, but the translator abstained because the
  meaning was ambiguous, unsupported, unresolved, or not representable.
- `HARNESS_ERROR`: the runner encountered an exception. This is an
  infrastructure or implementation failure and must be investigated.
- No parse: the grammar did not return an analysis for the input. This is
  distinct from a successful parse that the transfer layer cannot represent.

A high `NEEDS_REVIEW` count is not automatically a bad result. The warnings
and raw parser structures determine whether the abstention is justified or
whether a supported construction has been missed.

## Evidence file

The JSON output stores:

- the stable case ID and original input;
- overall status and selected CBit draft, if any;
- parse count and selected parse rank;
- raw MRS text for each retained parse candidate;
- MRS predicate inventory;
- DMRS nodes and links;
- transfer warnings and documented current limitations.

Keep the JSON file with the exact commit SHA used for the run. It is the
baseline evidence for defect triage and regression comparisons.

## Defect triage

For every suspected defect, record:

1. case ID and exact input;
2. parser parse count and preferred parse rank;
3. relevant MRS/DMRS evidence;
4. expected semantic structure, including event participants and relations;
5. actual CBit draft or abstention warning;
6. whether the problem is parser ambiguity, semantic transfer, CBit
   representability, or an infrastructure error;
7. severity and a focused regression test.

Do not patch from the English sentence alone when MRS/DMRS evidence is
available. Do not promote an ambiguous parse to a single meaning merely to
increase the translated count.

## Acceptance gates

A change is not accepted merely because the unit tests pass. It must also:

- preserve the meaning represented by the selected parser analysis;
- preserve all supported event participants, predicate-specific roles,
  properties, polarity, modality, time, and event relationships;
- refuse unsupported scope, reference, or sentence-force structures with a
  specific reason;
- avoid duplicate semantic claims when ERG repeats an EP for a shared entity;
- avoid treating an assertion as established truth;
- retain raw parser evidence for real-parser regressions;
- pass the focused translation suite and the complete repository suite.

The real ACE/ERG run is required after transfer-rule changes. Unit tests built
from synthetic MRS fixtures are necessary but are not a substitute for that
integration run.
