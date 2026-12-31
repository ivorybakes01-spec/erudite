# Translator acceptance corpus — baseline 2026-12-31

## Scope

The first real ACE/ERG acceptance run contains 120 sentence invocations across 12 groups of 10. It is a baseline, not a claim of broad English coverage. Two inputs repeat earlier sentences (B03/P01 and B01/Q02), so there are 118 distinct surface sentences.

Baseline result: **33 TRANSLATED, 87 NEEDS_REVIEW**. A `NEEDS_REVIEW` CLI exit status of 1 is the documented abstention path; it is not by itself a Python crash. The run also emitted the same `runpy` warning on every invocation because `eru.translation.__init__` eagerly imported the CLI module.

| Group | Translated | Needs review | Main observed gaps |
|---|---:|---:|---|
| B — basic structures | 8/10 | 2/10 | SEND prepositional recipient; prepositional participant attachment |
| P — properties | 5/10 | 5/10 | predicative adjectives; some adjective lexemes |
| Q — quantity | 4/10 | 6/10 | universal/existential/negative quantifiers; cardinals; degree/quantity; adjunct scope |
| N — negation | 0/10 | 10/10 | negation target resolution; negative quantifiers; aspect/polarity combinations |
| R — event relations | 3/10 | 7/10 | causal/conjunction handle resolution; while/when; directional adjuncts; graph connectivity |
| PR — reference | 2/10 | 8/10 | no discourse context supplied; anaphora unresolved |
| QN — questions | 1/10 | 9/10 | copular questions; wh-variable binding; temporal/reason/manner/quantity questions |
| S — speech acts | 0/10 | 10/10 | commands intentionally unsupported; negated command; modal question; reported speech |
| M — modality | 2/10 | 8/10 | modal scope handles and modality transfer; probability adjuncts |
| T — time/location | 5/10 | 5/10 | prepositional attachment; temporal lexicon; numbered time expressions |
| C — complex structures | 2/10 | 8/10 | aspect; anaphora; causal links; nominalization; ambiguous parses |
| A — ambiguity/traps | 1/10 | 9/10 | attachment ambiguity; PP arguments; unresolved references; one suspicious successful parse |

## Confirmed defects and risks

1. **Duplicate determiner frames.** R01 emitted two `CAT DETERMINER DEFINITE` frames for the same entity because the same participant occurred in two event frames. The transfer loop emitted one frame per determiner EP rather than one canonical claim per entity variable.
2. **Bare plural misrepresented as indefinite.** Q03 emitted `DETERMINER INDEFINITE` for bare plural `Dogs chase cats.` because `udef_q` was treated as an indefinite article. That is not a justified equivalence. Bare plural number is already represented separately.
3. **Negation target assumption does not match the real parser output.** N01–N03 and other negative examples all failed the old assumption that the negation EP's ARG0 directly identifies the event. The real MRS relation must be resolved from its actual arguments and handle constraints; no guessed argument position is acceptable.
4. **Predicative adjectives are not treated as entity properties.** P06–P09 failed despite adjective properties being a supported transfer category in attributive position. The transfer needs a separate entity-centred predication path, not a fabricated lexical event.
5. **Potential semantic mis-transfer in A08.** `The man saw the dog near the bank.` was marked TRANSLATED, but the output represented `DOG NEAR BANK` as a content-linked event under SEE. That is suspicious and must be checked against the raw MRS/DMRS before being accepted. A successful status is not sufficient evidence of correctness.
6. **PP and role mapping are not stable.** B07 and A06 fail because the current SEND/TELL ARG3 assumption expects an entity variable. The actual ERG argument may be a handle or otherwise require a reviewed preposition/role transfer. Do not force it into RECIPIENT without inspecting the parse.
7. **Multi-event operators are only partly supported.** R01/R10 and R04 work, while R02/R03/R09 fail to resolve their operator handles and R06–R08 fail graph connectivity. The successful examples do not establish general conjunction/causal/temporal coverage.
8. **Pronoun handling is intentionally conservative but incomplete.** Isolated third-person pronouns should remain unresolved. Cases with a clear local antecedent need a discourse-resolution layer rather than an unconditional refusal or heuristic guess.
9. **Question and modality scope is not transferred.** The question act is preserved for a polar question, but wh-questions and copular questions are not. Modal constructions currently expose unresolved handle arguments rather than a supported modality representation.
10. **The `runpy` warning is an avoidable package-initialization defect.** `eru.translation.__init__` imported `english_to_cbit` eagerly before `python -m` executed the same module.

## Work applied on `translation/acceptance-corpus-hardening`

- Removed the blanket `udef_q` → `INDEFINITE` mapping. `udef_q` remains a review case because its quantifier/genericity contribution is not represented; the translator no longer emits a false indefinite claim for bare plurals.
- Deduplicated determiner claims by entity variable and reject conflicting determiner values instead of silently choosing one.
- Deduplicated repeated adjective claims and reject contradictory values in the same property category.
- Corrected frame-graph cycle accounting so multiple endpoint links between the same pair of frames count as one graph edge rather than a false cycle.
- Added a structural negation resolver that checks non-ARG0 event arguments and qeq-scoped handles. Direct ARG0 target support is retained only for normalized/synthetic records where ARG0 is the sole argument. Unresolved or multiply targeted negation still abstains.
- Added an entity-centred property-frame path for predicative adjectives, preserving determiner and plural claims as linked property frames. Added reviewed lexical category mappings for BEAUTIFUL, BRIGHT, HEAVY, METAL, WET, and TIRED.
- Resolved event relationship endpoints through either direct event variables or qeq-scoped handles, rather than assuming every relationship argument is a handle.
- Changed the translation package to lazy-load its public symbols, avoiding eager CLI import during `python -m` execution.
- Added regression tests for duplicate determiners, bare plural `udef_q` abstention, conflicting determiners, predicative adjective properties, negation through qeq handles, duplicate/conflicting adjective claims, multiple endpoint links, direct event-variable coordination, and the `python -m` startup warning.
- Added `scripts/translation_acceptance.py`, which reruns the 120 real-parser cases and saves full MRS/DMRS evidence for up to five parses per case. Run it from the repository root with `python scripts/translation_acceptance.py`; it writes `/tmp/eru-translation-acceptance.json` by default. Use repeated `--case` arguments to rerun selected cases, for example `python scripts/translation_acceptance.py --case N01 --case A08`.

## Not yet established

The above changes have been committed, but no local Python/ACE/ERG test execution or CI run has been observed for this branch. They must be treated as **unverified** until the focused unit suite and the real 120-case parser corpus are rerun. In particular, the real ERG negation relation, PP recipient structure, A08 attachment, modal handles, and wh-question scope still require raw MRS/DMRS inspection. Do not report these as fixed based only on synthetic tests.

## Acceptance rules

- A case passes only when the output preserves the sentence's event(s), participant identities, predicate-specific roles, properties, quantifier meaning, polarity, modality, time, reference, and sentence force to the extent claimed by the result.
- A `NEEDS_REVIEW` result is acceptable for an explicitly unsupported or genuinely ambiguous construction; it is not acceptable when the translator can safely resolve the structure from available evidence and currently fails due to an implementation defect.
- A `TRANSLATED` result with semantic drift is a failure, even if the CLI exits zero.
- Never tune against a hold-out set. Preserve raw parser output for every new regression case.
- Report both translation count and semantic-correctness count; do not collapse them into one success percentage.
