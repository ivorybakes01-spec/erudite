"""Fine-tune a pretrained FLAN-T5 model for English-to-CBit translation."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import random
import re
from typing import Sequence

import torch
from peft import (
    LoraConfig,
    PeftModel,
    TaskType,
    get_peft_model,
    get_peft_model_state_dict,
    set_peft_model_state_dict,
)
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

from eru.neural.cbit_pointer import (
    DEFAULT_CORPUS_DIR,
    QUANTITY_DATA,
    PointerRecord,
    load_pointer_records,
    parse_pointer_target,
    serialize_pointer_record,
)


MODEL_ID = "google/flan-t5-small"
CURRICULUM_DATA = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "english_to_cbit_pointer"
    / "pairs_curriculum_v1.jsonl"
)
MODEL_OUTPUT = Path(__file__).with_name("checkpoints") / "flan_t5_cbit_lora_v1"
MAX_INPUT_TOKENS = 192
MAX_TARGET_TOKENS = 192
PROMPT_PREFIX = (
    "Translate English into parenthesized CBIT frames. Keep ACT and "
    "CONNECTIONS as sentence metadata outside the parentheses:\n"
)


@dataclass(frozen=True)
class TranslationExample:
    record_id: str
    split: str
    english: str
    target: str
    frame_count: int

    @property
    def prompt(self) -> str:
        return PROMPT_PREFIX + self.english


def _examples(records: Sequence[PointerRecord]) -> tuple[TranslationExample, ...]:
    return tuple(
        TranslationExample(
            record.record_id,
            record.split,
            record.english,
            serialize_pointer_record(
                record.act,
                record.frames,
                record.links,
            ),
            len(record.frames),
        )
        for record in records
    )


def select_training_examples(
    examples: Sequence[TranslationExample],
    *,
    max_base_examples: int,
    seed: int,
    multiframe_repeat: int = 1,
) -> tuple[TranslationExample, ...]:
    """Keep curriculum rows and optionally repeat multiframe examples."""
    if max_base_examples < 0:
        raise ValueError("max_base_examples must be non-negative")
    if multiframe_repeat < 1:
        raise ValueError("multiframe_repeat must be at least one")
    required = [
        example
        for example in examples
        if example.record_id.split("-", 1)[0] != "cbit"
        or example.frame_count > 1
    ]
    base_single = [
        example
        for example in examples
        if example.record_id.split("-", 1)[0] == "cbit"
        and example.frame_count == 1
    ]
    if len(base_single) > max_base_examples:
        base_single = random.Random(seed).sample(base_single, max_base_examples)
    single_required = [example for example in required if example.frame_count == 1]
    multiframe_required = [
        example for example in required if example.frame_count > 1
    ]
    selected = single_required + base_single + (
        multiframe_required * multiframe_repeat
    )
    random.Random(seed + 1).shuffle(selected)
    return tuple(selected)


def select_validation_examples(
    examples: Sequence[TranslationExample],
    *,
    limit: int,
    seed: int,
) -> tuple[TranslationExample, ...]:
    """Select a deterministic, round-robin sample across gold frame counts."""
    if limit <= 0:
        raise ValueError("validation limit must be positive")
    buckets: dict[int, list[TranslationExample]] = {}
    for example in examples:
        buckets.setdefault(example.frame_count, []).append(example)
    if not buckets:
        raise ValueError("validation split is empty")
    if limit < len(buckets):
        raise ValueError(
            f"validation limit {limit} is too small to cover {len(buckets)} frame counts"
        )

    rng = random.Random(seed)
    for frame_count, bucket in buckets.items():
        rng_for_bucket = random.Random(seed + frame_count)
        rng_for_bucket.shuffle(bucket)

    selected: list[TranslationExample] = []
    positions = {frame_count: 0 for frame_count in buckets}
    frame_counts = sorted(buckets)
    while len(selected) < limit:
        added = False
        for frame_count in frame_counts:
            position = positions[frame_count]
            bucket = buckets[frame_count]
            if position < len(bucket):
                selected.append(bucket[position])
                positions[frame_count] += 1
                added = True
                if len(selected) == limit:
                    break
        if not added:
            break
    rng.shuffle(selected)
    return tuple(selected)


def _encode_batch(tokenizer, batch: Sequence[TranslationExample], device: torch.device):
    inputs = tokenizer(
        [example.prompt for example in batch],
        max_length=MAX_INPUT_TOKENS,
        truncation=True,
        padding=True,
        return_tensors="pt",
    )
    targets = tokenizer(
        text_target=[example.target for example in batch],
        max_length=MAX_TARGET_TOKENS,
        truncation=True,
        padding=True,
        return_tensors="pt",
    )["input_ids"]
    targets[targets == tokenizer.pad_token_id] = -100
    return (
        {name: tensor.to(device) for name, tensor in inputs.items()},
        targets.to(device),
    )


def _batches(
    examples: Sequence[TranslationExample], batch_size: int
) -> list[Sequence[TranslationExample]]:
    return [
        examples[start:start + batch_size]
        for start in range(0, len(examples), batch_size)
    ]


def _normalize_generated_text(text: str) -> str:
    return " ".join(text.split())


def _format_generated_output(text: str) -> str:
    """Restore line boundaries from T5's whitespace-collapsed output."""
    normalized = _normalize_generated_text(text)
    parenthesized_cbts: list[str] = []

    def protect_cbit(match: re.Match[str]) -> str:
        parenthesized_cbts.append(match.group())
        return f"CBITPROTECTED{len(parenthesized_cbts) - 1}"

    normalized = re.sub(r"\([^()\n]*\)", protect_cbit, normalized)
    normalized = re.sub(
        r"\s*(ACT:|FRAMES:|CONNECTIONS:)\s*",
        r"\n\1\n",
        normalized,
    )
    normalized = re.sub(
        r"(?<![=])\s*(FRAME\s+\d+)\s*",
        r"\n\1\n",
        normalized,
    )
    normalized = re.sub(
        r"\s*(SUBJECT=|PREDICATE=|OBJECT=|FOURTH=|MODIFIER=|FROM=|ROLE=|TO=)",
        r"\n\1",
        normalized,
    )
    normalized = normalized.strip().upper()
    for index, cbit in enumerate(parenthesized_cbts):
        normalized = normalized.replace(
            f"CBITPROTECTED{index}",
            cbit.upper(),
        )
    return normalized


