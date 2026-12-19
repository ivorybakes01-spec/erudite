"""
graph.py
--------
Layer 2 storage + inference: the actual knowledge graph.

An Edge is either:
  - DIRECT: created straight from taught sentences ("evidence" = the raw
    sentences that produced it). It may be a TRIPLE, QUAD, or PENTA. Confidence
    grows (up to a cap) as more independent evidence accumulates.
  - INFERRED: derived from other edges via a rule (modal implication or
    IS_A inheritance). These rules operate on TRIPLEs only; extended CBits are
    retained as one event and are never projected into binary inferences.
    Confidence is discounted from the source edge(s).
    Every inferred edge stores a human-readable `derivation` explaining
    exactly which rule and which source edge(s) produced it.

This file deliberately does NOT try to solve general-purpose reasoning.
It implements exactly the two inference mechanisms described in
relations.py (modal implication ladder, IS_A inheritance) plus IS_A
transitivity, and stops there. Adding a new inference rule later means
writing a new `infer_*` method -- the Edge/evidence bookkeeping is shared.
"""

from __future__ import annotations
from dataclasses import dataclass, field

from eru.language.parser import Triple, parse
from eru.knowledge.graph.relations import implied_relations, is_inheritable, IMPLICATION_CONFIDENCE_DECAY

DIRECT_EVIDENCE_CONFIDENCE = 0.7   # confidence granted by a single taught sentence
CONFIDENCE_CAP = 0.99
INHERITANCE_DECAY = 0.8            # discount per IS_A-inheritance hop


@dataclass
class Edge:
    subject: str
    relation: str
    obj: str
    confidence: float = 0.0
    evidence: list[str] = field(default_factory=list)      # raw taught sentences (DIRECT edges)
    inferred: bool = False
    derivation: str | None = None                            # human-readable, for INFERRED edges
    premises: list[tuple[str, str, str]] = field(default_factory=list)
    # ^ structured (subject, relation, obj) triples this edge was derived
    # from, for INFERRED edges -- added for Phase 5 (memory.py) so
    # provenance can be inspected/traversed programmatically, not just
    # read as a human-readable string. Populated at the exact point
    # infer() already has this information; no new inference logic.
    fourth_component: str | None = None
    fourth_role: str | None = None
    modifier: str | None = None

    @property
    def key(self) -> tuple[str, ...]:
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
    def size(self) -> str:
        if self.fourth_component is not None and self.modifier is not None:
            return "PENTA"
        if self.fourth_component is not None or self.modifier is not None:
            return "QUAD"
        return "TRIPLE"

    def explain(self) -> str:
        triple = Triple(
            self.subject,
            self.relation,
            self.obj,
            self.fourth_component,
            self.fourth_role,
            self.modifier,
        )
        lines = [repr(triple)]
        if self.inferred:
            lines.append(f"  [INFERRED] {self.derivation}")
        else:
            lines.append("  [DIRECT] Evidence:")
            for e in self.evidence:
                lines.append(f"    - \"{e}\"")
        lines.append(f"  Confidence: {self.confidence:.2f}")
        return "\n".join(lines)


