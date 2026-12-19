"""Compile sourced lexical taxonomy into standalone Eru-native CBit records.

The Open English WordNet index is used only by the compiler. The generated
dataset uses local opaque symbols, Eru CBit relations, and source evidence;
loading it requires no WordNet package or source identifiers.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping
from uuid import uuid4

from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceStance,
    Polarity,
    Quantification,
    Scope,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner

if TYPE_CHECKING:
    from eru.knowledge.lexical_base import OpenEnglishWordNet


NATIVE_DATASET_FORMAT = "eru.native-cbit-knowledge"
NATIVE_DATASET_VERSION = 1
DEFAULT_OUTPUT = Path("data/knowledge/oewn_cbits.json.gz")
LEGACY_NOUN_OUTPUT = Path("data/knowledge/oewn_noun_cbits.json.gz")
_SOURCE_NAME = "Open English WordNet 2025"
_LICENSE = "CC BY 4.0"


def _symbol() -> str:
    """Give dataset-local referents opaque IDs unrelated to source identifiers."""
    return str(uuid4())


def _normalize(value: str) -> str:
    return " ".join(value.replace("_", " ").casefold().split())


def _lemma_label(value: str) -> str:
    return _normalize(value)


POS_NAMES = {"n": "noun", "v": "verb", "a": "adjective", "s": "adjective satellite", "r": "adverb"}

_RELATION_PREDICATES = {
    "hypernym": "IS_A",
    "similar": "SIMILAR_TO",
    "also": "RELATED_TO",
    "entails": "ENTAILS",
    "causes": "CAUSES",
    "mero_part": "HAS_PART",
    "mero_member": "HAS_MEMBER",
    "mero_substance": "HAS_SUBSTANCE",
    "attribute": "HAS_ATTRIBUTE",
    "domain_topic": "DOMAIN_TOPIC",
    "domain_region": "DOMAIN_REGION",
}


def compile_wordnet(source: OpenEnglishWordNet) -> dict[str, object]:
    """Compile all noun, verb, adjective, and adverb senses into native CBits.

    Direct synset relations with clear CBit predicates are represented structurally.
    External identifiers and illustrative metadata are not asserted as facts.
    Glosses remain descriptions on concept records.
    """
    synsets = source.all_synsets()
    by_source_id = {item.synset_id: item for item in synsets}
    concept_rows: list[dict[str, object]] = []
    cbit_rows: list[dict[str, object]] = []
    concept_symbols: dict[str, str] = {}
    sense_symbols: dict[str, str] = {}
    lexical_symbols: dict[str, str] = {}
    sense_rank: Counter[str] = Counter()

    for pos, pos_name in POS_NAMES.items():
        symbol = _symbol()
        concept_symbols[f"part-of-speech:{pos}"] = symbol
        concept_rows.append({
            "symbol": symbol,
            "label": f"{pos_name.upper()} [part of speech]",
            "description": "Part-of-speech marker used in lexical sense CBits.",
        })

    for item in synsets:
        pos_name = POS_NAMES.get(item.part_of_speech, item.part_of_speech)
        members = tuple(dict.fromkeys(
            _normalize(member) for member in item.members if _normalize(member)
        ))
        primary = members[0] if members else "unlabeled"
        sense_rank[(primary, item.part_of_speech)] += 1
        symbol = _symbol()
        sense_symbols[item.synset_id] = symbol
        synonym_text = "; ".join(members) if members else f"unlabeled {pos_name} concept"
        description = f"Synonyms: {synonym_text}."
        if item.definition:
            description += f" Source definition: {item.definition}"
        concept_rows.append({
            "symbol": symbol,
            "label": f"{primary} [{pos_name} sense {sense_rank[(primary, item.part_of_speech)]}]",
            "description": description,
        })

    for item in synsets:
        sense_symbol = sense_symbols[item.synset_id]
        pos_name = POS_NAMES.get(item.part_of_speech, item.part_of_speech)
        pos_symbol = concept_symbols[f"part-of-speech:{item.part_of_speech}"]
        for member in sorted({_normalize(value) for value in item.members if _normalize(value)}):
            lexical_symbol = lexical_symbols.get((member, item.part_of_speech))
            if lexical_symbol is None:
                lexical_symbol = _symbol()
                lexical_symbols[(member, item.part_of_speech)] = lexical_symbol
                concept_rows.append({
                    "symbol": lexical_symbol,
                    "label": f"{member} [lexical form, {pos_name}]",
                    "description": f"Lexical form recorded by {_SOURCE_NAME}.",
                })
            cbit_rows.append({
                "subject": lexical_symbol,
                "predicate": "HAS_SENSE",
                "object": sense_symbol,
                "roles": [{"role": "PART_OF_SPEECH", "symbol": pos_symbol}],
                "polarity": Polarity.POSITIVE.value,
                "scope": Scope.INDIVIDUAL.value,
                "quantification": Quantification.NONE.value,
                "context": "LEXICAL",
                "evidence": {
                    "stance": EvidenceStance.SUPPORTS.value,
                    "source": _SOURCE_NAME,
                    "confidence": 1.0,
                    "content": "Source relation: lexical form is listed as a member of this sense.",
                },
            })

        for relation_name, target_ids in item.relations.items():
            predicate = _RELATION_PREDICATES.get(relation_name)
            if predicate is None:
                continue
            for target_source_id in target_ids:
                target_symbol = sense_symbols.get(target_source_id)
                if target_symbol is None or target_source_id not in by_source_id:
                    continue
                is_taxonomic = relation_name == "hypernym"
                cbit_rows.append({
                    "subject": sense_symbol,
                    "predicate": predicate,
                    "object": target_symbol,
                    "roles": [],
                    "polarity": Polarity.POSITIVE.value,
                    "scope": Scope.KIND.value if is_taxonomic else Scope.INDIVIDUAL.value,
                    "quantification": Quantification.EVERY.value if is_taxonomic else Quantification.NONE.value,
                    "context": "LEXICAL",
                    "evidence": {
                        "stance": EvidenceStance.SUPPORTS.value,
                        "source": _SOURCE_NAME,
                        "confidence": 1.0,
                        "content": f"Source relation: {relation_name} between OEWN synsets.",
                    },
                })

    pos_counts = Counter(item.part_of_speech for item in synsets)
    relation_counts = Counter(
        row["predicate"] for row in cbit_rows if row["predicate"] != "HAS_SENSE"
    )
    return {
        "format": NATIVE_DATASET_FORMAT,
        "version": NATIVE_DATASET_VERSION,
        "metadata": {
            "name": "Open English WordNet lexical knowledge compiled as Eru CBits",
            "source": _SOURCE_NAME,
            "source_release": "2025",
            "license": _LICENSE,
            "attribution": "Open English WordNet, derived from Princeton WordNet; attribution required under CC BY 4.0.",
            "runtime_source_dependency": False,
            "included_relations": ["HAS_SENSE", *_RELATION_PREDICATES.values()],
            "excluded_semantics": [
                "Glosses are descriptions, not executable definitions.",
                "External identifiers and metadata relations are not compiled as facts.",
                "Lexical synset relations are sourced evidence, not independent-world observations.",
                "Ambiguous lexical forms link to multiple separate sense concepts.",
            ],
        },
        "concepts": concept_rows,
        "cbits": cbit_rows,
        "counts": {
            "synsets": len(synsets),
            **{f"{POS_NAMES.get(pos, pos)}_synsets": count for pos, count in pos_counts.items()},
            "lexical_forms": len(lexical_symbols),
            "concepts": len(concept_rows),
            "cbits": len(cbit_rows),
            "has_sense_cbits": sum(row["predicate"] == "HAS_SENSE" for row in cbit_rows),
            "relation_cbits": sum(row["predicate"] != "HAS_SENSE" for row in cbit_rows),
            **{f"{predicate.lower()}_cbits": count for predicate, count in relation_counts.items()},
        },
    }


def compile_noun_taxonomy(source: OpenEnglishWordNet) -> dict[str, object]:
    """Compile noun forms, senses, and direct hypernym links into native CBits.

    Hypernym statements are encoded as positive ``IS_A`` KIND/EVERY CBits.
    A lexical form links to each possible sense using a QUAD ``HAS_SENSE``
    CBit with a ``PART_OF_SPEECH`` role. Definitions stay descriptions and are
    never converted into rules or asserted world facts.
    """
    synsets = source.all_synsets(part_of_speech="n")
    by_source_id = {item.synset_id: item for item in synsets}
    concept_rows: list[dict[str, object]] = []
    cbit_rows: list[dict[str, object]] = []
    concept_symbols: dict[str, str] = {}
    sense_symbols: dict[str, str] = {}
    lexical_symbols: dict[str, str] = {}
    sense_rank: Counter[str] = Counter()

    noun_symbol = _symbol()
    concept_symbols["part-of-speech:noun"] = noun_symbol
    concept_rows.append({
        "symbol": noun_symbol,
        "label": "NOUN [part of speech]",
        "description": "Part-of-speech marker used in lexical sense CBits.",
    })

    for item in synsets:
        # OEWN lists its preferred lemma first. Keep that label so a sense is
        # recognizable (for example, ``dog`` before its less common synonyms).
        members = tuple(dict.fromkeys(
            _normalize(member) for member in item.members if _normalize(member)
        ))
        primary = members[0] if members else "unlabeled"
        sense_rank[primary] += 1
        symbol = _symbol()
        sense_symbols[item.synset_id] = symbol
        synonym_text = "; ".join(members) if members else "unlabeled noun concept"
        description = f"Synonyms: {synonym_text}."
        if item.definition:
            description += f" Source definition: {item.definition}"
        concept_rows.append({
            "symbol": symbol,
            "label": f"{primary} [noun sense {sense_rank[primary]}]",
            "description": description,
        })

    for item in synsets:
        sense_symbol = sense_symbols[item.synset_id]
        for member in sorted({_normalize(value) for value in item.members if _normalize(value)}):
            lexical_symbol = lexical_symbols.get(member)
            if lexical_symbol is None:
                lexical_symbol = _symbol()
                lexical_symbols[member] = lexical_symbol
                concept_rows.append({
                    "symbol": lexical_symbol,
                    "label": f"{member} [lexical form, noun]",
                    "description": f"Lexical form recorded by {_SOURCE_NAME}.",
                })
            cbit_rows.append({
                "subject": lexical_symbol,
                "predicate": "HAS_SENSE",
                "object": sense_symbol,
                "roles": [{"role": "PART_OF_SPEECH", "symbol": noun_symbol}],
                "polarity": Polarity.POSITIVE.value,
                "scope": Scope.INDIVIDUAL.value,
                "quantification": Quantification.NONE.value,
                "context": "LEXICAL",
                "evidence": {
                    "stance": EvidenceStance.SUPPORTS.value,
                    "source": _SOURCE_NAME,
                    "confidence": 1.0,
                    "content": "Source relation: lexical form is listed as a member of this sense.",
                },
            })
        for parent_source_id in item.relations.get("hypernym", ()):
            parent_symbol = sense_symbols.get(parent_source_id)
            if parent_symbol is None or parent_source_id not in by_source_id:
                continue
            cbit_rows.append({
                "subject": sense_symbol,
                "predicate": "IS_A",
                "object": parent_symbol,
                "roles": [],
                "polarity": Polarity.POSITIVE.value,
                "scope": Scope.KIND.value,
                "quantification": Quantification.EVERY.value,
                "context": "LEXICAL",
                "evidence": {
                    "stance": EvidenceStance.SUPPORTS.value,
                    "source": _SOURCE_NAME,
                    "confidence": 1.0,
                    "content": "Source relation: noun hypernym (every member of this category is a member of the parent category).",
                },
            })

    return {
        "format": NATIVE_DATASET_FORMAT,
        "version": NATIVE_DATASET_VERSION,
        "metadata": {
            "name": "Open English WordNet noun taxonomy compiled as Eru CBits",
            "source": _SOURCE_NAME,
            "source_release": "2025",
            "license": _LICENSE,
            "attribution": "Open English WordNet, derived from Princeton WordNet; attribution required under CC BY 4.0.",
            "runtime_source_dependency": False,
            "included_relations": ["HAS_SENSE", "IS_A (direct noun hypernym)"],
            "excluded_semantics": [
                "Glosses are descriptions, not executable definitions.",
                "Other lexical relations and non-noun taxonomy are not compiled in this version.",
                "Ambiguous lexical forms link to multiple separate sense concepts.",
            ],
        },
        "concepts": concept_rows,
        "cbits": cbit_rows,
        "counts": {
            "noun_synsets": len(synsets),
            "lexical_forms": len(lexical_symbols),
            "concepts": len(concept_rows),
            "cbits": len(cbit_rows),
            "hypernym_cbits": sum(row["predicate"] == "IS_A" for row in cbit_rows),
        },
    }


def write_native_dataset(payload: Mapping[str, object], path: str | Path) -> Path:
    """Write a native dataset as compact JSON or gzip-compressed JSON."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    descriptor, temporary = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    os.close(descriptor)
    try:
        if destination.suffix == ".gz":
            with gzip.open(temporary, "wt", encoding="utf-8", compresslevel=9) as stream:
                stream.write(encoded)
                stream.write("\n")
        else:
            Path(temporary).write_text(encoded + "\n", encoding="utf-8")
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return destination