def evaluate_model(
    model,
    tokenizer,
    examples: Sequence[TranslationExample],
    *,
    batch_size: int,
    device: torch.device,
) -> dict[str, object]:
    if not examples:
        raise ValueError("validation split is empty")
    model.eval()
    losses: list[float] = []
    exact = 0
    structural_exact = 0
    parseable = 0
    act_correct = 0
    frame_count_correct = 0
    frame_fields_correct = 0
    frame_fields_total = 0
    links_correct = 0
    by_frame_count: dict[int, dict[str, int]] = {}
    mismatch_examples: list[dict[str, str]] = []
    total_examples = len(examples)
    with torch.no_grad():
        for batch in _batches(examples, batch_size):
            inputs, labels = _encode_batch(tokenizer, batch, device)
            output = model(**inputs, labels=labels)
            losses.append(float(output.loss.item()))
            generated = model.generate(
                **inputs,
                max_new_tokens=MAX_TARGET_TOKENS,
                num_beams=1,
            )
            decoded = tokenizer.batch_decode(generated, skip_special_tokens=True)
            for prediction, example in zip(decoded, batch):
                raw_exact = (
                    _normalize_generated_text(prediction)
                    == _normalize_generated_text(example.target)
                )
                exact += raw_exact
                bucket = by_frame_count.setdefault(
                    example.frame_count,
                    {
                        "examples": 0,
                        "parseable": 0,
                        "exact": 0,
                        "semantic_exact": 0,
                        "frame_count_correct": 0,
                        "frames_exact": 0,
                        "links_exact": 0,
                    },
                )
                bucket["examples"] += 1
                bucket["exact"] += raw_exact
                try:
                    gold = parse_pointer_target(
                        example.record_id,
                        example.split,
                        example.record_id,
                        example.english,
                        example.target,
                    )
                    predicted = parse_pointer_target(
                        "prediction",
                        "test",
                        "prediction",
                        example.english,
                        _format_generated_output(prediction),
                    )
                except ValueError:
                    if len(mismatch_examples) < 5:
                        mismatch_examples.append({
                            "english": example.english,
                            "expected": example.target,
                            "prediction": prediction,
                            "problem": "unparseable prediction",
                        })
                    continue
                parseable += 1
                bucket["parseable"] += 1
                act_match = predicted.act == gold.act
                count_match = len(predicted.frames) == len(gold.frames)
                frames_match = predicted.frames == gold.frames
                links_match = set(predicted.links) == set(gold.links)
                semantic_match = act_match and frames_match and links_match
                act_correct += act_match
                frame_count_correct += count_match
                links_correct += links_match
                bucket["frame_count_correct"] += count_match
                bucket["frames_exact"] += frames_match
                bucket["links_exact"] += links_match
                structural_exact += semantic_match
                bucket["semantic_exact"] += semantic_match
                for frame_index in range(max(len(predicted.frames), len(gold.frames))):
                    for field_name in (
                        "subject", "predicate", "object", "fourth", "modifier"
                    ):
                        frame_fields_total += 1
                        if frame_index < len(predicted.frames) and frame_index < len(gold.frames):
                            frame_fields_correct += (
                                getattr(predicted.frames[frame_index], field_name)
                                == getattr(gold.frames[frame_index], field_name)
                            )
                if not semantic_match and len(mismatch_examples) < 5:
                    mismatch_examples.append({
                        "english": example.english,
                        "expected": example.target,
                        "prediction": prediction,
                        "problem": "semantic structure mismatch",
                    })
    return {
        "examples": total_examples,
        "loss": sum(losses) / len(losses),
        "exact": exact,
        "exact_accuracy": exact / len(examples),
        "parseable": parseable,
        "parseable_accuracy": parseable / len(examples),
        "semantic_exact": structural_exact,
        "semantic_exact_accuracy": structural_exact / len(examples),
        "act_correct": act_correct,
        "act_accuracy": act_correct / total_examples,
        "frame_count_correct": frame_count_correct,
        "frame_count_accuracy": frame_count_correct / total_examples,
        "frame_fields_correct": frame_fields_correct,
        "frame_fields_total": frame_fields_total,
        "frame_field_accuracy": (
            frame_fields_correct / frame_fields_total if frame_fields_total else 0.0
        ),
        "links_correct": links_correct,
        "links_accuracy": links_correct / total_examples,
        "by_frame_count": {
            str(frame_count): {
                **counts,
                "semantic_exact_accuracy": counts["semantic_exact"] / counts["examples"],
            }
            for frame_count, counts in sorted(by_frame_count.items())
        },
        "mismatch_examples": mismatch_examples[:5],
    }


