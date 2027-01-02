# Human Knowledge CBit Retrieval Benchmark v1

## Purpose

This is a visible deterministic regression benchmark for retrieving manually
authored Human Knowledge v1 claims through Eru's existing CBit QUESTION
interface.

- Dataset: `benchmarks/human_knowledge_query_v1.json`
- Runner: `python tools/human_knowledge_benchmark.py`
- Tests: `tests/knowledge/test_human_knowledge_benchmark.py`
- Dataset schema: `ERUDITE_HUMAN_KNOWLEDGE_QUERY_BENCHMARK_V1`
- Cases: 66

The benchmark covers exact CBit questions across psychology, learning,
memory, cognition, coping, culture, socialization, groups, family, power,
self-perception, self-disclosure, emotion communication, listening, conflict,
friendship, family systems, development systems, parenting, and family
engagement alongside multiple ethical traditions. It also tests open-slot pattern retrieval,
unknown claims, exact context scope, empty result sets, malformed-query
refusal, and the requirement that a question must not mutate the source
workspace.

## Scoring

A case passes only when the returned disposition matches the expected
`ANSWERED`, `UNKNOWN`, or `REFUSED` status and, where specified, the exact
CBit matches or result count. The runner also compares workspace snapshots
before and after each query.

The expected pattern counts are deliberately separated by context, including
`PHILOSOPHY:ETHICS`, `ETHICS:MILL_UTILITARIANISM`,
`ETHICS:KANTIAN_ETHICS`, `ETHICS:ARISTOTELIAN_VIRTUE_ETHICS`,
`PSYCHOLOGY:SELF_PERCEPTION`, `PSYCHOLOGY:LISTENING`,
`PSYCHOLOGY:CONFLICT`, `PSYCHOLOGY:FRIENDSHIP`,
`HUMAN:DEVELOPMENT_SYSTEMS`, `HUMAN:FAMILY_SYSTEMS`,
`HUMAN:PARENTING`, `HUMAN:FAMILY_ENGAGEMENT`,
`HUMAN:SOCIALIZATION`, and `HUMAN:FAMILY`.
A pattern query does not silently combine distinct scopes.

## Important limitations

This is a visible regression set built from the same catalog it tests. It is
not a hidden holdout, independent evaluation, or estimate of general
human-level knowledge. All questions are already written in CBit, so this
benchmark does not measure English understanding, translation, or the ability
to formulate a useful CBit query from a natural-language request.

A successful match means that the current system retrieved a proposition with
supporting documentary evidence. It does not mean the proposition is
established truth. The importer leaves knowledge unpromoted, and the
question-answerer preserves the distinction between supported, inferred,
conflicting, and unknown results.

The previous 48-case set passed 48/48 in GitHub Actions. The expanded
66-case set adds family systems, ecological development contexts, parenting
frameworks, and family-engagement practices. Its validation is pending; do
not carry the earlier benchmark result forward to this expanded dataset.

The persistent next step is a separately authored held-out benchmark that
tests retrieval, context preservation, contradictory sources, stale or
withdrawn evidence, and justified refusal without reusing the visible
regression cases as the evaluation set.
