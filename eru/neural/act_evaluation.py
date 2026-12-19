"""Held-out evaluation and diagnostics for Phase 2 communicative acts."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from statistics import mean, median
from typing import Iterable

from eru.neural.act_dataset import (
    ACTS,
    ActExample,
    examples_for,
    phase1_overlap,
)
from eru.neural.act_model import ActPrediction, LoadedActModel


@dataclass(frozen=True)
class ActObservation:
    example: ActExample
    prediction: ActPrediction


@dataclass(frozen=True)
class PairSummary:
    pair_count: int
    both_correct: int
    assertion_correct_question_wrong: int
    assertion_wrong_question_correct: int
    both_wrong: int
    question_to_assertion: int


def score_observations(
    observations: Iterable[ActObservation],
) -> dict[str, object]:
    rows = tuple(observations)
    matrix: dict[str, Counter[str]] = {
        label: Counter() for label in ACTS
    }
    correct = 0
    accepted = 0
    confidence_correct: list[float] = []
    confidence_wrong: list[float] = []
    for row in rows:
        actual = row.example.communicative_act
        predicted = row.prediction.communicative_act or "ABSTAIN"
        matrix[actual][predicted] += 1
        accepted += not row.prediction.abstained
        is_correct = predicted == actual
        correct += is_correct
        (confidence_correct if is_correct else confidence_wrong).append(
            row.prediction.confidence
        )

    per_class: dict[str, dict[str, float | int]] = {}
    for label in ACTS:
        support = sum(matrix[label].values())
        true_positive = matrix[label][label]
        false_positive = sum(
            matrix[actual][label] for actual in ACTS if actual != label
        )
        false_negative = support - true_positive
        precision = true_positive / (true_positive + false_positive) if (
            true_positive + false_positive
        ) else 0.0
        recall = true_positive / (true_positive + false_negative) if (
            true_positive + false_negative
        ) else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0
        )
        per_class[label] = {
            "support": support,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

    return {
        "total": len(rows),
        "correct": correct,
        "accuracy": correct / len(rows) if rows else 0.0,
        "accepted": accepted,
        "coverage": accepted / len(rows) if rows else 0.0,
        "abstentions": len(rows) - accepted,
        "accepted_accuracy": correct / accepted if accepted else 0.0,
        "confident_errors": sum(
            not row.prediction.abstained
            and row.prediction.communicative_act != row.example.communicative_act
            for row in rows
        ),
        "per_class": per_class,
        "confusion": matrix,
        "confidence_correct_mean": mean(confidence_correct) if confidence_correct else 0.0,
        "confidence_wrong_mean": mean(confidence_wrong) if confidence_wrong else 0.0,
        "confidence_median": median(row.prediction.confidence for row in rows) if rows else 0.0,
        "confidence_bins": {
            "[0.00, 0.25)": sum(row.prediction.confidence < 0.25 for row in rows),
            "[0.25, 0.50)": sum(0.25 <= row.prediction.confidence < 0.50 for row in rows),
            "[0.50, 0.60)": sum(0.50 <= row.prediction.confidence < 0.60 for row in rows),
            "[0.60, 0.80)": sum(0.60 <= row.prediction.confidence < 0.80 for row in rows),
            "[0.80, 1.00]": sum(row.prediction.confidence >= 0.80 for row in rows),
        },
    }


def summarize_pairs(observations: Iterable[ActObservation]) -> PairSummary:
    groups: dict[str, dict[str, ActObservation]] = {}
    for row in observations:
        pair_id = row.example.pair_id
        if pair_id is not None:
            groups.setdefault(pair_id, {})[row.example.communicative_act] = row
    complete = [
        pair for pair in groups.values()
        if "ASSERTION" in pair and "QUESTION" in pair
    ]
    both_correct = assertion_only = question_only = both_wrong = dangerous = 0
    for pair in complete:
        assertion_correct = (
            pair["ASSERTION"].prediction.communicative_act == "ASSERTION"
        )
        question_correct = pair["QUESTION"].prediction.communicative_act == "QUESTION"
        both_correct += assertion_correct and question_correct
        assertion_only += assertion_correct and not question_correct
        question_only += not assertion_correct and question_correct
        both_wrong += not assertion_correct and not question_correct
        dangerous += pair["QUESTION"].prediction.communicative_act == "ASSERTION"
    return PairSummary(
        len(complete), both_correct, assertion_only, question_only, both_wrong,
        dangerous,
    )


def audit_data() -> dict[str, int]:
    train = examples_for("train")
    validation = examples_for("validation")
    test = examples_for("test")
    texts = [
        {row.text.casefold() for row in rows}
        for rows in (train, validation, test)
    ]
    phase1_all, phase1_test = phase1_overlap()
    total_rows = len(train) + len(validation) + len(test)
    unique_rows = len(texts[0] | texts[1] | texts[2])
    return {
        "duplicate_rows": total_rows - unique_rows,
        "train_validation_overlap": len(texts[0] & texts[1]),
        "train_test_overlap": len(texts[0] & texts[2]),
        "validation_test_overlap": len(texts[1] & texts[2]),
        "phase1_total_overlap": phase1_all,
        "phase1_test_overlap": phase1_test,
        "test_rows_used_for_optimization": 0,
    }


def run_act_evaluation(
    model: LoadedActModel,
    examples: tuple[ActExample, ...] | None = None,
) -> tuple[ActObservation, ...]:
    rows = examples if examples is not None else examples_for("test")
    predictions = []
    texts = [row.text for row in rows]
    for start in range(0, len(texts), 256):
        predictions.extend(model.predict_many(texts[start:start + 256]))
    return tuple(
        ActObservation(example, prediction)
        for example, prediction in zip(rows, predictions, strict=True)
    )


def _percent(value: float) -> str:
    return f"{value:.1%}"


def _report_metric(label: str, score: dict[str, object]) -> list[str]:
    lines = [
        f"{label}: {score['correct']}/{score['total']} "
        f"accuracy={_percent(float(score['accuracy']))}; "
        f"coverage={_percent(float(score['coverage']))}; "
        f"accuracy among non-abstained={_percent(float(score['accepted_accuracy']))}; "
        f"abstained={score['abstentions']}",
    ]
    return lines


def format_act_report(observations: tuple[ActObservation, ...]) -> str:
    score = score_observations(observations)
    matrix = score["confusion"]
    per_class = score["per_class"]
    assert isinstance(matrix, dict)
    assert isinstance(per_class, dict)
    lines = [
        "ERUDITE AI — NEURAL PHASE 2 COMMUNICATIVE-ACT EVALUATION",
        "=" * 59,
        *_report_metric("HELD-OUT TEST", score),
        "",
        "PER-CLASS METRICS (abstentions count as missed recall)",
        "Class        Precision   Recall      F1       Support",
    ]
    for label in ACTS:
        row = per_class[label]
        lines.append(
            f"{label:<12} {float(row['precision']):>8.1%} "
            f"{float(row['recall']):>10.1%} {float(row['f1']):>8.1%} "
            f"{int(row['support']):>10}"
        )
    lines.extend(("", "CONFUSION MATRIX (rows=actual, columns=predicted)"))
    columns = (*ACTS, "ABSTAIN")
    lines.append("actual\\pred " + " ".join(f"{column:>11}" for column in columns))
    for label in ACTS:
        line = f"{label:<12}" + " ".join(
            f"{matrix[label][column]:>11}" for column in columns
        )
        lines.append(line)
    lines.extend(
        (
            "",
            "CONFIDENCE (maximum softmax score; not statistically calibrated)",
            f"Confident wrong act guesses: {score['confident_errors']}",
            f"Median: {float(score['confidence_median']):.3f}",
            f"Mean when correct: {float(score['confidence_correct_mean']):.3f}",
            f"Mean when incorrect or abstained: {float(score['confidence_wrong_mean']):.3f}",
            "Bins: "
            + "; ".join(
                f"{key} {value}"
                for key, value in score["confidence_bins"].items()
            ),
        )
    )

    pairs = summarize_pairs(observations)
    lines.extend(
        (
            "",
            "ASSERTION / QUESTION MINIMAL PAIRS",
            f"Pairs: {pairs.pair_count}",
            f"Both correct: {pairs.both_correct}",
            f"Assertion correct / question wrong: {pairs.assertion_correct_question_wrong}",
            f"Assertion wrong / question correct: {pairs.assertion_wrong_question_correct}",
            f"Both wrong: {pairs.both_wrong}",
            f"Dangerous QUESTION → ASSERTION errors: {pairs.question_to_assertion}",
        )
    )

    group_tags = (
        "known_vocabulary",
        "known_vocabulary_new_structure",
        "new_structure",
        "unfamiliar_vocabulary",
        "unfamiliar_vocabulary_familiar_structure",
        "unfamiliar_vocabulary_unfamiliar_structure",
        "new_lexical_combination",
        "punctuation",
        "long_sentence",
        "short_sentence",
        "malformed",
        "indirect_question",
        "polite_command",
        "negative_command",
        "fact_like_question",
        "minimal_pair",
        "oov",
        "token_oov",
        "unfamiliar_structure",
        "word_order",
        "contraction",
    )
    lines.extend(("", "GENERALIZATION GROUPS"))
    for tag in group_tags:
        group = tuple(row for row in observations if tag in row.example.evaluation_groups)
        if group:
            group_score = score_observations(group)
            lines.extend(_report_metric(tag, group_score))

    oov = tuple(
        row for row in observations if row.example.contains_invented_words
    )
    known = tuple(
        row for row in observations if not row.example.contains_oov
    )
    token_oov = tuple(row for row in observations if row.example.contains_oov)
    lines.extend(("", "VOCABULARY GENERALIZATION"))
    lines.extend(_report_metric("All tokens seen in training", score_observations(known)))
    lines.extend(_report_metric("At least one token OOV to training", score_observations(token_oov)))
    lines.extend(_report_metric("Injected invented-word challenge", score_observations(oov)))

    failures = [
        row for row in observations
        if row.prediction.abstained
        or row.prediction.communicative_act != row.example.communicative_act
    ]
    dangerous = [
        row for row in failures
        if row.example.communicative_act == "QUESTION"
        and row.prediction.communicative_act == "ASSERTION"
    ]
    lines.extend(("", "MOST IMPORTANT FAILURES"))
    if dangerous:
        lines.append("QUESTION classified as ASSERTION:")
        for row in dangerous[:20]:
            lines.append(
                f'  "{row.example.text}" -> ASSERTION '
                f"(confidence {row.prediction.confidence:.3f})"
            )
    else:
        lines.append("No QUESTION → ASSERTION error occurred in this test run.")
    lines.append("Other misclassifications or abstentions (first 30):")
    for row in failures[:30]:
        prediction = row.prediction.communicative_act or "ABSTAIN"
        lines.append(
            f'  [{row.example.category}/{row.example.subcategory}] '
            f'"{row.example.text}" gold={row.example.communicative_act} '
            f"predicted={prediction} confidence={row.prediction.confidence:.3f}"
        )

    audit = audit_data()
    lines.extend(("", "DATA LEAKAGE AUDIT"))
    lines.extend(f"{key}: {value}" for key, value in audit.items())
    return "\n".join(lines)
