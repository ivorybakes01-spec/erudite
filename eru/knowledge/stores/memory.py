"""
memory.py
---------
Phase 5: a persistent memory/belief layer.

--------------------------------------------------------------------------
WHAT THIS FILE IS NOT
--------------------------------------------------------------------------
It is NOT a third fact-store. Before this file existed, the project
already had TWO independent places facts live: graph.KnowledgeGraph
(world-fact Edges: DIRECT vs INFERRED, with confidence and derivation)
and lexicon.Lexicon (per-concept SemanticRelations: LEARNED/INFERRED/
HYPOTHESIZED origin, with its own evidence). Building a THIRD place that
also stores subject/relation/object facts would be exactly the
duplication the project has avoided everywhere else (SAL reuses
parser.py's seed grammar instead of re-deriving relation meanings;
structure.py reuses sal.learned_grammar instead of re-deriving connector
phrases; Batch 4's composition hypotheses reuse the correlation
machinery generically). So memory.py does not store facts a third time.

--------------------------------------------------------------------------
WHAT THIS FILE ACTUALLY IS
--------------------------------------------------------------------------
A MemoryStore ORCHESTRATES teaching (calling graph.teach() and
lexicon.teach() exactly as before -- no inference logic is duplicated)
and MIRRORS their results into MemoryRecords with:
  - a UNIFIED status vocabulary across both underlying systems
    (DIRECT, INFERRED, HYPOTHESIS, PROVISIONAL, CONTRADICTED, RETRACTED,
    UNKNOWN) -- the graph's "inferred: bool" and the lexicon's "origin"
    string get translated into this one vocabulary for anything querying
    memory, without changing either underlying representation.
  - HISTORY: status transitions are appended, never overwritten.
  - a query API (get/query/explain/related/conflicts/history) that reads
    across BOTH underlying systems as if they were one.

RETRACTED and the automatic HYPOTHESIS<->CONTRADICTED lifecycle ARE new
capabilities added here (they didn't exist in either underlying system
before this file), because genuinely nothing already handled them --
that's the actual value this layer adds, not re-solving what already
worked.

--------------------------------------------------------------------------
PERSISTENCE: A REPLAY LOG, NOT OBJECT SERIALIZATION
--------------------------------------------------------------------------
graph.KnowledgeGraph and lexicon.Lexicon (and everything they in turn
depend on -- CategoryLearner, MorphologyLearner, AffixLearner,
CompositionLearner, GrammarPatternLearner...) have rich internal object
graphs. Serializing all of that directly to JSON and back would mean
either (a) adding to_dict/from_dict to a dozen classes across the
project, a large invasive change explicitly against this iteration's
"don't rewrite existing architecture" instruction, or (b) a shallow dump
that silently loses information. Instead, memory.json stores the
TEACHING LOG -- the sequence of sentences taught, corrections issued,
and retractions made, each in order -- and load() reconstructs state by
REPLAYING that log through the exact same teach()/correct()/retract()
calls a live session would have made. Because every learning step in
this project is deterministic (same input always produces the same
evidence counts and inferences), replaying the log reproduces IDENTICAL
state to the original session, without duplicating any storage format.
This is simpler, and arguably more honest, than a deep object dump: the
log itself doubles as a fully human-readable history of everything the
system was ever told, in the order it was told it.

--------------------------------------------------------------------------
CONFIDENCE IS NOT PROBABILITY (spec section 6, restated here on purpose)
--------------------------------------------------------------------------
A confidence value like 0.85 anywhere in this project -- including
everything reported through memory.py -- means "the accumulated evidence
strongly and repeatedly supports this," not "there is an 85% chance this
is objectively true." No calibration against ground truth has ever been
performed or claimed. This file reuses graph.py's and lexicon.py's
EXISTING confidence numbers rather than inventing a new scale.
"""

from __future__ import annotations
from dataclasses import dataclass, field
import json
from eru.language.parser import Triple, parse

STATUS_DIRECT = "DIRECT"
STATUS_INFERRED = "INFERRED"
STATUS_HYPOTHESIS = "HYPOTHESIS"
STATUS_PROVISIONAL = "PROVISIONAL"
STATUS_CONTRADICTED = "CONTRADICTED"
STATUS_RETRACTED = "RETRACTED"
STATUS_UNKNOWN = "UNKNOWN"

SCHEMA_VERSION = 1


