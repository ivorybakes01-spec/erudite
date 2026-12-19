"""Hybrid supervised and reference-reward training for FLAN-T5 CBIT outputs."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import os
import random
from pathlib import Path
from typing import Sequence

import torch
from peft import (
    PeftModel,
    get_peft_model_state_dict,
    set_peft_model_state_dict,
)
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

from eru.neural.cbit_flan_t5 import (
    CURRICULUM_DATA,
    MAX_INPUT_TOKENS,
    MAX_TARGET_TOKENS,
    MODEL_ID,
    PROMPT_PREFIX,
    TranslationExample,
    _encode_batch,
    _format_generated_output,
)
from eru.neural.cbit_pointer import (
    DEFAULT_CORPUS_DIR,
    QUANTITY_DATA,
    serialize_pointer_record,
)
from eru.neural.cbit_rl_reward import (
    DEFAULT_HELDOUT_BENCHMARK,
    DEFAULT_REFERENCE_DATA,
    CandidateReward,
    ReviewedReferenceSet,
    load_english_inputs,
    load_reviewed_references,
    load_sft_corpus_and_schema,
    score_candidate,
)


DEFAULT_INITIAL_ADAPTER = (
    Path(__file__).with_name("checkpoints") / "flan_t5_cbit_lora_v2"
)
DEFAULT_OUTPUT_DIR = (
    Path(__file__).with_name("checkpoints") / "flan_t5_cbit_hybrid_rl_v1"
)


@dataclass(frozen=True)
class TrainingReward:
    record_id: str
    reward: float
    structural_valid: bool
    semantic_status: str
    issues: tuple[str, ...]


def _load_reference_set(
    *,
    reference_data: Path,
    heldout_benchmark: Path,
    corpus_dir: Path,
    multiframe_data: Path,
    quantity_data: Path,
) -> tuple[ReviewedReferenceSet, str, tuple[str, ...]]:
    records, base_schema = load_sft_corpus_and_schema(
        corpus_dir=corpus_dir,
        multiframe_data=multiframe_data,
        quantity_data=quantity_data,
    )
    forbidden = {record.english for record in records}
    forbidden.update(load_english_inputs(heldout_benchmark))
    references = load_reviewed_references(
        reference_data,
        base_schema=base_schema,
        forbidden_english=tuple(forbidden),
    )
    digest = hashlib.sha256(reference_data.read_bytes()).hexdigest()
    new_predicates = tuple(
        sorted(
            set(references.schema["predicates"])
            - set(base_schema["predicates"])
        )
    )
    return references, digest, new_predicates


def _sample_sequences(
    model,
    tokenizer,
    english: str,
    *,
    samples_per_prompt: int,
    device: torch.device,
) -> tuple[torch.Tensor, dict[str, torch.Tensor], list[str]]:
    source = tokenizer(
        PROMPT_PREFIX + english,
        return_tensors="pt",
        truncation=True,
        max_length=MAX_INPUT_TOKENS,
    )
    inputs = {name: tensor.to(device) for name, tensor in source.items()}
    with torch.no_grad():
        generated = model.generate(
            **inputs,
            do_sample=True,
            top_p=1.0,
            temperature=1.0,
            num_return_sequences=samples_per_prompt,
            max_new_tokens=MAX_TARGET_TOKENS,
            pad_token_id=tokenizer.pad_token_id,
            return_dict_in_generate=True,
        )
    sequences = generated.sequences
    repeated_inputs = {
        name: tensor.repeat_interleave(sequences.shape[0], dim=0)
        for name, tensor in inputs.items()
    }
    decoded = tokenizer.batch_decode(
        sequences,
        skip_special_tokens=True,
    )
    formatted = [_format_generated_output(text) for text in decoded]
    return sequences, repeated_inputs, formatted


def _sequence_log_probabilities(
    model,
    inputs: dict[str, torch.Tensor],
    sequences: torch.Tensor,
    *,
    pad_token_id: int,
) -> torch.Tensor:
    if sequences.shape[1] < 2:
        raise ValueError("generation returned no target tokens")
    target_tokens = sequences[:, 1:]
    output = model(
        **inputs,
        decoder_input_ids=sequences[:, :-1],
        use_cache=False,
    )
    token_log_probabilities = torch.log_softmax(output.logits, dim=-1).gather(
        -1,
        target_tokens.unsqueeze(-1),
    ).squeeze(-1)
    target_mask = target_tokens.ne(pad_token_id)
    return (token_log_probabilities * target_mask).sum(dim=1)


def _reward_candidates(
    english: str,
    outputs: Sequence[str],
    *,
    reference_set: ReviewedReferenceSet,
) -> tuple[TrainingReward, ...]:
    reference_map = reference_set.by_english
    rewards: list[TrainingReward] = []
    for index, output in enumerate(outputs):
        result: CandidateReward = score_candidate(
            english,
            output,
            references=reference_map,
            schema=reference_set.schema,
        )
        rewards.append(
            TrainingReward(
                f"sample-{index + 1}",
                result.reward,
                result.structural_valid,
                result.semantic_status,
                result.issues,
            )
        )
    return tuple(rewards)


def train_hybrid(
    *,
    reference_set: ReviewedReferenceSet,
    reference_digest: str,
    initial_adapter: Path,
    output_dir: Path,
    epochs: int,
    samples_per_prompt: int,
    learning_rate: float,
    supervised_loss_weight: float,
    seed: int,
    resume_state: Path,
) -> dict[str, object]:
    if epochs <= 0 or samples_per_prompt < 2:
        raise ValueError("epochs must be positive and samples_per_prompt at least two")
    if learning_rate <= 0 or supervised_loss_weight <= 0:
        raise ValueError("learning_rate and supervised_loss_weight must be positive")
    if initial_adapter.resolve() == output_dir.resolve():
        raise ValueError("output_dir must differ from initial_adapter")
    if not (initial_adapter / "adapter_config.json").is_file():
        raise FileNotFoundError(
            f"supervised adapter is not complete: {initial_adapter}"
        )
    run_config = {
        "initial_adapter": str(initial_adapter.resolve()),
        "reference_digest": reference_digest,
        "samples_per_prompt": samples_per_prompt,
        "learning_rate": learning_rate,
        "supervised_loss_weight": supervised_loss_weight,
        "seed": seed,
    }
    if output_dir.exists() and not resume_state.is_file() and any(output_dir.iterdir()):
        raise FileExistsError(
            f"{output_dir} is not empty and has no resumable state; use a new output directory"
        )

    torch.manual_seed(seed)
    random.seed(seed)
    torch.set_num_threads(min(4, torch.get_num_threads()))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    tokenizer = AutoTokenizer.from_pretrained(initial_adapter)
    if tokenizer.pad_token_id is None:
        raise RuntimeError("the tokenizer must define a padding token for training")
    base_model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_ID)
    model = PeftModel.from_pretrained(
        base_model,
        initial_adapter,
        is_trainable=True,
    ).to(device)
    trainable_parameters = [
        parameter for parameter in model.parameters() if parameter.requires_grad
    ]
    if not trainable_parameters:
        raise RuntimeError("the initialized adapter has no trainable parameters")
    optimizer = torch.optim.AdamW(trainable_parameters, lr=learning_rate)
    start_epoch = 1
    resume_position = 0
    epoch_accumulator: dict[str, float] = {
        "total_loss": 0.0,
        "policy_loss": 0.0,
        "supervised_loss": 0.0,
        "reward_total": 0.0,
        "valid_total": 0.0,
        "exact_total": 0.0,
        "examples_processed": 0.0,
    }
    reward_log: list[TrainingReward] = []
    epoch_metrics: list[dict[str, float | int]] = []

    python_rng_state = random.getstate()
    torch_rng_state = torch.get_rng_state()
    cuda_rng_state = torch.cuda.get_rng_state_all() if torch.cuda.is_available() else []
    if resume_state.is_file():
        state = torch.load(resume_state, map_location="cpu", weights_only=True)
        if state["model_id"] != MODEL_ID or state["run_config"] != run_config:
            raise ValueError("resume state does not match model, references, or settings")
        start_epoch = int(state["epoch"])
        resume_position = int(state["next_position"])
        epoch_accumulator.update(
            {
                name: float(value)
                for name, value in state.get("epoch_accumulator", {}).items()
            }
        )
        if start_epoch > epochs:
            raise ValueError(
                "resume state has completed the requested epochs; choose a new output directory"
            )
        set_peft_model_state_dict(model, state["adapter_state"])
        optimizer.load_state_dict(state["optimizer_state"])
        reward_log = [
            TrainingReward(
                item["record_id"],
                float(item["reward"]),
                bool(item["structural_valid"]),
                item["semantic_status"],
                tuple(item["issues"]),
            )
            for item in state.get("reward_log", [])
        ]
        epoch_metrics = [
            dict(item)
            for item in state.get("epoch_metrics", [])
        ]
        epoch_metrics = list(state.get("epoch_metrics", []))
        python_rng_state = state["python_rng_state"]
        torch_rng_state = state["torch_rng_state"]
        cuda_rng_state = state.get("cuda_rng_state", [])
        random.setstate(python_rng_state)
        torch.set_rng_state(torch_rng_state)
        if cuda_rng_state and torch.cuda.is_available():
            torch.cuda.set_rng_state_all(cuda_rng_state)
        print(
            f"Resuming hybrid training at epoch {start_epoch}, "
            f"reference {resume_position + 1}",
            flush=True,
        )

    def save_resume_state(epoch: int, next_position: int) -> None:
        resume_state.parent.mkdir(parents=True, exist_ok=True)
        temporary = resume_state.with_suffix(resume_state.suffix + ".tmp")
        torch.save(
            {
                "model_id": MODEL_ID,
                "run_config": run_config,
                "epoch": epoch,
                "next_position": next_position,
                "adapter_state": get_peft_model_state_dict(model),
                "optimizer_state": optimizer.state_dict(),
                "reward_log": [asdict(item) for item in reward_log],
                "epoch_metrics": epoch_metrics,
                "epoch_metrics": epoch_metrics,
                "epoch_accumulator": epoch_accumulator,
                "python_rng_state": random.getstate(),
                "torch_rng_state": torch.get_rng_state(),
                "cuda_rng_state": torch.cuda.get_rng_state_all()
                if torch.cuda.is_available()
                else [],
            },
            temporary,
        )
        os.replace(temporary, resume_state)

    references = list(reference_set.references)
    training_examples = tuple(
        TranslationExample(
            reference.record_id,
            "train",
            reference.english,
            serialize_pointer_record(
                reference.record.act,
                reference.record.frames,
                reference.record.links,
            ),
            len(reference.record.frames),
        )
        for reference in references
    )
    model.eval()
    for epoch in range(start_epoch, epochs + 1):
        order = list(range(len(references)))
        random.Random(seed + epoch).shuffle(order)
        if epoch != start_epoch:
            epoch_accumulator = {
                "total_loss": 0.0,
                "policy_loss": 0.0,
                "supervised_loss": 0.0,
                "reward_total": 0.0,
                "valid_total": 0.0,
                "exact_total": 0.0,
                "examples_processed": 0.0,
            }

        first_position = resume_position if epoch == start_epoch else 0
        if first_position > len(order):
            raise ValueError("resume state reference position is out of range")
        for position in range(first_position, len(order)):
            reference_index = order[position]
            reference = references[reference_index]
            sequence_ids, repeated_inputs, outputs = _sample_sequences(
                model,
                tokenizer,
                reference.english,
                samples_per_prompt=samples_per_prompt,
                device=device,
            )
            sample_rewards = _reward_candidates(
                reference.english,
                outputs,
                reference_set=reference_set,
            )
            reward_values = torch.tensor(
                [item.reward for item in sample_rewards],
                dtype=torch.float32,
                device=device,
            )
            advantages = reward_values - reward_values.mean()
            sequence_log_probs = _sequence_log_probabilities(
                model,
                repeated_inputs,
                sequence_ids,
                pad_token_id=tokenizer.pad_token_id,
            )
            policy_loss = -(advantages * sequence_log_probs).mean()

            sft_inputs, sft_labels = _encode_batch(
                tokenizer,
                (training_examples[reference_index],),
                device,
            )
            supervised_loss = model(**sft_inputs, labels=sft_labels).loss
            loss = policy_loss + supervised_loss_weight * supervised_loss

            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(trainable_parameters, 1.0)
            optimizer.step()

            epoch_accumulator["total_loss"] += float(loss.detach().item())
            epoch_accumulator["policy_loss"] += float(policy_loss.detach().item())
            epoch_accumulator["supervised_loss"] += float(supervised_loss.detach().item())
            epoch_accumulator["reward_total"] += float(reward_values.sum().item())
            epoch_accumulator["valid_total"] += sum(
                item.structural_valid for item in sample_rewards
            )
            epoch_accumulator["exact_total"] += sum(
                item.reward == 1.0 for item in sample_rewards
            )
            epoch_accumulator["examples_processed"] += 1
            reward_log.extend(
                TrainingReward(
                    reference.record_id,
                    item.reward,
                    item.structural_valid,
                    item.semantic_status,
                    item.issues,
                )
                for item in sample_rewards
            )
            save_resume_state(epoch, position + 1)

        example_count = int(epoch_accumulator["examples_processed"])
        if example_count == 0:
            raise RuntimeError("no references were processed in this epoch")
        sample_count = example_count * samples_per_prompt
        metrics: dict[str, float | int] = {
            "epoch": epoch,
            "mean_total_loss": epoch_accumulator["total_loss"] / example_count,
            "mean_policy_loss": epoch_accumulator["policy_loss"] / example_count,
            "mean_supervised_loss": epoch_accumulator["supervised_loss"] / example_count,
            "sample_count": sample_count,
            "structurally_valid_samples": int(epoch_accumulator["valid_total"]),
            "structural_validity_rate": epoch_accumulator["valid_total"] / sample_count,
            "exact_semantic_matches": int(epoch_accumulator["exact_total"]),
            "exact_semantic_match_rate": epoch_accumulator["exact_total"] / sample_count,
            "mean_binary_reward": epoch_accumulator["reward_total"] / sample_count,
        }
        epoch_metrics.append(metrics)
        print(json.dumps(metrics, sort_keys=True), flush=True)
        epoch_accumulator = {
            "total_loss": 0.0,
            "policy_loss": 0.0,
            "supervised_loss": 0.0,
            "reward_total": 0.0,
            "valid_total": 0.0,
            "exact_total": 0.0,
            "examples_processed": 0.0,
        }
        save_resume_state(epoch + 1, 0)
        resume_position = 0

    output_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(output_dir)
    tokenizer.save_pretrained(output_dir)
    (output_dir / "hybrid_training_metadata.json").write_text(
        json.dumps(
            {
                "base_model": MODEL_ID,
                "initial_adapter": str(initial_adapter),
                "objective": "centered sequence-level REINFORCE plus supervised reference loss",
                "structural_reward_gate": True,
                "semantic_reward": "exact act/frame/field/link match to user-reviewed references",
                "reviewed_reference_sha256": reference_digest,
                "review_authority_required": "user",
                "heldout_benchmark_used_for_training": False,
                "epochs": epochs,
                "samples_per_prompt": samples_per_prompt,
                "learning_rate": learning_rate,
                "supervised_loss_weight": supervised_loss_weight,
                "seed": seed,
                "epoch_metrics": epoch_metrics,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    (output_dir / "sample_rewards.jsonl").write_text(
        "".join(json.dumps(asdict(item), sort_keys=True) + "\n" for item in reward_log),
        encoding="utf-8",
    )
    return {"epoch_metrics": epoch_metrics, "output_dir": str(output_dir)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-data", type=Path, default=DEFAULT_REFERENCE_DATA)
    parser.add_argument("--heldout-benchmark", type=Path, default=DEFAULT_HELDOUT_BENCHMARK)
    parser.add_argument("--corpus-dir", type=Path, default=DEFAULT_CORPUS_DIR)
    parser.add_argument("--multiframe-data", type=Path, default=CURRICULUM_DATA)
    parser.add_argument("--quantity-data", type=Path, default=QUANTITY_DATA)
    parser.add_argument("--initialize-adapter", type=Path, default=DEFAULT_INITIAL_ADAPTER)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--samples-per-prompt", type=int, default=4)
    parser.add_argument("--learning-rate", type=float, default=1e-6)
    parser.add_argument("--supervised-loss-weight", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=1847)
    parser.add_argument(
        "--resume-state",
        type=Path,
        help="resume optimizer and adapter state (defaults to OUTPUT_DIR/resume_state.pt)",
    )
    parser.add_argument(
        "--validate-data-only",
        action="store_true",
        help="check review metadata, schemas, and train/holdout overlap without training",
    )
    args = parser.parse_args()

    reference_set, reference_digest, new_predicates = _load_reference_set(
        reference_data=args.reference_data,
        heldout_benchmark=args.heldout_benchmark,
        corpus_dir=args.corpus_dir,
        multiframe_data=args.multiframe_data,
        quantity_data=args.quantity_data,
    )
    print(
        json.dumps(
            {
                "reviewed_references": len(reference_set.references),
                "reviewed_reference_sha256": reference_digest,
                "new_reference_labels": new_predicates,
            },
            sort_keys=True,
        ),
        flush=True,
    )
    if args.validate_data_only:
        return
    result = train_hybrid(
        reference_set=reference_set,
        reference_digest=reference_digest,
        initial_adapter=args.initialize_adapter,
        output_dir=args.output_dir,
        epochs=args.epochs,
        samples_per_prompt=args.samples_per_prompt,
        learning_rate=args.learning_rate,
        supervised_loss_weight=args.supervised_loss_weight,
        seed=args.seed,
        resume_state=args.resume_state or args.output_dir / "resume_state.pt",
    )
    print(json.dumps(result, indent=2, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
