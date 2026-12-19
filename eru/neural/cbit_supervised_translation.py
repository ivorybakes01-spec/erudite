"""Supervised English-to-CBit translation with five independent output heads.

This is an experimental, data-driven path separate from the hand-written
English parser. It learns output structure from reviewed JSONL pairs, then
validates generated symbols at the existing neural-to-CBit boundary. A
translation is a candidate reading; this module never promotes it to knowledge.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any, Sequence

import torch

from eru.neural.corpus_seq2seq import (
    BOS_ID,
    EOS_ID,
    Vocabulary,
    tokenize,
)
from eru.neural.translator_contract import TranslatorOutput, parse_translator_output
from eru.neural.cbit_multihead import (
    FiveHeadCBitModel,
    LegacyFiveClassCBitModel,
    train_five_head,
    train_five_head_curriculum,
    save_five_head,
)
from eru.semantics.contextual_inference import (
    ContextualLexicalInference,
    infer_contextual_lexical_meanings,
)


DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "english_to_cbit_corpus"
CHECKPOINT = Path(__file__).with_name("checkpoints") / "english_to_cbit.pt"
CHALLENGE_FILE = Path(__file__).resolve().parents[2] / "data" / "english_to_cbit_challenge" / "challenge.jsonl"
FORMAT_VERSION = 4


@dataclass(frozen=True)
class CBitPair:
    """One reviewed English utterance and its complete symbolic target."""

    record_id: str
    split: str
    english: str
    target: str
    group_id: str | None = None


@dataclass(frozen=True)
class CBitChallenge:
    record_id: str
    english: str
    expected_status: str
    target: str | None = None


def load_challenge_file(path: str | Path = CHALLENGE_FILE) -> tuple[CBitChallenge, ...]:
    """Load a small, hand-authored challenge suite kept outside training data."""
    challenge_path = Path(path)
    rows: list[CBitChallenge] = []
    seen_ids: set[str] = set()
    seen_inputs: set[str] = set()
    with challenge_path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"{challenge_path}:{line_number}: invalid JSON") from error
            if not isinstance(item, dict):
                raise ValueError(f"{challenge_path}:{line_number}: record must be an object")
            missing = {"id", "english", "expected_status"} - item.keys()
            if missing:
                raise ValueError(
                    f"{challenge_path}:{line_number}: missing fields {', '.join(sorted(missing))}"
                )
            record_id = str(item["id"])
            english = item["english"]
            expected = item["expected_status"]
            target = item.get("target")
            if not isinstance(english, str) or not english.strip():
                raise ValueError(f"{challenge_path}:{line_number}: english must be non-empty")
            if expected not in {"TRANSLATE", "ABSTAIN"}:
                raise ValueError(f"{challenge_path}:{line_number}: invalid expected_status")
            if expected == "TRANSLATE":
                if not isinstance(target, str):
                    raise ValueError(f"{challenge_path}:{line_number}: TRANSLATE needs target")
                validation = parse_translator_output(english, target)
                if not validation.accepted:
                    raise ValueError(
                        f"{challenge_path}:{line_number}: invalid target: {'; '.join(validation.issues)}"
                    )
            elif target is not None:
                raise ValueError(f"{challenge_path}:{line_number}: ABSTAIN must not have a target")
            if record_id in seen_ids or english in seen_inputs:
                raise ValueError(f"{challenge_path}:{line_number}: duplicate id or input")
            seen_ids.add(record_id)
            seen_inputs.add(english)
            rows.append(CBitChallenge(record_id, english, expected, target))
    if not rows:
        raise ValueError(f"challenge file has no rows: {challenge_path}")
    return tuple(rows)


@dataclass(frozen=True)
class CBitTranslationCandidate:
    """A model proposal with an explicit human-review boundary."""

    source: str
    raw: str
    output: TranslatorOutput | None
    issues: tuple[str, ...]
    review_required: bool = True
    unknown_tokens: tuple[str, ...] = ()
    contextual_inferences: tuple[ContextualLexicalInference, ...] = ()
    predicate_prediction: str | None = None
    predicate_score: float | None = None
    predicate_margin: float | None = None
    predicate_disagreement: bool = False
    source_copy_fields: tuple[str, ...] = ()

    @property
    def syntactically_valid(self) -> bool:
        return self.output is not None

    @property
    def status(self) -> str:
        if self.contextual_inferences:
            return "INFERRED_CONTEXT"
        if self.predicate_disagreement:
            return "ABSTAINED_PREDICATE_DISAGREEMENT"
        if self.unknown_tokens and self.syntactically_valid:
            return "REVIEW_REQUIRED_UNKNOWN_INPUT"
        if self.unknown_tokens:
            return "UNRESOLVED_UNKNOWN_INPUT"
        return "REVIEW_REQUIRED" if self.syntactically_valid else "INVALID_OUTPUT"

    @property
    def cbits(self):
        """Typed subject/predicate/object/role fields, when syntax is valid."""
        return () if self.output is None else self.output.cbits


def _copy_oov_participants(english: str, unknown_tokens: Sequence[str], slots: Sequence[str]):
    """Copy unfamiliar capitalized participant tokens from clear English role cues."""
    copied = list(slots)
    unknown = {token.casefold() for token in unknown_tokens}
    words = [token for token in tokenize(english) if re.fullmatch(r"[A-Za-z][A-Za-z'-]*", token)]
    copied_fields: list[str] = []
    leading_time_words = {"yesterday", "today", "tomorrow", "earlier", "right", "now"}
    subject_auxiliaries = {"did", "does", "will", "can", "could", "is", "are", "was", "were"}

    for index, word in enumerate(words):
        if word.casefold() not in unknown:
            continue
        previous = words[index - 1].casefold() if index else ""
        if previous == "to":
            copied[3] = f"RECIPIENT:{word.upper()}"
            copied_fields.append(f"FOURTH=RECIPIENT:{word.upper()}")
            continue
        if previous == "from":
            copied[3] = f"SOURCE:{word.upper()}"
            copied_fields.append(f"FOURTH=SOURCE:{word.upper()}")
            continue
        if previous == "by":
            copied[0] = word.upper()
            copied_fields.append(f"SUBJECT={word.upper()}")
            continue
        if not word[:1].isupper():
            continue
        if index == 0 or (
            index == 1 and words[0].casefold() in leading_time_words
        ) or (
            previous in subject_auxiliaries
            and all(item.casefold() in subject_auxiliaries | leading_time_words for item in words[:index])
        ):
            copied[0] = word.upper()
            copied_fields.append(f"SUBJECT={word.upper()}")
    return tuple(copied), tuple(copied_fields)


def load_pairs(data_dir: str | Path = DATA_DIR) -> tuple[CBitPair, ...]:
    """Load ``*.jsonl`` pairs and reject invalid targets and data leakage."""
    root = Path(data_dir)
    rows: list[CBitPair] = []
    ids: set[str] = set()
    inputs: set[str] = set()
    for path in sorted(root.glob("*.jsonl")):
        with path.open(encoding="utf-8") as source:
            for line_number, line in enumerate(source, start=1):
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError as error:
                    raise ValueError(f"{path}:{line_number}: invalid JSON") from error
                if not isinstance(item, dict):
                    raise ValueError(f"{path}:{line_number}: record must be an object")
                missing = {"id", "split", "english", "target"} - item.keys()
                if missing:
                    raise ValueError(
                        f"{path}:{line_number}: missing fields {', '.join(sorted(missing))}"
                    )
                record_id = str(item["id"])
                english, target, split = item["english"], item["target"], item["split"]
                if split not in {"train", "val", "test", "challenge"}:
                    raise ValueError(
                        f"{path}:{line_number}: split must be train, val, test, or challenge"
                    )
                if not isinstance(english, str) or not english.strip():
                    raise ValueError(f"{path}:{line_number}: english must be non-empty text")
                if not isinstance(target, str) or not target.strip():
                    raise ValueError(f"{path}:{line_number}: target must be non-empty text")
                validated = parse_translator_output(english, target)
                if not validated.accepted:
                    raise ValueError(
                        f"{path}:{line_number}: invalid CBit target: {'; '.join(validated.issues)}"
                    )
                if record_id in ids or english in inputs:
                    raise ValueError(f"{path}:{line_number}: duplicate id or English input")
                ids.add(record_id)
                inputs.add(english)
                rows.append(CBitPair(record_id, split, english, target, item.get("group_id")))
    if not rows:
        raise ValueError(f"no JSONL training pairs found in {root}")
    if not {"train", "val", "test"}.issubset({row.split for row in rows}):
        raise ValueError("pair data must include train, val, and test splits")
    groups: dict[str, set[str]] = {}
    for row in rows:
        if row.group_id:
            groups.setdefault(row.group_id, set()).add(row.split)
    if any(len(splits) != 1 for splits in groups.values()):
        raise ValueError("a minimal-pair group crosses dataset splits")
    return tuple(rows)


def train(
    pairs: Sequence[CBitPair] | None = None,
    *,
    epochs: int = 30,
    batch_size: int = 512,
    learning_rate: float = 0.001,
    dropout: float = 0.2,
    weight_decay: float = 0.02,
    patience: int = 4,
    seed: int = 1729,
) -> Any:
    """Train one shared English encoder and five independent CBit heads."""
    rows = tuple(pairs if pairs is not None else load_pairs())
    return train_five_head(
        rows,
        epochs=epochs,
        batch_size=batch_size,
        learning_rate=learning_rate,
        dropout=dropout,
        weight_decay=weight_decay,
        patience=patience,
        seed=seed,
    )


def save(result: Any, path: str | Path = CHECKPOINT) -> Path:
    """Write the five-head English-to-CBit checkpoint."""
    return save_five_head(result, path)


def evaluate_challenges(
    translator: "EnglishToCBitTranslator",
    challenges: Sequence[CBitChallenge],
) -> dict[str, float]:
    """Score translations and CBit fields separately on non-training challenges."""
    translation_rows = [row for row in challenges if row.expected_status == "TRANSLATE"]
    exact = 0
    syntactically_valid = 0
    verifier_correct = 0
    verifier_scored = 0
    field_correct = {name: 0 for name in ("act", "subject", "predicate", "object", "fourth", "modifier")}
    abstain_rows = [row for row in challenges if row.expected_status == "ABSTAIN"]
    unknown_response_count = 0
    predicate_disagreements = 0

    for row in translation_rows:
        candidate = translator.translate(row.english, neural_only=True)
        predicate_disagreements += candidate.predicate_disagreement
        if candidate.syntactically_valid:
            syntactically_valid += 1
            exact += candidate.raw == row.target and not candidate.predicate_disagreement
            expected_output = parse_translator_output(row.english, row.target or "").output
            actual_output = candidate.output
            if expected_output is not None and actual_output is not None:
                expected_cbit = expected_output.cbits[0]
                actual_cbit = actual_output.cbits[0] if actual_output.cbits else None
                if candidate.predicate_prediction is not None:
                    verifier_scored += 1
                    verifier_correct += candidate.predicate_prediction == expected_cbit.predicate
                field_correct["act"] += actual_output.act == expected_output.act
                if actual_cbit is not None:
                    field_correct["subject"] += actual_cbit.subject == expected_cbit.subject
                    field_correct["predicate"] += actual_cbit.predicate == expected_cbit.predicate
                    field_correct["object"] += actual_cbit.object == expected_cbit.object
                    field_correct["fourth"] += (
                        actual_cbit.fourth_role,
                        actual_cbit.fourth_component,
                    ) == (
                        expected_cbit.fourth_role,
                        expected_cbit.fourth_component,
                    )
                    field_correct["modifier"] += actual_cbit.modifier == expected_cbit.modifier
        
    for row in abstain_rows:
        candidate = translator.translate(row.english, neural_only=True)
        unknown_response_count += bool(candidate.unknown_tokens and candidate.raw.strip())

    metrics = {
        "challenge_count": float(len(challenges)),
        "translation_count": float(len(translation_rows)),
        "translation_exact_match": exact / max(len(translation_rows), 1),
        "translation_syntax_valid": syntactically_valid / max(len(translation_rows), 1),
        "verifier_predicate_accuracy": verifier_correct / max(verifier_scored, 1),
        "unknown_input_count": float(len(abstain_rows)),
        "unknown_input_response_rate": unknown_response_count / max(len(abstain_rows), 1),
        "predicate_disagreements": float(predicate_disagreements),
    }
    metrics.update({
        f"{field}_accuracy": correct / max(len(translation_rows), 1)
        for field, correct in field_correct.items()
    })
    return metrics


class EnglishToCBitTranslator:
    """Generate a CBit candidate and validate it; never assert it as knowledge."""

    def __init__(
        self,
        checkpoint: str | Path = CHECKPOINT,
        *,
        verifier_checkpoint: str | Path | None = None,
    ) -> None:
        payload: Any = torch.load(checkpoint, map_location="cpu", weights_only=True)
        if (
            not isinstance(payload, dict)
            or payload.get("task") != "english_to_cbit"
            or payload.get("format_version") != FORMAT_VERSION
        ):
            raise ValueError("unsupported English-to-CBit checkpoint")
        self.source_vocabulary = Vocabulary(tuple(payload["source_vocabulary"]))
        self.model = FiveHeadCBitModel(**payload["model_config"])
        self.model.load_state_dict(payload["state_dict"])
        self.model.eval()
        self.legacy_model = None
        self.legacy_head_values = ()
        self.legacy_vocabulary = None
        legacy_path = Path(checkpoint).with_name("english_to_cbit_closed_set.pt")
        if legacy_path.exists():
            legacy = torch.load(legacy_path, map_location="cpu", weights_only=True)
            if isinstance(legacy, dict) and legacy.get("format_version") == 2:
                self.legacy_vocabulary = Vocabulary(tuple(legacy["source_vocabulary"]))
                self.legacy_head_values = tuple(tuple(v) for v in legacy["head_values"])
                self.legacy_model = LegacyFiveClassCBitModel(**legacy["model_config"])
                self.legacy_model.load_state_dict(legacy["state_dict"])
                self.legacy_model.eval()
        if verifier_checkpoint is None:
            checkpoint_path = Path(checkpoint)
            verifier_checkpoint = checkpoint_path.with_name(
                checkpoint_path.stem + ".predicate_guard.pt"
            )
        verifier_path = Path(verifier_checkpoint)
        self.predicate_verifier = None
        if verifier_path.exists():
            from eru.neural.predicate_guard import CBitPredicateVerifier

            self.predicate_verifier = CBitPredicateVerifier(verifier_path)

    def translate(
        self,
        english: str,
        *,
        max_tokens: int = 160,
        neural_only: bool = False,
    ) -> CBitTranslationCandidate:
        """Translate input; ``neural_only`` bypasses legacy and inference layers."""
        if not english.strip():
            raise ValueError("English input must not be empty")
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive")
        known_vocabulary = self.legacy_vocabulary or self.source_vocabulary
        known_source_tokens = {token.casefold() for token in known_vocabulary.tokens}
        unknown_tokens = tuple(dict.fromkeys(
            token
            for token in tokenize(english)
            if token.strip() and token.casefold() not in known_source_tokens
        ))
        contextual_inferences = () if neural_only else infer_contextual_lexical_meanings(
            english, unknown_tokens=unknown_tokens
        )
        if len(contextual_inferences) == 1:
            inferred = contextual_inferences[0]
            symbol = lambda text: "_".join("".join(
                char if char.isalnum() else "_" for char in text.upper()
            ).split())
            raw = "ACT:\nASSERTION\n\nCBITS:\n" + "\n".join((
                f"SUBJECT={symbol(inferred.term)}",
                "PREDICATE=IS_A",
                f"OBJECT={symbol(inferred.inferred_type)}",
                "FOURTH=NOTAPPLICABLEPARTCBIT",
                "MODIFIER=NOTAPPLICABLEPARTCBIT",
            ))
            validation = parse_translator_output(english, raw)
            return CBitTranslationCandidate(
                english,
                raw if validation.accepted else "",
                validation.output,
                tuple(validation.issues),
                unknown_tokens=unknown_tokens,
                contextual_inferences=contextual_inferences,
            )
        if not neural_only and self.legacy_model is not None and not unknown_tokens:
            source_ids = torch.tensor(
                [[BOS_ID, *self.legacy_vocabulary.encode(english), EOS_ID]],
                dtype=torch.long,
            )
            with torch.no_grad():
                logits = self.legacy_model(source_ids)
                slots = [
                    self.legacy_head_values[index][int(head[0].argmax())]
                    for index, head in enumerate(logits)
                ]
            raw = "ACT:\nASSERTION\n\nCBITS:\n" + "\n".join((
                f"SUBJECT={slots[0]}", f"PREDICATE={slots[1]}", f"OBJECT={slots[2]}",
                f"FOURTH={slots[3]}", f"MODIFIER={slots[4]}",
            ))
            validation = parse_translator_output(english, raw)
            prediction = self.predicate_verifier.predict(english) if self.predicate_verifier else None
            disagreement = bool(
                prediction and validation.output and validation.output.cbits
                and prediction.predicate != validation.output.cbits[0].predicate
            )
            return CBitTranslationCandidate(
                english, raw, validation.output,
                (f"predicate verifier predicts {prediction.predicate!r}, but the CBit heads say "
                 f"{validation.output.cbits[0].predicate!r}",) if disagreement else (),
                predicate_prediction=None if prediction is None else prediction.predicate,
                predicate_score=None if prediction is None else prediction.confidence,
                predicate_margin=None if prediction is None else prediction.margin,
                predicate_disagreement=disagreement,
            )
        from eru.neural.cbit_multihead import (
            BOS_ID as CHAR_BOS_ID,
            EOS_ID as CHAR_EOS_ID,
            _encode_bytes,
        )

        source = torch.tensor(
            [[CHAR_BOS_ID, *_encode_bytes(english), CHAR_EOS_ID]], dtype=torch.long
        )
        with torch.no_grad():
            slots = self.model.generate(source)
        slots, source_copy_fields = _copy_oov_participants(english, unknown_tokens, slots)
        raw = "ACT:\nASSERTION\n\nCBITS:\n" + "\n".join((
            f"SUBJECT={slots[0]}", f"PREDICATE={slots[1]}", f"OBJECT={slots[2]}",
            f"FOURTH={slots[3]}", f"MODIFIER={slots[4]}",
        ))
        validation = parse_translator_output(english, raw)
        issues = list(validation.issues)
        if unknown_tokens:
            issues.insert(0, "unrecognized input token(s): " + ", ".join(unknown_tokens))
            if source_copy_fields:
                issues.append(
                    "copied unfamiliar participant(s) from the input: "
                    + ", ".join(source_copy_fields)
                )
            if not contextual_inferences:
                issues.append(
                    "no reviewed context rule interprets the unfamiliar word(s); "
                    "showing the neural candidate for review"
                )
        prediction = None
        if not neural_only and self.predicate_verifier is not None and validation.output is not None and validation.output.cbits:
            prediction = self.predicate_verifier.predict(english)
        disagreement = bool(
            prediction is not None
            and prediction.predicate != validation.output.cbits[0].predicate
        )
        return CBitTranslationCandidate(
            english,
            raw,
            validation.output,
            tuple(issues) + ((
                f"predicate check predicts {prediction.predicate!r}, "
                    f"but the CBit heads say {validation.output.cbits[0].predicate!r}"
            ,) if disagreement else ()),
            predicate_prediction=None if prediction is None else prediction.predicate,
            predicate_score=None if prediction is None else prediction.confidence,
            predicate_margin=None if prediction is None else prediction.margin,
            predicate_disagreement=disagreement,
            unknown_tokens=unknown_tokens,
            contextual_inferences=contextual_inferences,
            source_copy_fields=source_copy_fields,
        )

    def record_contextual_inferences(self, candidate: CBitTranslationCandidate, workspace):
        """Store rule-based meanings with derivation provenance, never as direct facts."""
        return tuple(
            workspace.record_contextual_inference(inference)
            for inference in candidate.contextual_inferences
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    parser.add_argument("--challenge-file", type=Path, default=CHALLENGE_FILE)
    parser.add_argument("--epochs", type=int, default=1,
                        help="epochs per curriculum phase (default: 1)")
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--dropout", type=float, default=0.2)
    parser.add_argument("--patience", type=int, default=4)
    parser.add_argument("--translate", help="translate with an existing CBit checkpoint")
    parser.add_argument(
        "--evaluate-challenge",
        action="store_true",
        help="score the separate challenge file with existing checkpoints",
    )
    args = parser.parse_args()
    if args.translate is not None:
        translator = EnglishToCBitTranslator(args.checkpoint)
        result = translator.translate(args.translate)
        if result.raw:
            print("MODEL CANDIDATE (not asserted):")
            print(result.raw)
            print(f"STATUS: {result.status}")
            from eru.knowledge.core.reasoning_workspace import ReasoningWorkspace

            workspace = ReasoningWorkspace()
            recorded = translator.record_contextual_inferences(result, workspace)
            for inferred, stored in zip(result.contextual_inferences, recorded):
                print(
                    f"INFERRED (not stated): {inferred.term} IS_A {inferred.inferred_type} "
                    f"[rule={inferred.rule}; confidence={inferred.confidence:.2f}; "
                    f"cue={inferred.cue!r}; status={stored.assessment.value}; "
                    f"proposition={stored.conclusion.id}]"
                )
            if result.predicate_prediction is not None:
                print(
                    f"PREDICATE CHECK: {result.predicate_prediction} "
                    f"(model score {result.predicate_score:.3f}; "
                    f"margin {result.predicate_margin:.3f})"
                )
            if result.issues:
                print("ISSUES: " + "; ".join(result.issues))
            elif result.status == "INFERRED_CONTEXT":
                print("The meaning is stored as an inference, not as a direct fact.")
            elif result.syntactically_valid:
                print("Review before using as an assertion.")
        else:
            print("UNRESOLVED: " + "; ".join(result.issues))
        return
    if args.evaluate_challenge:
        translator = EnglishToCBitTranslator(args.checkpoint)
        metrics = evaluate_challenges(translator, load_challenge_file(args.challenge_file))
        print(
            f"exact={metrics['translation_exact_match']:.3f}; "
            f"syntax={metrics['translation_syntax_valid']:.3f}; "
            f"subject={metrics['subject_accuracy']:.3f}; "
            f"predicate={metrics['predicate_accuracy']:.3f}; "
            f"object={metrics['object_accuracy']:.3f}; "
            f"fourth={metrics['fourth_accuracy']:.3f}; "
            f"modifier={metrics['modifier_accuracy']:.3f}; "
            f"OOV response={metrics['unknown_input_response_rate']:.3f}"
        )
        return

    data1 = load_pairs(args.data_dir / "data1")
    data2 = load_pairs(args.data_dir / "data2")
    rows = load_pairs(args.data_dir)

    def save_completed_phase(name, phase_result):
        save(phase_result, args.checkpoint)
        print(f"Saved checkpoint after {name}: {args.checkpoint}", flush=True)

    result = train_five_head_curriculum(
        data1,
        data2,
        epochs=args.epochs,
        batch_size=args.batch_size,
        dropout=args.dropout,
        patience=args.patience,
        on_phase_complete=save_completed_phase,
    )
    checkpoint = save(result, args.checkpoint)
    from eru.neural.predicate_guard import save as save_predicate_guard, train as train_predicate_guard

    guard_result = train_predicate_guard(rows)
    guard_checkpoint = Path(args.checkpoint).with_name(
        Path(args.checkpoint).stem + ".predicate_guard.pt"
    )
    save_predicate_guard(guard_result, guard_checkpoint)
    translator = EnglishToCBitTranslator(checkpoint)
    test_rows = [row for row in rows if row.split == "test"]
    exact = sum(
        translator.translate(row.english, neural_only=True).raw == row.target
        for row in test_rows
    )
    print(f"Checkpoint: {checkpoint}")
    print(f"Best validation epoch: {result.best_epoch}")
    print(f"Held-out five-slot exact match: {exact / max(len(test_rows), 1):.3f}")
    print(
        f"Predicate verifier validation accuracy: {guard_result.validation_accuracy:.3f}; "
        f"checkpoint: {guard_checkpoint}"
    )
    if args.challenge_file.exists():
        translator = EnglishToCBitTranslator(checkpoint)
        challenge_metrics = evaluate_challenges(
            translator, load_challenge_file(args.challenge_file)
        )
        print(
            f"Challenge exact={challenge_metrics['translation_exact_match']:.3f}; "
            f"predicate={challenge_metrics['predicate_accuracy']:.3f}; "
            f"subject={challenge_metrics['subject_accuracy']:.3f}; "
            f"object={challenge_metrics['object_accuracy']:.3f}; "
            f"roles={challenge_metrics['fourth_accuracy']:.3f}; "
            f"OOV response={challenge_metrics['unknown_input_response_rate']:.3f}"
        )


if __name__ == "__main__":
    main()
