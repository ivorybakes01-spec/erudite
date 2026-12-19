"""From-scratch Eru-to-English sequence translation pipeline."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import random
import re
from typing import Any, Iterable, Sequence

import torch
from torch import nn
from torch.nn.utils.rnn import pad_sequence


DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "eru_to_english_variants"
CHECKPOINT = Path(__file__).with_name("checkpoints") / "eru_to_english_variants.pt"
SPECIAL_TOKENS = ("<PAD>", "<UNK>", "<BOS>", "<EOS>")
PAD_ID, UNK_ID, BOS_ID, EOS_ID = range(len(SPECIAL_TOKENS))
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_]+|[^\w\s]", re.UNICODE)


def tokenize(text: str) -> tuple[str, ...]:
    return tuple(TOKEN_PATTERN.findall(text.strip()))


@dataclass(frozen=True)
class Vocabulary:
    tokens: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.tokens[:4] != SPECIAL_TOKENS:
            raise ValueError("vocabulary must begin with PAD, UNK, BOS, and EOS")
        if len(set(self.tokens)) != len(self.tokens):
            raise ValueError("vocabulary tokens must be unique")

    @classmethod
    def from_texts(cls, texts: Iterable[str]) -> "Vocabulary":
        observed = sorted({token for text in texts for token in tokenize(text)})
        return cls((*SPECIAL_TOKENS, *(token for token in observed if token not in SPECIAL_TOKENS)))

    @property
    def token_to_id(self) -> dict[str, int]:
        return {token: index for index, token in enumerate(self.tokens)}

    def encode(self, text: str) -> list[int]:
        ids = self.token_to_id
        return [ids.get(token, UNK_ID) for token in tokenize(text)] or [UNK_ID]

    def decode(self, ids: Sequence[int]) -> str:
        tokens = [self.tokens[index] for index in ids if index not in {PAD_ID, BOS_ID, EOS_ID}]
        text = ""
        for token in tokens:
            if token in ".,!?;:)]}" or (text and token.startswith("'")):
                text += token
            else:
                text += (" " if text else "") + token
        return text


@dataclass(frozen=True)
class TranslationExample:
    record_id: str
    source: str
    target: str
    split: str
    category: str
    variant_index: int


def serialize_eru_input(value: Any) -> str:
    """Preserve JSON structure while producing a deterministic token sequence."""
    def emit(item: Any) -> str:
        if isinstance(item, dict):
            fields = " ".join(f"{key.upper()} = {emit(item[key])}" for key in sorted(item) if item[key] is not None)
            return "{ " + fields + " }"
        if isinstance(item, list):
            return "[ " + " ".join(emit(element) for element in item) + " ]"
        if isinstance(item, bool):
            return "TRUE" if item else "FALSE"
        return str(item).upper()
    return emit(value)


def load_dataset(data_dir: Path | str = DATA_DIR, *, variants_as_examples: bool = True) -> tuple[TranslationExample, ...]:
    path = Path(data_dir) / "dataset.jsonl"
    if not path.is_file():
        raise FileNotFoundError(path)
    examples: list[TranslationExample] = []
    seen: set[str] = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if row["id"] in seen:
            raise ValueError(f"duplicate record id at line {line_number}: {row['id']}")
        seen.add(row["id"])
        variants = row.get("english_variants")
        if not isinstance(variants, list) or not variants:
            raise ValueError(f"record {row['id']} has no English variants")
        targets = variants if variants_as_examples else (variants[0],)
        source = serialize_eru_input(row["eru_input"])
        for index, target in enumerate(targets):
            examples.append(TranslationExample(str(row["id"]), source, str(target), str(row["split"]), str(row.get("semantic_category", "other")), index))
    if not examples:
        raise ValueError("dataset contains no examples")
    return tuple(examples)


class AttentionalGRU(nn.Module):
    """Small bidirectional-GRU encoder and attentive GRU decoder."""

    def __init__(self, source_vocab_size: int, target_vocab_size: int, model_dim: int = 64, hidden_dim: int = 32, dropout: float = 0.1, max_length: int = 160) -> None:
        super().__init__()
        self.model_dim = model_dim
        self.hidden_dim = hidden_dim
        self.dropout_probability = dropout
        self.max_length = max_length
        self.source_embedding = nn.Embedding(source_vocab_size, model_dim, padding_idx=PAD_ID)
        self.encoder = nn.GRU(model_dim, hidden_dim, batch_first=True, bidirectional=True)
        encoded_dim = hidden_dim * 2
        self.key_projection = nn.Linear(encoded_dim, model_dim, bias=False)
        self.target_embedding = nn.Embedding(target_vocab_size, model_dim, padding_idx=PAD_ID)
        self.initial_hidden = nn.Linear(encoded_dim, model_dim)
        self.decoder = nn.GRU(model_dim + encoded_dim, model_dim, batch_first=True)
        self.output = nn.Linear(model_dim + encoded_dim, target_vocab_size)
        self.dropout = nn.Dropout(dropout)

    def encode(self, source: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        mask = source.eq(PAD_ID)
        encoded, final = self.encoder(self.dropout(self.source_embedding(source)))
        summary = torch.cat((final[-2], final[-1]), dim=-1)
        hidden = torch.tanh(self.initial_hidden(summary)).unsqueeze(0)
        return encoded, self.key_projection(encoded), mask, hidden

    def forward(self, source: torch.Tensor, decoder_input: torch.Tensor) -> torch.Tensor:
        encoded, keys, mask, hidden = self.encode(source)
        outputs = []
        for position in range(decoder_input.shape[1]):
            query = hidden[-1]
            scores = torch.bmm(keys, query.unsqueeze(-1)).squeeze(-1) / math.sqrt(self.model_dim)
            attention = torch.softmax(scores.masked_fill(mask, float("-inf")), dim=-1)
            context = torch.bmm(attention.unsqueeze(1), encoded).squeeze(1)
            embedded = self.dropout(self.target_embedding(decoder_input[:, position]))
            decoded, hidden = self.decoder(torch.cat((embedded, context), dim=-1).unsqueeze(1), hidden)
            outputs.append(self.output(torch.cat((decoded[:, 0], context), dim=-1)))
        return torch.stack(outputs, dim=1)


def make_batch(examples: Sequence[TranslationExample], source_vocab: Vocabulary, target_vocab: Vocabulary, indices: Sequence[int]) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    source_rows = [torch.tensor([BOS_ID, *source_vocab.encode(examples[index].source), EOS_ID]) for index in indices]
    target_rows = []
    decoder_rows = []
    for index in indices:
        tokens = [*target_vocab.encode(examples[index].target), EOS_ID]
        target_rows.append(torch.tensor(tokens))
        decoder_rows.append(torch.tensor([BOS_ID, *tokens[:-1]]))
    return (pad_sequence(source_rows, batch_first=True, padding_value=PAD_ID), pad_sequence(decoder_rows, batch_first=True, padding_value=PAD_ID), pad_sequence(target_rows, batch_first=True, padding_value=PAD_ID))


@dataclass(frozen=True)
class TrainingResult:
    model: AttentionalGRU
    source_vocabulary: Vocabulary
    target_vocabulary: Vocabulary
    training_losses: tuple[float, ...]
    validation_losses: tuple[float, ...]
    best_epoch: int
    parameter_count: int


def evaluate_loss(model: AttentionalGRU, examples: Sequence[TranslationExample], source_vocab: Vocabulary, target_vocab: Vocabulary, batch_size: int) -> float:
    model.eval()
    total = 0.0
    tokens = 0
    with torch.no_grad():
        for start in range(0, len(examples), batch_size):
            source, decoder, target = make_batch(examples, source_vocab, target_vocab, range(start, min(start + batch_size, len(examples))))
            logits = model(source, decoder)
            loss = nn.functional.cross_entropy(logits.reshape(-1, logits.shape[-1]), target.reshape(-1), ignore_index=PAD_ID, reduction="sum")
            total += float(loss)
            tokens += int(target.ne(PAD_ID).sum())
    return total / max(tokens, 1)


def train(examples: Sequence[TranslationExample] | None = None, *, epochs: int = 3, batch_size: int = 128, learning_rate: float = 0.001, patience: int = 2, seed: int = 1729, model_dim: int = 64, hidden_dim: int = 32) -> TrainingResult:
    rows = tuple(examples if examples is not None else load_dataset())
    train_rows = tuple(row for row in rows if row.split == "train")
    validation_rows = tuple(row for row in rows if row.split in {"val", "validation"})
    if not train_rows or not validation_rows:
        raise ValueError("training and validation splits must both be non-empty")
    if epochs <= 0 or batch_size <= 0:
        raise ValueError("epochs and batch_size must be positive")
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    random.seed(seed)
    source_vocab = Vocabulary.from_texts(row.source for row in train_rows)
    target_vocab = Vocabulary.from_texts(row.target for row in train_rows)
    model = AttentionalGRU(len(source_vocab.tokens), len(target_vocab.tokens), model_dim=model_dim, hidden_dim=hidden_dim)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate)
    generator = torch.Generator().manual_seed(seed)
    train_losses, validation_losses = [], []
    best_validation = float("inf")
    best_state = {key: value.detach().clone() for key, value in model.state_dict().items()}
    best_epoch = 0
    stale = 0
    for epoch in range(1, epochs + 1):
        model.train()
        order = torch.randperm(len(train_rows), generator=generator).tolist()
        total_loss, total_tokens = 0.0, 0
        for start in range(0, len(order), batch_size):
            source, decoder, target = make_batch(train_rows, source_vocab, target_vocab, [order[index] for index in range(start, min(start + batch_size, len(order)))])
            optimizer.zero_grad(set_to_none=True)
            logits = model(source, decoder)
            loss = nn.functional.cross_entropy(logits.reshape(-1, logits.shape[-1]), target.reshape(-1), ignore_index=PAD_ID, reduction="sum")
            valid = int(target.ne(PAD_ID).sum())
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            total_loss += float(loss.detach()) * 1
            total_tokens += valid
        train_loss = total_loss / max(total_tokens, 1)
        validation_loss = evaluate_loss(model, validation_rows, source_vocab, target_vocab, batch_size)
        train_losses.append(train_loss)
        validation_losses.append(validation_loss)
        print(f"Epoch {epoch}/{epochs} train_loss={train_loss:.4f} val_loss={validation_loss:.4f}", flush=True)
        if validation_loss < best_validation:
            best_validation = validation_loss
            best_epoch = epoch
            stale = 0
            best_state = {key: value.detach().clone() for key, value in model.state_dict().items()}
        else:
            stale += 1
            if stale >= patience:
                break
    model.load_state_dict(best_state)
    model.eval()
    return TrainingResult(model, source_vocab, target_vocab, tuple(train_losses), tuple(validation_losses), best_epoch, sum(p.numel() for p in model.parameters()))


def greedy_decode(model: AttentionalGRU, source: torch.Tensor, source_vocabulary: Vocabulary, target_vocabulary: Vocabulary, max_tokens: int = 160) -> str:
    model.eval()
    encoded, keys, mask, hidden = model.encode(source)
    previous = torch.tensor([BOS_ID])
    generated: list[int] = []
    with torch.no_grad():
        for _ in range(min(max_tokens, model.max_length)):
            query = hidden[-1]
            scores = torch.bmm(keys, query.unsqueeze(-1)).squeeze(-1) / math.sqrt(model.model_dim)
            attention = torch.softmax(scores.masked_fill(mask, float("-inf")), dim=-1)
            context = torch.bmm(attention.unsqueeze(1), encoded).squeeze(1)
            embedded = model.target_embedding(previous)
            decoded, hidden = model.decoder(torch.cat((embedded, context), dim=-1).unsqueeze(1), hidden)
            token = int(model.output(torch.cat((decoded[:, 0], context), dim=-1)).argmax(dim=-1)[0])
            if token == EOS_ID:
                break
            if token not in {PAD_ID, BOS_ID}:
                generated.append(token)
            previous = torch.tensor([token])
    return target_vocabulary.decode(generated)


def save_checkpoint(result: TrainingResult, path: str | Path = CHECKPOINT, *, seed: int = 1729, dataset_sha256: str = "") -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "format_version": 1,
        "architecture": "AttentionalGRU",
        "model_config": {"source_vocab_size": len(result.source_vocabulary.tokens), "target_vocab_size": len(result.target_vocabulary.tokens), "model_dim": result.model.model_dim, "hidden_dim": result.model.hidden_dim, "dropout": result.model.dropout_probability, "max_length": result.model.max_length},
        "source_vocabulary": list(result.source_vocabulary.tokens), "target_vocabulary": list(result.target_vocabulary.tokens),
        "state_dict": result.model.state_dict(), "training_losses": list(result.training_losses), "validation_losses": list(result.validation_losses), "best_epoch": result.best_epoch, "parameter_count": result.parameter_count,
        "seed": seed, "dataset_sha256": dataset_sha256,
    }, target)
    return target


class EruToEnglishTranslator:
    def __init__(self, checkpoint: str | Path = CHECKPOINT) -> None:
        payload = torch.load(checkpoint, map_location="cpu", weights_only=True)
        if payload.get("format_version") != 1:
            raise ValueError("unsupported Eru-to-English checkpoint")
        self.source_vocabulary = Vocabulary(tuple(payload["source_vocabulary"]))
        self.target_vocabulary = Vocabulary(tuple(payload["target_vocabulary"]))
        self.model = AttentionalGRU(**payload["model_config"])
        self.model.load_state_dict(payload["state_dict"])
        self.model.eval()

    def translate(self, eru_input: Any, *, max_tokens: int = 160) -> str:
        source = torch.tensor([[BOS_ID, *self.source_vocabulary.encode(serialize_eru_input(eru_input)), EOS_ID]])
        return greedy_decode(self.model, source, self.source_vocabulary, self.target_vocabulary, max_tokens=max_tokens)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    parser.add_argument("--limit", type=int, help="limit training examples for a smoke test")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=0.001)
    parser.add_argument("--variants-as-examples", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()
    rows = load_dataset(args.data_dir, variants_as_examples=args.variants_as_examples)
    if args.limit:
        rows = rows[:args.limit]
    result = train(rows, epochs=args.epochs, batch_size=args.batch_size, learning_rate=args.learning_rate)
    dataset_sha256 = hashlib.sha256((args.data_dir / "dataset.jsonl").read_bytes()).hexdigest()
    checkpoint = save_checkpoint(result, args.checkpoint, dataset_sha256=dataset_sha256)
    print(json.dumps({"checkpoint": str(checkpoint), "parameters": result.parameter_count, "source_vocabulary": len(result.source_vocabulary.tokens), "target_vocabulary": len(result.target_vocabulary.tokens), "training_losses": list(result.training_losses), "validation_losses": list(result.validation_losses), "best_epoch": result.best_epoch}, indent=2))


if __name__ == "__main__":
    main()