def load_finetuned_model(
    adapter_dir: Path | str,
    *,
    device: torch.device | None = None,
):
    resolved_device = device or torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )
    tokenizer = AutoTokenizer.from_pretrained(adapter_dir)
    base_model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_ID)
    model = PeftModel.from_pretrained(base_model, adapter_dir).to(resolved_device)
    model.eval()
    return model, tokenizer


def translate_text(
    english: str,
    model,
    tokenizer,
    *,
    device: torch.device,
) -> str:
    if not english.strip():
        raise ValueError("English input must not be empty")
    inputs = tokenizer(
        PROMPT_PREFIX + english,
        return_tensors="pt",
        truncation=True,
        max_length=MAX_INPUT_TOKENS,
    ).to(device)
    with torch.inference_mode():
        generated = model.generate(
            **inputs,
            max_new_tokens=MAX_TARGET_TOKENS,
            num_beams=1,
        )
    decoded = tokenizer.decode(generated[0], skip_special_tokens=True)
    return _format_generated_output(decoded)


def evaluate_saved_adapter(
    *,
    corpus_dir: Path,
    multiframe_data: Path,
    quantity_data: Path,
    adapter_dir: Path,
    validation_limit: int,
    batch_size: int,
    seed: int,
    report_path: Path | None = None,
) -> dict[str, object]:
    records = load_pointer_records(corpus_dir, multiframe_data, quantity_data)
    all_examples = _examples(records)
    validation = select_validation_examples(
        tuple(example for example in all_examples if example.split == "val"),
        limit=validation_limit,
        seed=seed,
    )
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, tokenizer = load_finetuned_model(adapter_dir, device=device)
    report = evaluate_model(
        model,
        tokenizer,
        validation,
        batch_size=batch_size,
        device=device,
    )
    report["validation_strategy"] = "deterministic round-robin by gold frame count"
    report["seed"] = seed
    report["validation_ids"] = [example.record_id for example in validation]
    output_path = report_path or adapter_dir / "stratified_validation_report.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report


