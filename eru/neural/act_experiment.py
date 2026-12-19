"""Train from scratch and evaluate the isolated Phase 2 act classifier."""

from __future__ import annotations

import argparse
from pathlib import Path

import torch

from eru.neural.act_dataset import ACTS, examples_for, phase1_overlap
from eru.neural.act_evaluation import format_act_report, run_act_evaluation
from eru.neural.act_model import (
    CHECKPOINT,
    LoadedActModel,
    count_act_parameters,
    load_act_checkpoint,
)
from eru.neural.act_training import (
    DEFAULT_EPOCHS,
    DEFAULT_SEED,
    save_training_result,
    train_act_classifier,
)


def _run_training(
    epochs: int,
    seed: int,
    checkpoint_path: Path,
) -> LoadedActModel:
    result = train_act_classifier(epochs=epochs, seed=seed)
    save_training_result(result, checkpoint_path)
    loaded = load_act_checkpoint(checkpoint_path)
    phase1_all, phase1_test = phase1_overlap()
    print("NEURAL PHASE 2 TRAINING")
    print(f"Classes: {', '.join(ACTS)}")
    print(
        f"Dataset: {len(examples_for('train'))} train / "
        f"{len(examples_for('validation'))} validation / "
        f"{len(examples_for('test'))} held-out test"
    )
    print(
        f"Best validation loss: "
        f"{result.validation_losses[result.best_epoch - 1]:.4f} "
        f"at epoch {result.best_epoch}/{len(result.training_losses)}"
    )
    print(
        f"Training time: {result.elapsed_seconds:.1f}s; "
        f"parameters: {count_act_parameters(result.model):,}; "
        f"parameter storage: "
        f"{count_act_parameters(result.model) * 4 / (1024 * 1024):.2f} MiB; "
        f"vocabulary: {len(result.vocabulary.tokens):,}; seed: {seed}"
    )
    print(
        f"Abstention thresholds (fixed before test): confidence >= "
        f"{loaded.confidence_threshold:.2f}, margin >= {loaded.margin_threshold:.2f}"
    )
    print(
        f"Phase 1 exact overlap: all={phase1_all}, test={phase1_test}; "
        f"checkpoint: {checkpoint_path}"
    )
    return loaded


def _evaluate_only(checkpoint_path: Path) -> LoadedActModel:
    return load_act_checkpoint(checkpoint_path)


def run_experiment(
    *,
    epochs: int = DEFAULT_EPOCHS,
    seed: int = DEFAULT_SEED,
    checkpoint: str | Path = CHECKPOINT,
    evaluate_only: bool = False,
) -> str:
    path = Path(checkpoint)
    model = (
        _evaluate_only(path)
        if evaluate_only
        else _run_training(epochs, seed, path)
    )
    observations = run_act_evaluation(model)
    return format_act_report(observations)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train and evaluate the Phase 2 communicative-act classifier."
    )
    parser.add_argument("--epochs", type=int, default=DEFAULT_EPOCHS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    parser.add_argument(
        "--evaluate-only",
        action="store_true",
        help="evaluate an existing Phase 2 checkpoint without training",
    )
    args = parser.parse_args()
    torch.set_num_threads(1)
    report = run_experiment(
        epochs=args.epochs,
        seed=args.seed,
        checkpoint=args.checkpoint,
        evaluate_only=args.evaluate_only,
    )
    print(report)


if __name__ == "__main__":
    main()