class KnowledgeGraph:
    def __init__(self) -> None:
        # direct (taught) edges only
        self._direct: dict[tuple[str, ...], Edge] = {}
        # inferred edges, rebuilt each time infer() runs
        self._inferred: dict[tuple[str, str, str], Edge] = {}

    # ---------------------------------------------------------------- teach
    def teach(self, sentence: str) -> Triple | None:
        """
        Parse a sentence and add it as evidence for a DIRECT edge.
        Returns the Triple if parsing succeeded, else None (and the
        sentence is simply not learned -- an explicit, visible failure).
        Automatically re-runs inference so inferred edges stay current.
        """
        triple = parse(sentence)
        if triple is None:
            return None
        return self.teach_triple(triple, sentence)

    def teach_triple(self, triple: Triple, evidence: str) -> Triple:
        """Record an explicitly supplied semantic triple with provenance.

        This is useful for relations the seed sentence parser cannot
        express, such as a registered incompatibility constraint.
        """
        if not evidence.strip():
            raise ValueError("explicit triple evidence must not be empty")
        triple = Triple(
            triple.subject.upper(),
            triple.relation.upper(),
            triple.obj.upper(),
            None if triple.fourth_component is None else triple.fourth_component.upper(),
            triple.fourth_role,
            None if triple.modifier is None else triple.modifier.upper(),
        )
        key = (
            triple.subject,
            triple.relation,
            triple.obj,
            *(
                ()
                if triple.component_count == 3
                else (
                    triple.fourth_role or "PREDICATE_DEPENDENT",
                    triple.fourth_component or "",
                    triple.modifier or "",
                )
            ),
        )
        if key in self._direct:
            edge = self._direct[key]
            if evidence not in edge.evidence:
                edge.evidence.append(evidence)
                edge.confidence = min(CONFIDENCE_CAP, edge.confidence + 0.15)
        else:
            self._direct[key] = Edge(
                subject=triple.subject,
                relation=triple.relation,
                obj=triple.obj,
                confidence=DIRECT_EVIDENCE_CONFIDENCE,
                evidence=[evidence],
                fourth_component=triple.fourth_component,
                fourth_role=triple.fourth_role,
                modifier=triple.modifier,
            )
        self.infer()
        return triple

    # -------------------------------------------------------------- infer
    def infer(self) -> None:
        """Recompute all inferred edges from scratch based on current
        direct edges. Simple and correct beats incremental-and-clever for
        a prototype at this scale."""
        inferred: dict[tuple[str, str, str], Edge] = {}

        # --- Rule 1: modal implication ladder (same subject/object) -----
        for edge in self._direct.values():
            if edge.size != "TRIPLE":
                continue
            for implied_rel in implied_relations(edge.relation):
                key = (edge.subject, implied_rel, edge.obj)
                if key in self._direct:
                    continue  # don't shadow directly-taught knowledge
                new_conf = round(edge.confidence * IMPLICATION_CONFIDENCE_DECAY, 3)
                derivation = (
                    f"modal implication: {edge.relation} implies {implied_rel} "
                    f"(from directly-taught {edge.subject} --{edge.relation}--> {edge.obj})"
                )
                self._merge_inferred(inferred, key, new_conf, derivation,
                                      premises=[(edge.subject, edge.relation, edge.obj)])

        # --- Rule 2: IS_A transitivity ----------------------------------
        # DOG IS_A ANIMAL, ANIMAL IS_A LIVING_THING => DOG IS_A LIVING_THING
        is_a_edges = [
            e for e in self._direct.values()
            if e.relation == "IS_A" and e.size == "TRIPLE"
        ]
        changed = True
        # start from direct IS_A edges and repeatedly extend chains
        frontier = {(e.subject, e.obj): e.confidence for e in is_a_edges}
        all_is_a: dict[tuple[str, str], tuple[float, list[str]]] = {
            (e.subject, e.obj): (e.confidence, [f"{e.subject} IS_A {e.obj}"]) for e in is_a_edges
        }
        for _ in range(5):  # bounded depth, small toy graphs only
            new_pairs = {}
            for (a, b), (conf_ab, path_ab) in list(all_is_a.items()):
                for e in is_a_edges:
                    if e.subject == b and e.obj != a:
                        c = (a, e.obj)
                        if c in all_is_a:
                            continue
                        new_conf = round(conf_ab * e.confidence, 3)
                        new_path = path_ab + [f"{e.subject} IS_A {e.obj}"]
                        new_pairs[c] = (new_conf, new_path)
            if not new_pairs:
                break
            all_is_a.update(new_pairs)
        for (a, b), (conf, path) in all_is_a.items():
            key = (a, "IS_A", b)
            if key in self._direct:
                continue
            if len(path) <= 1:
                continue  # not actually a transitive (multi-hop) inference
            derivation = "IS_A transitivity via: " + " -> ".join(path)
            path_premises = [(path[i].split(" IS_A ")[0], "IS_A", path[i].split(" IS_A ")[1])
                              for i in range(len(path))]
            self._merge_inferred(inferred, key, conf, derivation, premises=path_premises)

        # --- Rule 3: property inheritance down IS_A ----------------------
        # X IS_A Y, Y <inheritable-relation> Z  =>  X <relation> Z
        is_a_pairs = {(e.subject, e.obj): e.confidence for e in is_a_edges}
        is_a_pairs.update({k: v[0] for k, v in all_is_a.items()})
        for (sub, parent), is_a_conf in is_a_pairs.items():
            for edge in self._direct.values():
                if (
                    edge.subject != parent
                    or edge.size != "TRIPLE"
                    or not is_inheritable(edge.relation)
                ):
                    continue
                key = (sub, edge.relation, edge.obj)
                if key in self._direct:
                    continue
                new_conf = round(is_a_conf * edge.confidence * INHERITANCE_DECAY, 3)
                derivation = (
                    f"inheritance: {sub} IS_A {parent}, and {parent} "
                    f"--{edge.relation}--> {edge.obj}, so {sub} inherits it"
                )
                self._merge_inferred(inferred, key, new_conf, derivation,
                                      premises=[(sub, "IS_A", parent), (parent, edge.relation, edge.obj)])

        self._inferred = inferred

    @staticmethod
    def _merge_inferred(store: dict, key: tuple, conf: float, derivation: str,
                         premises: list[tuple[str, str, str]] = ()) -> None:
        existing = store.get(key)
        if existing is None or conf > existing.confidence:
            store[key] = Edge(
                subject=key[0], relation=key[1], obj=key[2],
                confidence=conf, inferred=True, derivation=derivation,
                premises=list(premises),
            )

    # --------------------------------------------------------------- query
    def query(self, subject: str, relation: str, obj: str) -> Edge | None:
        """Look up a specific claim. Checks direct edges first (ground
        truth), then inferred edges. Returns None if there's no support
        at all -- explicit absence of knowledge, not a guess."""
        key = (subject, relation, obj)
        if key in self._direct:
            return self._direct[key]
        if key in self._inferred:
            return self._inferred[key]
        return None

    def query_cbit(
        self,
        subject: str,
        relation: str,
        obj: str,
        *,
        fourth_component: str | None = None,
        fourth_role: str | None = None,
        modifier: str | None = None,
    ) -> Edge | None:
        """Look up one exact role-preserving CBit; it is never inferred."""
        key = (subject.upper(), relation.upper(), obj.upper())
        if fourth_component is not None or modifier is not None:
            key += (
                fourth_role or "PREDICATE_DEPENDENT",
                "" if fourth_component is None else fourth_component.upper(),
                "" if modifier is None else modifier.upper(),
            )
        return self._direct.get(key)

    def all_edges(self) -> list[Edge]:
        return list(self._direct.values()) + list(self._inferred.values())

    def known_concepts(self) -> set[str]:
        """Every subject/object symbol that has appeared in ANY taught
        sentence so far. Used to distinguish 'this sentence is
        grammatically well-formed' from 'this sentence is about things
        I actually have some independent evidence for' -- the parser
        alone can't tell those apart, since it has no vocabulary."""
        seen = set()
        for edge in self._direct.values():
            seen.add(edge.subject)
            seen.add(edge.obj)
            if edge.fourth_component is not None:
                seen.add(edge.fourth_component)
            if edge.modifier is not None:
                seen.add(edge.modifier)
        return seen

    def dump(self) -> str:
        lines = ["=== DIRECT (taught) edges ==="]
        for e in sorted(self._direct.values(), key=lambda e: e.key):
            lines.append(e.explain())
        lines.append("\n=== INFERRED edges ===")
        for e in sorted(self._inferred.values(), key=lambda e: e.key):
            lines.append(e.explain())
        return "\n".join(lines)