def train(
    *,
    corpus_dir: Path,
    multiframe_data: Path = CURRICULUM_DATA,
    quantity_data: Path,
    output_dir: Path,
    epochs: int,
    batch_size: int,
    max_base_examples: int,
    validation_limit: int,
    learning_rate: float,
    seed: int,
    resume_state: Path | None = None,
    checkpoint_interval: int = 25,
    multiframe_repeat: int = 1,
    initialize_adapter: Path | None = None,
) -> dict[str, object]:
    if epochs <= 0 or batch_size <= 0 or validation_limit <= 0 or checkpoint_interval <= 0:
        raise ValueError("epochs, batch size, validation limit, and checkpoint interval must be positive")
    records = load_pointer_records(corpus_dir, multiframe_data, quantity_data)
    all_examples = _examples(records)
    train_examples = select_training_examples(
        tuple(example for example in all_examples if example.split == "train"),
        max_base_examples=max_base_examples,
        seed=seed,
        multiframe_repeat=multiframe_repeat,
    )
    validation = [
        example for example in all_examples if example.split == "val"
    ]
    validation = select_validation_examples(
        validation, limit=validation_limit, seed=seed
    )
    if not train_examples:
        raise ValueError("training split is empty")

    torch.manual_seed(seed)
    random.seed(seed)
    torch.set_num_threads(min(4, torch.get_num_threads()))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
    base_model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_ID)
    if initialize_adapter is None:
        model = get_peft_model(
            base_model,
            LoraConfig(
                task_type=TaskType.SEQ_2_SEQ_LM,
                r=8,
                lora_alpha=16,
                lora_dropout=0.05,
                target_modules=["q", "v"],
            ),
        )
    else:
        model = PeftModel.from_pretrained(
            base_model,
            initialize_adapter,
            is_trainable=True,
        )
    model = model.to(device)
    trainable_parameters = [
        parameter for parameter in model.parameters() if parameter.requires_grad
    ]
    optimizer = torch.optim.AdamW(trainable_parameters, lr=learning_rate)

    start_epoch = 1
    resume_batch = 1
    if resume_state is not None and resume_state.is_file():
        state = torch.load(resume_state, map_location="cpu", weights_only=True)
        if state["model_id"] != MODEL_ID or state["seed"] != seed:
            raise ValueError("resume checkpoint model or seed does not match this run")
        if int(state["epoch"]) > epochs:
            raise ValueError(
                "resume checkpoint has completed the requested number of epochs"
            )
        set_peft_model_state_dict(model, state["adapter_state"])
        optimizer.load_state_dict(state["optimizer_state"])
        start_epoch = int(state["epoch"])
        resume_batch = int(state["next_batch"])
        print(
            f"Resuming at epoch {start_epoch}, batch {resume_batch}",
            flush=True,
        )

    def save_resume_state(epoch: int, next_batch: int) -> None:
        if resume_state is None:
            return
        resume_state.parent.mkdir(parents=True, exist_ok=True)
        temporary = resume_state.with_suffix(resume_state.suffix + ".tmp")
        torch.save(
            {
                "model_id": MODEL_ID,
                "seed": seed,
                "epoch": epoch,
                "next_batch": next_batch,
                "adapter_state": get_peft_model_state_dict(model),
                "optimizer_state": optimizer.state_dict(),
            },
            temporary,
        )
        os.replace(temporary, resume_state)

    validation_metrics: dict[str, float | int] = {}
    for epoch in range(start_epoch, epochs + 1):
        model.train()
        shuffled = list(train_examples)
        random.Random(seed + epoch).shuffle(shuffled)
        train_losses = []
        batches = _batches(shuffled, batch_size)
        for batch_index, batch in enumerate(batches, start=1):
            if epoch == start_epoch and batch_index < resume_batch:
                continue
            inputs, labels = _encode_batch(tokenizer, batch, device)
            optimizer.zero_grad(set_to_none=True)
            output = model(**inputs, labels=labels)
            output.loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            train_losses.append(float(output.loss.item()))
            if batch_index % 10 == 0:
                print(
                    f"Epoch {epoch}/{epochs} batch {batch_index}/{len(batches)}",
                    flush=True,
                )
            if batch_index % checkpoint_interval == 0:
                save_resume_state(epoch, batch_index + 1)
        if not train_losses and epoch == start_epoch and resume_batch > len(batches):
            print(f"Epoch {epoch}/{epochs} batches already complete; validating", flush=True)
        validation_metrics = evaluate_model(
            model, tokenizer, validation, batch_size=batch_size, device=device
        )
        train_loss = sum(train_losses) / max(len(train_losses), 1)
        print(
            f"Epoch {epoch}/{epochs} train_loss={train_loss:.4f} "
            f"val_loss={validation_metrics['loss']:.4f} "
            f"val_exact={validation_metrics['exact']}/{validation_metrics['examples']}",
            flush=True,
        )
        save_resume_state(epoch + 1, 1)

    output_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(output_dir)
    tokenizer.save_pretrained(output_dir)
    metadata = {
        "base_model": MODEL_ID,
        "tuning_method": "LoRA",
        "trainable_parameters": sum(parameter.numel() for parameter in trainable_parameters),
        "total_parameters": sum(parameter.numel() for parameter in model.parameters()),
        "epochs": epochs,
        "batch_size": batch_size,
        "learning_rate": learning_rate,
        "seed": seed,
        "training_examples": len(train_examples),
        "multiframe_repeat": multiframe_repeat,
        "max_base_examples": max_base_examples,
        "validation_strategy": "deterministic round-robin by gold frame count",
        "validation": validation_metrics,
    }
    (output_dir / "training_metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-dir", type=Path, default=DEFAULT_CORPUS_DIR)
    parser.add_argument("--multiframe-data", type=Path, default=CURRICULUM_DATA)
    parser.add_argument("--quantity-data", type=Path, default=QUANTITY_DATA)
    parser.add_argument("--output-dir", type=Path, default=MODEL_OUTPUT)
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--max-base-examples", type=int, default=5000)
    parser.add_argument("--validation-limit", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=5e-5)
    parser.add_argument("--multiframe-repeat", type=int, default=1)
    parser.add_argument(
        "--initialize-adapter",
        type=Path,
        help="continue from an existing LoRA adapter without changing it in place",
    )
    parser.add_argument("--seed", type=int, default=1729)
    inference_group = parser.add_mutually_exclusive_group()
    inference_group.add_argument(
        "--translate",
        help="translate one English sentence using the saved adapter",
    )
    inference_group.add_argument(
        "--evaluate-only",
        action="store_true",
        help="evaluate an existing adapter on stratified held-out validation data",
    )
    parser.add_argument(
        "--report-path",
        type=Path,
        help="write the evaluation JSON report to this path",
    )
    parser.add_argument(
        "--resume-state",
        type=Path,
        help="resume from an adapter/optimizer checkpoint and save progress there",
    )
    parser.add_argument("--checkpoint-interval", type=int, default=25)
    args = parser.parse_args()
    if args.translate is not None:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model, tokenizer = load_finetuned_model(args.output_dir, device=device)
        print(translate_text(args.translate, model, tokenizer, device=device))
        return
    if args.evaluate_only:
        report = evaluate_saved_adapter(
            corpus_dir=args.corpus_dir,
            multiframe_data=args.multiframe_data,
            quantity_data=args.quantity_data,
            adapter_dir=args.output_dir,
            validation_limit=args.validation_limit,
            batch_size=args.batch_size,
            seed=args.seed,
            report_path=args.report_path,
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        return
    result = train(
        corpus_dir=args.corpus_dir,
        multiframe_data=args.multiframe_data,
        quantity_data=args.quantity_data,
        output_dir=args.output_dir,
        epochs=args.epochs,
        batch_size=args.batch_size,
        max_base_examples=args.max_base_examples,
        validation_limit=args.validation_limit,
        learning_rate=args.learning_rate,
        seed=args.seed,
        resume_state=args.resume_state,
        checkpoint_interval=args.checkpoint_interval,
        multiframe_repeat=args.multiframe_repeat,
        initialize_adapter=args.initialize_adapter,
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
