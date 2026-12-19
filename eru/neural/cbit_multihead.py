"""Shared byte encoder with five independent autoregressive CBit slot heads."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import random
from typing import Sequence

import torch
from torch import nn
from torch.nn.utils.rnn import pad_sequence

from eru.neural.corpus_seq2seq import Vocabulary, tokenize
from eru.neural.translator_contract import TranslatorCBit
from eru.neural.corpus_seq2seq import PAD_ID

SLOT_NAMES = ("subject", "predicate", "object", "fourth", "modifier")
NA = "NOTAPPLICABLEPARTCBIT"
PAD_ID, BOS_ID, EOS_ID = 0, 1, 2
BYTE_OFFSET = 3
BYTE_VOCAB_SIZE = 259


def _encode_bytes(text: str) -> list[int]:
    return [BYTE_OFFSET + value for value in text.encode("utf-8")]


def _decode_bytes(ids: Sequence[int]) -> str:
    raw = bytes(value - BYTE_OFFSET for value in ids if BYTE_OFFSET <= value < BYTE_VOCAB_SIZE)
    return raw.decode("utf-8", errors="replace")


def cbit_slot_values(cbit: TranslatorCBit) -> tuple[str, ...]:
    fourth = NA
    if cbit.fourth_component is not None:
        fourth = (f"{cbit.fourth_role}:{cbit.fourth_component}"
                  if cbit.fourth_role != "PREDICATE_DEPENDENT"
                  else cbit.fourth_component)
    return (cbit.subject, cbit.predicate, cbit.object, fourth, cbit.modifier or NA)


class FiveHeadCBitModel(nn.Module):
    """Byte-level translator with attentive, copy-capable independent slot heads."""

    def __init__(self, source_vocab_size: int = BYTE_VOCAB_SIZE, *, embedding_dim: int = 48,
                 hidden_dim: int = 48, dropout: float = 0.2, max_output_length: int = 48) -> None:
        super().__init__()
        if source_vocab_size != BYTE_VOCAB_SIZE:
            raise ValueError("byte model requires the fixed 259-symbol byte vocabulary")
        self.embedding_dim = embedding_dim
        self.hidden_dim = hidden_dim
        self.dropout_probability = dropout
        self.max_output_length = max_output_length
        self.source_embedding = nn.Embedding(BYTE_VOCAB_SIZE, embedding_dim, padding_idx=PAD_ID)
        self.target_embedding = nn.Embedding(BYTE_VOCAB_SIZE, embedding_dim, padding_idx=PAD_ID)
        self.encoder = nn.GRU(embedding_dim, hidden_dim, batch_first=True, bidirectional=True)
        self.dropout = nn.Dropout(dropout)
        self.initial_states = nn.ModuleList(nn.Linear(hidden_dim * 2, hidden_dim * 2) for _ in range(5))
        self.decoder = nn.GRU(embedding_dim, hidden_dim * 2, batch_first=True)
        self.attention_query = nn.ModuleList(nn.Linear(hidden_dim * 2, hidden_dim * 2, bias=False) for _ in range(5))
        self.attention_key = nn.Linear(hidden_dim * 2, hidden_dim * 2, bias=False)
        self.attention_fuse = nn.ModuleList(nn.Linear(hidden_dim * 4, hidden_dim * 2) for _ in range(5))
        self.output_heads = nn.ModuleList(
            nn.Linear(hidden_dim * 2, BYTE_VOCAB_SIZE) for _ in range(5)
        )
        self.copy_gates = nn.ModuleList(nn.Linear(hidden_dim * 4, 1) for _ in range(5))

    def encode(self, source: torch.Tensor):
        embedded = self.dropout(self.source_embedding(source))
        encoded, final = self.encoder(embedded)
        summary = torch.cat((final[-2], final[-1]), dim=-1)
        states = tuple(torch.tanh(layer(summary)).unsqueeze(0) for layer in self.initial_states)
        return encoded, source.ne(PAD_ID), summary, states

    def _attend_and_copy(self, decoded: torch.Tensor, encoded: torch.Tensor,
                         source: torch.Tensor, source_mask: torch.Tensor):
        """Return per-slot log probabilities, attending to and copying source bytes."""
        batch_size, _, time_steps, _ = decoded.shape
        outputs = []
        keys = self.attention_key(encoded)
        copy_mask = source_mask & source.ge(BYTE_OFFSET)
        for slot in range(5):
            query = self.attention_query[slot](decoded[:, slot])
            scores = torch.matmul(query, keys.transpose(1, 2)) / (self.hidden_dim * 2) ** 0.5
            scores = scores.masked_fill(~source_mask[:, None, :], torch.finfo(scores.dtype).min)
            attention = torch.softmax(scores, dim=-1)
            context = torch.matmul(attention, encoded)
            fused = torch.tanh(self.attention_fuse[slot](torch.cat((decoded[:, slot], context), dim=-1)))
            vocab_prob = torch.softmax(self.output_heads[slot](fused), dim=-1)

            copy_attention = attention * copy_mask[:, None, :].to(attention.dtype)
            copy_attention = copy_attention / copy_attention.sum(dim=-1, keepdim=True).clamp_min(1e-9)
            copy_prob = vocab_prob.new_zeros((batch_size, time_steps, BYTE_VOCAB_SIZE))
            copy_prob.scatter_add_(2, source[:, None, :].expand(-1, time_steps, -1), copy_attention)
            gate = torch.sigmoid(self.copy_gates[slot](torch.cat((decoded[:, slot], context), dim=-1)))
            probs = (1.0 - gate) * vocab_prob + gate * copy_prob
            outputs.append(probs.clamp_min(1e-9).log())
        return tuple(outputs)

    def forward(self, source: torch.Tensor, decoder_inputs: Sequence[torch.Tensor]):
        if len(decoder_inputs) != 5:
            raise ValueError("the CBit decoder requires five slot input sequences")
        encoded, source_mask, _, states = self.encode(source)
        max_time = max(item.shape[1] for item in decoder_inputs)
        padded = [nn.functional.pad(item, (0, max_time - item.shape[1])) for item in decoder_inputs]
        batch_size = source.shape[0]
        stacked = torch.stack(padded, dim=1).reshape(batch_size * 5, max_time)
        initial = torch.cat(states, dim=0).transpose(0, 1).reshape(batch_size * 5, -1).unsqueeze(0)
        chars = self.dropout(self.target_embedding(stacked))
        decoded, _ = self.decoder(chars, initial)
        decoded = decoded.reshape(batch_size, 5, max_time, -1)
        return self._attend_and_copy(decoded, encoded, source, source_mask)

    @torch.no_grad()
    def generate(self, source: torch.Tensor) -> tuple[str, ...]:
        self.eval()
        if source.shape[0] != 1:
            raise ValueError("five-slot generation currently expects one sentence")
        encoded, source_mask, _, states = self.encode(source)
        hidden = torch.cat(states, dim=0).transpose(0, 1).reshape(1, 5, -1)
        previous = torch.full((1, 5), BOS_ID, dtype=torch.long, device=source.device)
        rows = [[] for _ in range(5)]
        finished = torch.zeros((1, 5), dtype=torch.bool, device=source.device)
        for _ in range(self.max_output_length):
            chars = self.target_embedding(previous).reshape(5, 1, -1)
            decoded, hidden = self.decoder(chars, hidden.reshape(1, 5, -1))
            decoded = decoded[:, 0]
            logits = self._attend_and_copy(decoded.reshape(1, 5, 1, -1), encoded, source, source_mask)
            previous = torch.stack([head[:, 0].argmax(dim=-1) for head in logits], dim=1)
            for head, token in enumerate(previous[0].tolist()):
                if token == EOS_ID:
                    finished[0, head] = True
                elif not finished[0, head]:
                    rows[head].append(token)
            if bool(finished.all()):
                break
        return tuple(_decode_bytes(row) for row in rows)


class LegacyFiveClassCBitModel(nn.Module):
    """Compatibility model for the previous fixed-label five-head checkpoint."""

    def __init__(self, source_vocab_size: int, head_sizes: Sequence[int], *,
                 embedding_dim: int = 96, hidden_dim: int = 96, dropout: float = 0.2) -> None:
        super().__init__()
        self.embedding = nn.Embedding(source_vocab_size, embedding_dim, padding_idx=PAD_ID)
        self.encoder = nn.GRU(embedding_dim, hidden_dim, batch_first=True, bidirectional=True)
        self.dropout = nn.Dropout(dropout)
        self.shared = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim * 2), nn.Tanh(), nn.Dropout(dropout)
        )
        self.output_heads = nn.ModuleList(
            nn.Linear(hidden_dim * 2, size) for size in head_sizes
        )

    def forward(self, source: torch.Tensor):
        mask = source.ne(PAD_ID)
        encoded, _ = self.encoder(self.dropout(self.embedding(source)))
        pooled = (encoded * mask.unsqueeze(-1)).sum(1) / mask.sum(1, keepdim=True).clamp_min(1)
        shared = self.shared(pooled)
        return tuple(head(shared) for head in self.output_heads)


@dataclass(frozen=True)
class FiveHeadTrainingResult:
    model: FiveHeadCBitModel
    source_vocabulary: Vocabulary
    training_losses: tuple[float, ...]
    validation_losses: tuple[float, ...]
    best_epoch: int
    parameter_count: int
    phase_history: tuple[tuple[str, int, float], ...] = ()


@dataclass(frozen=True)
class _SlotRow:
    english: str
    slots: tuple[str, ...]
    split: str


def _batch(rows, indices):
    source_rows = [torch.tensor([BOS_ID, *_encode_bytes(rows[i].english), EOS_ID]) for i in indices]
    source = pad_sequence(source_rows, batch_first=True, padding_value=PAD_ID)
    decoder_inputs, targets = [], []
    for slot in range(5):
        target_rows = [torch.tensor([*_encode_bytes(rows[i].slots[slot]), EOS_ID]) for i in indices]
        decoder_rows = [torch.tensor([BOS_ID, *row[:-1].tolist()]) for row in target_rows]
        targets.append(pad_sequence(target_rows, batch_first=True, padding_value=PAD_ID))
        decoder_inputs.append(pad_sequence(decoder_rows, batch_first=True, padding_value=PAD_ID))
    max_time = max(item.shape[1] for item in decoder_inputs)
    decoder_inputs = [nn.functional.pad(item, (0, max_time - item.shape[1])) for item in decoder_inputs]
    targets = [nn.functional.pad(item, (0, max_time - item.shape[1])) for item in targets]
    return source, tuple(decoder_inputs), tuple(targets)


def _loss(model, rows, order, batch_size, *, optimizer=None):
    training = optimizer is not None
    model.train(training)
    total = 0.0
    count = 0
    with torch.set_grad_enabled(training):
        for start in range(0, len(order), batch_size):
            ids = order[start:start + batch_size]
            source, decoder_inputs, expected = _batch(rows, ids)
            logits = model(source, decoder_inputs)
            slot_losses = [nn.functional.cross_entropy(
                logits[i].reshape(-1, BYTE_VOCAB_SIZE), expected[i].reshape(-1),
                ignore_index=PAD_ID,
            ) for i in range(5)]
            loss = sum(slot_losses) / 5
            if training:
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
                optimizer.step()
            valid = sum(int(target.ne(PAD_ID).sum()) for target in expected)
            total += float(loss.detach()) * valid
            count += valid
    return total / max(count, 1)


def train_five_head(pairs, *, epochs=30, batch_size=128, learning_rate=.001, dropout=.2,
                    weight_decay=.02, patience=4, seed=1729, initial_state_dict=None):
    from eru.neural.translator_contract import parse_translator_output
    rows = []
    for pair in pairs:
        parsed = parse_translator_output(pair.english, pair.target)
        if not parsed.accepted or len(parsed.output.cbits) != 1:
            raise ValueError(f"five-head data requires exactly one valid CBit: {pair.record_id}")
        rows.append(_SlotRow(pair.english, cbit_slot_values(parsed.output.cbits[0]), pair.split))
    train_rows = [row for row in rows if row.split == "train"]
    val_rows = [row for row in rows if row.split == "val"]
    source_vocabulary = Vocabulary.from_texts([row.english for row in train_rows])
    # Cap CPU parallelism to a small, useful number. The previous single-thread
    # setting made full-corpus CPU training unnecessarily slow; very large
    # machine-wide defaults can oversubscribe smaller development machines.
    torch.set_num_threads(min(4, torch.get_num_threads()))
    torch.manual_seed(seed)
    random.seed(seed)
    model = FiveHeadCBitModel(dropout=dropout)
    if initial_state_dict is not None:
        model.load_state_dict(initial_state_dict)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=weight_decay)
    best_state = {key: value.detach().clone() for key, value in model.state_dict().items()}
    best_validation = float("inf")
    best_epoch = 0
    stale = 0
    training_losses, validation_losses = [], []
    for epoch in range(1, epochs + 1):
        order = list(range(len(train_rows)))
        random.shuffle(order)
        training_loss = _loss(model, train_rows, order, batch_size, optimizer=optimizer)
        validation_loss = _loss(model, val_rows, list(range(len(val_rows))), batch_size)
        training_losses.append(training_loss)
        validation_losses.append(validation_loss)
        print(f"Epoch {epoch}/{epochs} train_loss={training_loss:.4f} val_loss={validation_loss:.4f}", flush=True)
        if validation_loss < best_validation:
            best_validation = validation_loss
            best_epoch = epoch
            best_state = {key: value.detach().clone() for key, value in model.state_dict().items()}
            stale = 0
        else:
            stale += 1
            if stale >= patience:
                break
    model.load_state_dict(best_state)
    model.eval()
    return FiveHeadTrainingResult(model, source_vocabulary, tuple(training_losses), tuple(validation_losses), best_epoch, sum(p.numel() for p in model.parameters()))


def train_five_head_curriculum(data1_pairs, data2_pairs, *, epochs=1, batch_size=128,
                               learning_rate=.001, dropout=.2, weight_decay=.02,
                               patience=4, seed=1729, on_phase_complete=None):
    """Train Data 1, Data 2, then replay Data 1 using the same model weights."""
    options = dict(
        epochs=epochs,
        batch_size=batch_size,
        learning_rate=learning_rate,
        dropout=dropout,
        weight_decay=weight_decay,
        patience=patience,
    )
    phases = []
    state = None
    result = None
    for phase_index, (name, pairs) in enumerate((
        ("data1_initial", data1_pairs),
        ("data2_expanded", data2_pairs),
        ("data1_replay", data1_pairs),
    ), start=1):
        print(f"Curriculum phase {phase_index}/3: {name}", flush=True)
        result = train_five_head(
            pairs,
            **options,
            seed=seed + phase_index - 1,
            initial_state_dict=state,
        )
        phase_best_loss = min(result.validation_losses, default=float("inf"))
        phases.append((name, result.best_epoch, phase_best_loss))
        state = {key: value.detach().clone() for key, value in result.model.state_dict().items()}
        if on_phase_complete is not None:
            phase_result = FiveHeadTrainingResult(
                result.model,
                result.source_vocabulary,
                result.training_losses,
                result.validation_losses,
                result.best_epoch,
                result.parameter_count,
                tuple(phases),
            )
            on_phase_complete(name, phase_result)
    assert result is not None
    return FiveHeadTrainingResult(
        result.model,
        result.source_vocabulary,
        result.training_losses,
        result.validation_losses,
        result.best_epoch,
        result.parameter_count,
        tuple(phases),
    )


def save_five_head(result: FiveHeadTrainingResult, path: str | Path):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "task": "english_to_cbit",
        "format_version": 4,
        "architecture": "attentive_copy_byte_gru_five_heads",
        "model_config": {
            "source_vocab_size": BYTE_VOCAB_SIZE,
            "embedding_dim": result.model.embedding_dim,
            "hidden_dim": result.model.hidden_dim,
            "dropout": result.model.dropout_probability,
            "max_output_length": result.model.max_output_length,
        },
        "source_vocabulary": list(result.source_vocabulary.tokens),
        "state_dict": result.model.state_dict(),
        "best_epoch": result.best_epoch,
        "training_losses": list(result.training_losses),
        "validation_losses": list(result.validation_losses),
        "parameter_count": result.parameter_count,
        "training_phases": [
            {"name": name, "best_epoch": epoch, "best_validation_loss": loss}
            for name, epoch, loss in result.phase_history
        ],
    }, target)
    return target