@dataclass
class Provenance:
    source: str                              # "teacher" | "inference" | "composition_learner" | ...
    evidence_type: str                        # "direct_statement" | "derivation" | "shape_correlation" | ...
    premises: list = field(default_factory=list)     # list[(subject, relation, obj)], for INFERRED
    raw_evidence: list = field(default_factory=list)  # raw sentences / evidence description strings

    def explain(self) -> str:
        lines = [f"source: {self.source}", f"evidence type: {self.evidence_type}"]
        if self.premises:
            lines.append("premises:")
            for p in self.premises:
                lines.append(f"    {p[0]} -> {p[1]} -> {p[2]}")
        if self.raw_evidence:
            lines.append("evidence:")
            for e in self.raw_evidence[:5]:
                lines.append(f'    "{e}"')
            if len(self.raw_evidence) > 5:
                lines.append(f"    ... and {len(self.raw_evidence) - 5} more")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {"source": self.source, "evidence_type": self.evidence_type,
                "premises": [list(p) for p in self.premises], "raw_evidence": list(self.raw_evidence)}

    @staticmethod
    def from_dict(d: dict) -> "Provenance":
        return Provenance(source=d["source"], evidence_type=d["evidence_type"],
                           premises=[tuple(p) for p in d.get("premises", [])],
                           raw_evidence=list(d.get("raw_evidence", [])))


@dataclass
class HistoryEntry:
    status: str            # the status this record HAD before the change (or the initial status)
    tick: int                # a deterministic logical clock, NOT wall time -- see MemoryStore._tick
    note: str = ""

    def to_dict(self) -> dict:
        return {"status": self.status, "tick": self.tick, "note": self.note}

    @staticmethod
    def from_dict(d: dict) -> "HistoryEntry":
        return HistoryEntry(status=d["status"], tick=d["tick"], note=d.get("note", ""))


@dataclass
class MemoryRecord:
    subject: str
    relation: str
    obj: str
    status: str
    confidence: float
    provenance: Provenance
    history: list = field(default_factory=list)   # list[HistoryEntry]
    fourth_component: str | None = None
    fourth_role: str | None = None
    modifier: str | None = None

    @property
    def key(self) -> tuple:
        if self.fourth_component is None and self.modifier is None:
            return (self.subject, self.relation, self.obj)
        return (
            self.subject,
            self.relation,
            self.obj,
            self.fourth_role or "PREDICATE_DEPENDENT",
            self.fourth_component or "",
            self.modifier or "",
        )

    @property
    def cbit_size(self) -> str:
        if self.fourth_component is not None and self.modifier is not None:
            return "PENTA"
        if self.fourth_component is not None or self.modifier is not None:
            return "QUAD"
        return "TRIPLE"

    def set_status(self, new_status: str, tick: int, note: str = "") -> None:
        """Status changes are LOGGED, not just overwritten -- the OLD
        status (with the tick it held until) is appended to history
        before the new one takes effect. Nothing is ever deleted."""
        if new_status == self.status:
            return
        self.history.append(HistoryEntry(status=self.status, tick=tick, note=note))
        self.status = new_status

    def explain(self) -> str:
        statement = repr(
            Triple(
                self.subject,
                self.relation,
                self.obj,
                self.fourth_component,
                self.fourth_role,
                self.modifier,
            )
        )
        lines = [
            statement,
            f"  Status: {self.status}",
            f"  Confidence: {self.confidence:.2f}  "
            f"(NOTE: strength of evidence, not a calibrated probability)",
            "  Provenance:",
            "    " + self.provenance.explain().replace("\n", "\n    "),
        ]
        if self.history:
            lines.append("  History:")
            for h in self.history:
                lines.append(f"    [tick {h.tick}] was {h.status}" + (f" -- {h.note}" if h.note else ""))
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {
            "subject": self.subject, "relation": self.relation, "obj": self.obj,
            "status": self.status, "confidence": self.confidence,
            "provenance": self.provenance.to_dict(),
            "history": [h.to_dict() for h in self.history],
            "fourth_component": self.fourth_component,
            "fourth_role": self.fourth_role,
            "modifier": self.modifier,
        }

    @staticmethod
    def from_dict(d: dict) -> "MemoryRecord":
        return MemoryRecord(
            subject=d["subject"], relation=d["relation"], obj=d["obj"],
            status=d["status"], confidence=d["confidence"],
            provenance=Provenance.from_dict(d["provenance"]),
            history=[HistoryEntry.from_dict(h) for h in d.get("history", [])],
            fourth_component=d.get("fourth_component"),
            fourth_role=d.get("fourth_role"),
            modifier=d.get("modifier"),
        )