def read_native_dataset(path: str | Path) -> dict[str, Any]:
    """Read and validate the native dataset envelope without WordNet access."""
    source_path = Path(path)
    opener = gzip.open if source_path.suffix == ".gz" else open
    with opener(source_path, "rt", encoding="utf-8") as stream:
        payload = json.load(stream)
    if not isinstance(payload, dict):
        raise TypeError("native CBit dataset must be a JSON object")
    if payload.get("format") != NATIVE_DATASET_FORMAT or payload.get("version") != NATIVE_DATASET_VERSION:
        raise ValueError("unsupported native CBit dataset format or version")
    return payload


def install_native_dataset(
    reasoner: TripleReasoner,
    payload: Mapping[str, object],
) -> dict[str, int]:
    """Install dataset CBits and source evidence into an Eru reasoner.

    Source-local symbols are mapped to ordinary in-memory Eru concept IDs.
    Repeated imports are idempotent for identical dataset evidence.
    """
    if payload.get("format") != NATIVE_DATASET_FORMAT or payload.get("version") != NATIVE_DATASET_VERSION:
        raise ValueError("unsupported native CBit dataset format or version")
    raw_concepts, raw_cbites = payload.get("concepts"), payload.get("cbits")
    if not isinstance(raw_concepts, list) or not isinstance(raw_cbites, list):
        raise TypeError("native dataset concepts and cbits must be lists")
    symbols: dict[str, str] = {}
    for raw in raw_concepts:
        if not isinstance(raw, dict):
            raise TypeError("native dataset concept must be an object")
        symbol, label, description = raw.get("symbol"), raw.get("label"), raw.get("description", "")
        if not isinstance(symbol, str) or not symbol or not isinstance(label, str) or not label.strip():
            raise TypeError("native dataset concept symbol and label are required")
        if not isinstance(description, str):
            raise TypeError("native dataset concept description must be text")
        if symbol in symbols:
            raise ValueError(f"duplicate native dataset symbol: {symbol}")
        concept = reasoner.entity(label)
        if description and concept.description != description:
            concept = reasoner.core.update_concept(concept.id, description=description)
        symbols[symbol] = concept.id

    existing_proposition_ids = {item.id for item in reasoner.core.propositions()}
    evidence_signatures = {
        (item.proposition_id, item.stance, item.source, item.content)
        for item in reasoner.core.evidences()
    }
    proposition_count = 0
    evidence_count = 0
    for raw in raw_cbites:
        if not isinstance(raw, dict):
            raise TypeError("native dataset CBit must be an object")
        subject, predicate, obj = raw.get("subject"), raw.get("predicate"), raw.get("object")
        if not all(isinstance(value, str) and value for value in (subject, predicate, obj)):
            raise TypeError("native CBit subject, predicate, and object are required")
        if subject not in symbols or obj not in symbols:
            raise ValueError("native CBit references an unknown concept symbol")
        raw_roles = raw.get("roles", [])
        if not isinstance(raw_roles, list):
            raise TypeError("native CBit roles must be a list")
        arguments = [Argument("SUBJECT", symbols[subject]), Argument("OBJECT", symbols[obj])]
        for role_entry in raw_roles:
            if not isinstance(role_entry, dict):
                raise TypeError("native CBit role entry must be an object")
            role, role_symbol = role_entry.get("role"), role_entry.get("symbol")
            if not isinstance(role, str) or not role or not isinstance(role_symbol, str) or role_symbol not in symbols:
                raise ValueError("native CBit role must name a known concept symbol")
            arguments.append(Argument(role, symbols[role_symbol]))
        try:
            proposition = reasoner.core.create_proposition(
                predicate,
                tuple(arguments),
                polarity=Polarity(raw.get("polarity", Polarity.POSITIVE.value)),
                scope=Scope(raw.get("scope", Scope.INDIVIDUAL.value)),
                quantification=Quantification(raw.get("quantification", Quantification.NONE.value)),
                context=raw.get("context"),
            )
        except (TypeError, ValueError) as error:
            raise ValueError(f"invalid native CBit: {error}") from error
        if reasoner.core.get_cbit(proposition.id) is None:
            raise ValueError("native record does not have a valid TRIPLE/QUAD/PENTA CBit shape")
        if proposition.id not in existing_proposition_ids:
            proposition_count += 1
            existing_proposition_ids.add(proposition.id)
        raw_evidence = raw.get("evidence")
        if not isinstance(raw_evidence, dict):
            raise TypeError("native CBit evidence must be an object")
        stance = EvidenceStance(raw_evidence.get("stance", EvidenceStance.SUPPORTS.value))
        source = raw_evidence.get("source")
        confidence = raw_evidence.get("confidence")
        content = raw_evidence.get("content")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("native CBit evidence source must not be empty")
        if not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
            raise TypeError("native CBit evidence confidence must be numeric")
        if content is not None and not isinstance(content, str):
            raise TypeError("native CBit evidence content must be text or null")
        signature = (proposition.id, stance, source, content)
        if signature not in evidence_signatures:
            reasoner.add_evidence(
                proposition.id, stance, source, float(confidence), content=content
            )
            evidence_signatures.add(signature)
            evidence_count += 1
    return {"concepts": len(symbols), "cbits": proposition_count, "evidence": evidence_count}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compile the offline Open English WordNet corpus into native Eru CBits"
    )
    from eru.knowledge.lexical_base import DEFAULT_DATABASE, OpenEnglishWordNet

    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    dataset = compile_wordnet(OpenEnglishWordNet(args.database))
    output = write_native_dataset(dataset, args.output)
    print(json.dumps({"output": str(output), **dataset["counts"]}, indent=2))


if __name__ == "__main__":
    main()