class MemoryStore:
    """Orchestrates teaching across graph.py and lexicon.py -- calling
    their EXISTING teach() methods, never reimplementing inference or
    hypothesis logic -- and mirrors the results into MemoryRecords with
    a unified status vocabulary, history, and a query API. See the
    module docstring for the full architectural rationale."""

    def __init__(self, graph, lexicon, structural_learner=None) -> None:
        self.graph = graph
        self.lexicon = lexicon
        self.structural_learner = structural_learner
        self._records: dict[tuple, MemoryRecord] = {}
        self._tick = 0
        self._log: list = []   # replay log -- see "PERSISTENCE" in the module docstring

    def _next_tick(self) -> int:
        self._tick += 1
        return self._tick

    # ------------------------------------------------------------- teach
    def teach(self, sentence: str) -> list:
        """Teach a sentence through the EXISTING pipelines, then sync
        their results into memory records. Logged for replay (save/load)."""
        self._log.append({"op": "teach", "sentence": sentence})
        return self._teach_no_log(sentence)

    def teach_triple(self, triple: Triple, evidence: str) -> list:
        """Record explicit semantic evidence through the graph and replay log."""
        triple = self.graph.teach_triple(triple, evidence)
        self._log.append({
            "op": "teach_triple",
            "subject": triple.subject,
            "relation": triple.relation,
            "obj": triple.obj,
            "fourth_component": triple.fourth_component,
            "fourth_role": triple.fourth_role,
            "modifier": triple.modifier,
            "evidence": evidence,
        })
        return self._sync()

    def _teach_no_log(self, sentence: str) -> list:
        self.graph.teach(sentence)
        parsed = parse(sentence)
        if self.structural_learner is not None and (
            parsed is None or parsed.component_count == 3
        ):
            self.lexicon.teach(sentence, self.structural_learner)
        return self._sync(sentence)

    def _sync(self, sentence: str = None) -> list:
        """Mirror the CURRENT state of graph.py and lexicon.py into
        memory records. Idempotent -- safe to call repeatedly. If
        `sentence` is given, newly-reaffirmed DIRECT facts are also
        checked against any standing HYPOTHESIS for the same
        subject+relation (spec section 8's automatic correction path)."""
        touched = []
        for edge in self.graph.all_edges():
            rec = self._sync_graph_edge(edge)
            touched.append(rec)
            if sentence and not edge.inferred:
                self._check_contradicts_hypothesis(rec, sentence)
        for concept in self.lexicon.all_concepts():
            for rel in concept.relations.values():
                rec = self._sync_lexicon_relation(concept.name, rel)
                touched.append(rec)
                if sentence and rel.origin == "LEARNED":
                    self._check_contradicts_hypothesis(rec, sentence)
        return touched

    def _upsert(
        self,
        subject: str,
        relation: str,
        obj: str,
        status: str,
        confidence: float,
        provenance: "Provenance",
        *,
        fourth_component: str | None = None,
        fourth_role: str | None = None,
        modifier: str | None = None,
    ) -> "MemoryRecord":
        key = (
            (subject, relation, obj)
            if fourth_component is None and modifier is None
            else (
                subject,
                relation,
                obj,
                fourth_role or "PREDICATE_DEPENDENT",
                fourth_component or "",
                modifier or "",
            )
        )
        record = self._records.get(key)
        if record is None:
            record = MemoryRecord(subject=subject, relation=relation, obj=obj,
                                   status=status, confidence=confidence, provenance=provenance,
                                   fourth_component=fourth_component,
                                   fourth_role=fourth_role, modifier=modifier)
            self._records[key] = record
            return record
        if record.status == STATUS_RETRACTED:
            return record   # a retraction is a deliberate act -- a routine sync never un-retracts it
        if record.status != status and record.status != STATUS_CONTRADICTED:
            record.set_status(status, self._next_tick(), note="synced from underlying store")
        record.confidence = confidence
        for e in provenance.raw_evidence:
            normalized = e.removeprefix("(inferred) ")
            if not any(existing.removeprefix("(inferred) ") == normalized for existing in record.provenance.raw_evidence):
                record.provenance.raw_evidence.append(e)
        if provenance.premises:
            record.provenance.premises = provenance.premises
        return record

    def _sync_graph_edge(self, edge) -> "MemoryRecord":
        if edge.inferred:
            prov = Provenance(source="inference", evidence_type="derivation",
                               premises=list(edge.premises), raw_evidence=[edge.derivation])
            return self._upsert(
                edge.subject,
                edge.relation,
                edge.obj,
                STATUS_INFERRED,
                edge.confidence,
                prov,
                fourth_component=edge.fourth_component,
                fourth_role=edge.fourth_role,
                modifier=edge.modifier,
            )
        prov = Provenance(source="teacher", evidence_type="direct_statement", raw_evidence=list(edge.evidence))
        return self._upsert(
            edge.subject,
            edge.relation,
            edge.obj,
            STATUS_DIRECT,
            edge.confidence,
            prov,
            fourth_component=edge.fourth_component,
            fourth_role=edge.fourth_role,
            modifier=edge.modifier,
        )

    def _sync_lexicon_relation(self, concept_name: str, rel) -> "MemoryRecord":
        if rel.origin == "INFERRED":
            status, source = STATUS_INFERRED, "inference"
        elif rel.origin == "HYPOTHESIZED":
            status, source = STATUS_HYPOTHESIS, "composition_learner"
        else:
            status, source = STATUS_DIRECT, "teacher"
        if rel.status() == "CONTRADICTED":
            status = STATUS_CONTRADICTED
        prov = Provenance(source=source, evidence_type="lexicon_relation", raw_evidence=list(rel.evidence))
        return self._upsert(concept_name, rel.relation, rel.target, status, rel.strength(), prov)

    def _check_contradicts_hypothesis(self, new_direct_record: "MemoryRecord", sentence: str) -> None:
        """If this newly (re)affirmed DIRECT fact's subject+relation
        already has a HYPOTHESIS-status record pointing to a DIFFERENT
        object, real evidence has now disagreed with the guess. Mark it
        CONTRADICTED, preserving its full history -- spec section 8's
        automatic correction path, triggered by ordinary teaching."""
        for rec in list(self._records.values()):
            if (rec.subject == new_direct_record.subject and rec.relation == new_direct_record.relation
                    and rec.obj != new_direct_record.obj and rec.status == STATUS_HYPOTHESIS):
                rec.set_status(STATUS_CONTRADICTED, self._next_tick(),
                                note=f'contradicted by teacher: "{sentence}"')

    # -------------------------------------------------------- hypothesize
    def hypothesize(self, raw_word: str) -> list:
        """Wrap lexicon.hypothesize_full() as HYPOTHESIS memory records.
        Explicitly does NOT write anything into lexicon/graph as fact --
        "a hypothesis is not knowledge" (spec section 2). Read-only with
        respect to the underlying systems; only memory's OWN records are
        created/updated here, which is why this is safe to call
        repeatedly without inflating any evidence count that matters."""
        from eru.language.concepts import normalize_phrase
        subject_symbol = normalize_phrase(raw_word) or raw_word.upper()
        result = self.lexicon.hypothesize_full(raw_word)
        touched = []
        touched_keys = set()
        for corr in result["correlations"]:
            key = (subject_symbol, corr.relation, corr.target)
            existing = self._records.get(key)
            if existing is not None and existing.status in (STATUS_DIRECT, STATUS_RETRACTED):
                continue   # never let a hypothesis shadow real knowledge or a deliberate retraction
            note = (f"{corr.shape_feature} correlates with {corr.relation} -> {corr.target} "
                    f"(supporting={corr.supporting}, contradicting={corr.contradicting})")
            if existing is None:
                prov = Provenance(source="composition_learner", evidence_type="shape_correlation",
                                   raw_evidence=[note])
                rec = MemoryRecord(subject=subject_symbol, relation=corr.relation, obj=corr.target,
                                    status=STATUS_HYPOTHESIS, confidence=corr.strength(), provenance=prov)
                self._records[key] = rec
            else:
                rec = existing
                rec.confidence = corr.strength()
                if note not in rec.provenance.raw_evidence:
                    rec.provenance.raw_evidence.append(note)
            if key not in touched_keys:
                touched.append(rec)
                touched_keys.add(key)
        if result["affix"]:
            position, affix, base = result["affix"]
            note = f'decomposes as {base} + "{affix}" ({position})'
            key = (subject_symbol, "DERIVED_FROM", base.upper())
            if key not in self._records:
                prov = Provenance(source="morphology_affix", evidence_type="decomposition", raw_evidence=[note])
                rec = MemoryRecord(subject=subject_symbol, relation="DERIVED_FROM", obj=base.upper(),
                                    status=STATUS_HYPOTHESIS, confidence=0.5, provenance=prov)
                self._records[key] = rec
                touched.append(rec)
        if result["compound"]:
            modifier, head, head_symbol = result["compound"]
            key = (subject_symbol, "IS_A", head_symbol)
            if key not in self._records:
                note = f"compound: {modifier} + {head}, right-headed -> IS_A {head_symbol}"
                prov = Provenance(source="composition_learner", evidence_type="compound_split", raw_evidence=[note])
                rec = MemoryRecord(subject=subject_symbol, relation="IS_A", obj=head_symbol,
                                    status=STATUS_HYPOTHESIS, confidence=0.5, provenance=prov)
                self._records[key] = rec
                touched.append(rec)
        return touched

    # ------------------------------------------------------- correction
    def correct_hypothesis(self, raw_word: str, wrong_relation: str, wrong_target: str) -> list:
        """Explicit teacher correction, independent of normal teaching --
        for rejecting a standing hypothesis without necessarily supplying
        the right answer in the same breath. Reuses lexicon.py's OWN
        correction machinery (built last iteration) so the underlying
        composition correlations are also weakened, not just this one
        memory record."""
        from eru.language.concepts import normalize_phrase
        subject_symbol = normalize_phrase(raw_word) or raw_word.upper()
        key = (subject_symbol, wrong_relation, wrong_target)
        touched = []
        rec = self._records.get(key)
        if rec is not None and rec.status != STATUS_RETRACTED:
            rec.set_status(STATUS_CONTRADICTED, self._next_tick(), note="explicit teacher correction")
            touched.append(rec)
        self.lexicon.correct_hypothesis(raw_word, wrong_relation, wrong_target)
        self._log.append({"op": "correct", "word": raw_word, "relation": wrong_relation, "target": wrong_target})
        return touched

    def retract(
        self,
        subject: str,
        relation: str,
        obj: str,
        note: str = "",
        *,
        fourth_component: str | None = None,
        fourth_role: str | None = None,
        modifier: str | None = None,
    ) -> "MemoryRecord | None":
        """Explicitly withdraw a previously accepted claim. History is
        kept -- this is a status change, not a deletion. A retracted
        record stays out of normal query results but remains fully
        inspectable via history()."""
        key = (
            (subject.upper(), relation.upper(), obj.upper())
            if fourth_component is None and modifier is None
            else (
                subject.upper(),
                relation.upper(),
                obj.upper(),
                fourth_role or "PREDICATE_DEPENDENT",
                fourth_component or "",
                modifier or "",
            )
        )
        rec = self._records.get(key)
        if rec is None:
            return None
        rec.set_status(STATUS_RETRACTED, self._next_tick(), note=note or "retracted by teacher")
        self._log.append({
            "op": "retract",
            "subject": subject,
            "relation": relation,
            "obj": obj,
            "fourth_component": fourth_component,
            "fourth_role": fourth_role,
            "modifier": modifier,
            "note": note,
        })
        return rec

    # --------------------------------------------------------- retrieval
    def get(self, concept: str) -> list:
        concept = concept.upper()
        return [
            record
            for record in self._records.values()
            if concept
            in {
                record.subject,
                record.obj,
                record.fourth_component,
                record.modifier,
            }
        ]

    def query(
        self,
        subject: str = None,
        relation: str = None,
        obj: str = None,
        *,
        fourth_component: str | None = None,
        fourth_role: str | None = None,
        modifier: str | None = None,
    ) -> list:
        results = []
        for r in self._records.values():
            if subject is not None and r.subject != subject.upper():
                continue
            if relation is not None and r.relation != relation.upper():
                continue
            if obj is not None and r.obj != obj.upper():
                continue
            if fourth_component is not None and r.fourth_component != fourth_component.upper():
                continue
            if fourth_role is not None and r.fourth_role != fourth_role.upper():
                continue
            if modifier is not None and r.modifier != modifier.upper():
                continue
            results.append(r)
        return results

    def explain(self, subject: str, relation: str, obj: str) -> str:
        key = (subject.upper(), relation.upper(), obj.upper())
        rec = self._records.get(key)
        if rec is None:
            return f"No memory of {subject.upper()} -> {relation.upper()} -> {obj.upper()}."
        return rec.explain()

    def related(self, concept: str) -> list:
        return self.get(concept)

    def conflicts(self, concept: str = None) -> list:
        """Groups of records sharing (subject, relation) but pointing to
        DIFFERENT objects, among CURRENT (non-retracted) records --
        spec section 7's "must support multiple competing claims...
        without silently deleting one." A record merely being
        CONTRADICTED doesn't disqualify it from appearing here; that's
        exactly the point -- the conflict itself should stay visible."""
        groups: dict[tuple, list] = {}
        for r in self._records.values():
            if r.status == STATUS_RETRACTED:
                continue
            if concept is not None and concept.upper() not in (r.subject, r.obj):
                continue
            groups.setdefault((r.subject, r.relation), []).append(r)
        return [recs for recs in groups.values() if len({r.obj for r in recs}) > 1]

    def history(self, subject: str, relation: str = None, obj: str = None) -> list:
        if relation is not None and obj is not None:
            key = (subject.upper(), relation.upper(), obj.upper())
            rec = self._records.get(key)
            return [rec] if rec else []
        return self.get(subject)

    def unknown_concepts(self) -> set:
        """Concepts mentioned in taught sentences with no DIRECT
        knowledge of their own (they only ever appear as an object, or
        only carry HYPOTHESIS-status guesses)."""
        subjects_with_direct = {r.subject for r in self._records.values() if r.status == STATUS_DIRECT}
        all_mentioned = {r.subject for r in self._records.values()} | {r.obj for r in self._records.values()}
        return all_mentioned - subjects_with_direct

    def uncertain_claims(self) -> list:
        return [r for r in self._records.values() if r.status in (STATUS_HYPOTHESIS, STATUS_PROVISIONAL)]

    def weak_hypotheses(self, max_confidence: float = 0.6) -> list:
        return [r for r in self._records.values()
                if r.status == STATUS_HYPOTHESIS and r.confidence <= max_confidence]

    def interpret(self, sentence: str) -> dict:
        """Read-only: what does memory know about this sentence's
        subject, WITHOUT teaching anything (spec section 17/18) --
        distinguishes "I understand the grammar" from "I have memory of
        this." Never writes evidence anywhere."""
        from eru.language.parser import parse as seed_parse
        result = {"sentence": sentence, "grammar_ok": False, "subject": None,
                   "known": [], "hypotheses": []}
        triple = seed_parse(sentence)
        if triple is None and self.structural_learner is not None:
            interp = self.structural_learner.interpret(sentence)
            if interp.triples:
                from eru.language.structural_learner import to_parser_triple
                triple = to_parser_triple(interp.triples[0])
        if triple is None:
            return result
        result["grammar_ok"] = True
        result["subject"] = triple.subject
        result["known"] = self.get(triple.subject)
        if not any(r.status == STATUS_DIRECT for r in result["known"]):
            from eru.language.lexicon import _raw_subject_phrase
            raw = _raw_subject_phrase(sentence) or triple.subject.lower()
            result["hypotheses"] = self.hypothesize(raw)
        return result

    # ------------------------------------------------------- persistence
    def dump_full(self) -> str:
        if not self._records:
            return "(no memory records yet)"
        return "\n\n".join(r.explain() for r in sorted(self._records.values(), key=lambda r: r.key))

    def save(self, path: str) -> None:
        data = {"schema_version": SCHEMA_VERSION, "tick": self._tick, "log": self._log}
        with open(path, "w") as f:
            json.dump(data, f, indent=2)

    @staticmethod
    def load(path: str, graph, lexicon, structural_learner=None) -> "MemoryStore":
        """Reconstructs state by REPLAYING the saved log through fresh
        graph/lexicon/structural_learner instances (passed in by the
        caller) -- see the module docstring's "PERSISTENCE" section for
        why this is the chosen design instead of direct object
        serialization."""
        with open(path) as f:
            data = json.load(f)
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ValueError(f"memory.json schema version {data.get('schema_version')} "
                              f"is not compatible with this code's version {SCHEMA_VERSION}")
        store = MemoryStore(graph, lexicon, structural_learner)
        for entry in data["log"]:
            if entry["op"] == "teach":
                store.teach(entry["sentence"])
            elif entry["op"] == "teach_triple":
                store.teach_triple(
                    Triple(
                        entry["subject"],
                        entry["relation"],
                        entry["obj"],
                        entry.get("fourth_component"),
                        entry.get("fourth_role"),
                        entry.get("modifier"),
                    ),
                    entry["evidence"],
                )
            elif entry["op"] == "correct":
                store.correct_hypothesis(entry["word"], entry["relation"], entry["target"])
            elif entry["op"] == "retract":
                store.retract(
                    entry["subject"],
                    entry["relation"],
                    entry["obj"],
                    entry.get("note", ""),
                    fourth_component=entry.get("fourth_component"),
                    fourth_role=entry.get("fourth_role"),
                    modifier=entry.get("modifier"),
                )
        return store
