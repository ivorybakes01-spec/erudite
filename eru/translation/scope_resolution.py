"""Conservative enumeration of validated MRS quantifier-scope trees."""
from __future__ import annotations
from itertools import combinations
from typing import Any, Mapping

DEFAULT_MAX_SCOPE_READINGS = 64
_METHOD = "BOUNDED_MRS_QUANTIFIER_SCOPE_TREE_V2"


def _is_quantifier(ep: Any) -> bool:
    method = getattr(ep, "is_quantifier", None)
    if callable(method):
        try:
            if method():
                return True
        except Exception:
            pass
    args = getattr(ep, "args", {}) or {}
    return (
        str(getattr(ep, "predicate", "")).lower().endswith("_q")
        and isinstance(args.get("ARG0"), str)
        and isinstance(args.get("RSTR"), str)
        and isinstance(args.get("BODY"), str)
    )


def _unsupported(limit: int, reason: str) -> dict[str, Any]:
    return {
        "scope_resolution": {
            "status": "UNSUPPORTED_STRUCTURE", "method": _METHOD,
            "reading_count": 0, "max_readings": limit,
            "enumeration_complete": False, "reason": reason,
            "provenance_scope": "MRS_ANALYSIS_ONLY",
        },
        "scope_readings": [],
        "diagnostics": [{
            "code": "SCOPE_RESOLUTION_UNSUPPORTED", "message": reason,
            "severity": "REVIEW_NEEDED", "dimension": "ADAPTER",
        }],
    }


def _tree_ids(tree: Mapping[str, Any]) -> set[str]:
    if tree["node_type"] == "SCOPE":
        return set(tree["predicate_ids"])
    return ({str(tree["predicate_id"])}
            | _tree_ids(tree["restriction"]) | _tree_ids(tree["body"]))


def _tree_order(tree: Mapping[str, Any]) -> list[str]:
    if tree["node_type"] == "SCOPE":
        return []
    return ([str(tree["predicate_id"])]
            + _tree_order(tree["restriction"]) + _tree_order(tree["body"]))


def resolve_quantifier_scope_readings(
    mrs: Any, predicate_ids: Mapping[int, str], clause_id: str, *,
    max_readings: int = DEFAULT_MAX_SCOPE_READINGS,
) -> dict[str, Any]:
    """Enumerate nested restriction/body trees in a bounded qeq-only MRS fragment.

    A quantifier can occupy a gap only if its BODY qeq targets that gap's low
    label. Its RSTR creates a recursive gap. Each quantifier must occur once,
    have one restriction anchor, and have its variable used in its body.
    """
    if isinstance(max_readings, bool) or not isinstance(max_readings, int) or max_readings < 1:
        raise ValueError("max_readings must be a positive integer")
    rels = list(getattr(mrs, "rels", ()) or ())
    quantifiers = [ep for ep in rels if _is_quantifier(ep)]
    if not quantifiers:
        return {"scope_resolution": {
            "status": "NOT_APPLICABLE", "method": _METHOD, "reading_count": 0,
            "max_readings": max_readings, "enumeration_complete": True,
            "reason": "No quantifier predications were identified.",
            "provenance_scope": "MRS_ANALYSIS_ONLY",
        }, "scope_readings": [], "diagnostics": []}

    labels: dict[str, list[Any]] = {}
    for ep in rels:
        args = getattr(ep, "args", {}) or {}
        label = getattr(ep, "label", None) or args.get("LBL")
        if not isinstance(label, str) or not label:
            return _unsupported(max_readings, "A predication has no usable scope label.")
        labels.setdefault(label, []).append(ep)

    hcons: dict[str, list[Any]] = {}
    for hc in getattr(mrs, "hcons", ()) or ():
        hi = getattr(hc, "hi", None)
        if not isinstance(hi, str) or str(getattr(hc, "relation", "")).lower() != "qeq":
            return _unsupported(max_readings, "Only uniquely owned qeq handle constraints are supported.")
        hcons.setdefault(hi, []).append(hc)

    def target(handle: Any) -> str | None:
        constraints = hcons.get(handle, ()) if isinstance(handle, str) else ()
        if len(constraints) != 1:
            return None
        low = getattr(constraints[0], "lo", None)
        return low if isinstance(low, str) and low in labels else None

    top_handle = getattr(mrs, "top", None)
    top_label = target(top_handle)
    if top_label is None:
        return _unsupported(max_readings, "The top handle does not resolve through one qeq to a known label.")

    records: dict[str, dict[str, Any]] = {}
    qlabels: set[str] = set()
    target_labels = {top_label}
    owned_handles = [top_handle]
    for ep in quantifiers:
        args = getattr(ep, "args", {}) or {}
        pid = predicate_ids.get(id(ep))
        qlabel = getattr(ep, "label", None) or args.get("LBL")
        rlabel, blabel = target(args.get("RSTR")), target(args.get("BODY"))
        variable = args.get("ARG0")
        if not all(isinstance(x, str) for x in (pid, qlabel, variable)) or rlabel is None or blabel is None:
            return _unsupported(max_readings, "A quantifier lacks a uniquely grounded variable, identity, label, restriction, or body.")
        if pid in records or qlabel in qlabels:
            return _unsupported(max_readings, "Quantifier identities or scope labels are shared.")
        qlabels.add(qlabel)
        target_labels.update((rlabel, blabel))
        owned_handles.extend((args.get("RSTR"), args.get("BODY")))
        records[pid] = {
            "predicate_id": pid, "lexical_identity": str(getattr(ep, "predicate", "")),
            "bound_variable": variable, "quantifier_label": qlabel,
            "restriction_label": rlabel, "body_label": blabel, "ep": ep,
        }

    if len(owned_handles) != len(set(owned_handles)) or set(hcons) != set(owned_handles):
        return _unsupported(max_readings, "Scope handles are shared, duplicated, or unconsumed.")
    if qlabels & target_labels:
        return _unsupported(max_readings, "A quantifier label is also used as a qeq target label.")
    if set(labels) != qlabels | target_labels:
        return _unsupported(max_readings, "Additional scope labels occur outside the supported quantifier fragment.")
    for record in records.values():
        qlabel = record["quantifier_label"]
        if len(labels[qlabel]) != 1 or labels[qlabel][0] is not record["ep"]:
            return _unsupported(max_readings, "A quantifier label is shared with another predication.")

    for ep in rels:
        args = getattr(ep, "args", {}) or {}
        for role, value in args.items():
            if role not in {"ARG0", "LBL", "CARG"} and isinstance(value, str) and value.startswith("h"):
                if not (_is_quantifier(ep) and role in {"RSTR", "BODY"}):
                    return _unsupported(max_readings, "An embedded scopal operator or non-quantifier scopal argument is unsupported.")

    nonquant: dict[str, Any] = {}
    for ep in rels:
        if _is_quantifier(ep):
            continue
        pid = predicate_ids.get(id(ep))
        if not isinstance(pid, str) or pid in nonquant:
            return _unsupported(max_readings, "A predication lacks a unique stable ELR identity.")
        nonquant[pid] = ep
    label_predicates = {
        label: [predicate_ids[id(ep)] for ep in eps if not _is_quantifier(ep)]
        for label, eps in labels.items() if label in target_labels
    }

    steps, budget, overflow = 0, max(10000, max_readings * 2000), False
    class SearchLimit(Exception):
        pass

    def tick() -> None:
        nonlocal steps, overflow
        steps += 1
        if steps > budget:
            overflow = True
            raise SearchLimit

    def grounded(tree: Mapping[str, Any]) -> bool:
        if tree["node_type"] == "SCOPE":
            return True
        var = tree["bound_variable"]
        rids, bids = _tree_ids(tree["restriction"]), _tree_ids(tree["body"])
        anchors = [ep for pid, ep in nonquant.items()
                   if pid in rids and (getattr(ep, "args", {}) or {}).get("ARG0") == var]
        used = any(var in [v for role, v in (getattr(ep, "args", {}) or {}).items()
                           if role not in {"ARG0", "LBL", "CARG", "RSTR", "BODY"}]
                   for pid, ep in nonquant.items() if pid in bids)
        return (len(anchors) == 1 and used
                and grounded(tree["restriction"]) and grounded(tree["body"]))

    def resolve_gap(label: str, remaining: tuple[str, ...]):
        tick()
        if not remaining:
            yield {"node_type": "SCOPE", "scope_label": label,
                   "predicate_ids": label_predicates.get(label, [])}
            return
        for pid in remaining:
            record = records[pid]
            if record["body_label"] != label:
                continue
            rest = tuple(x for x in remaining if x != pid)
            for size in range(len(rest) + 1):
                for chosen in combinations(rest, size):
                    tick()
                    chosen_set = set(chosen)
                    body_remaining = tuple(x for x in rest if x not in chosen_set)
                    for restriction in resolve_gap(record["restriction_label"], tuple(chosen)):
                        for body in resolve_gap(label, body_remaining):
                            tree = {
                                "node_type": "QUANTIFIER", "predicate_id": pid,
                                "lexical_identity": record["lexical_identity"],
                                "bound_variable": record["bound_variable"],
                                "restriction": restriction, "body": body,
                            }
                            if grounded(tree):
                                yield tree

    readings: list[dict[str, Any]] = []
    try:
        for tree in resolve_gap(top_label, tuple(sorted(records))):
            readings.append({
                "scope_reading_id": f"{clause_id}.SR{len(readings) + 1}",
                "quantifier_order": _tree_order(tree), "tree": tree,
                "completeness": "COMPLETE",
            })
            if len(readings) > max_readings:
                break
    except SearchLimit:
        overflow = True

    if not readings and not overflow:
        return _unsupported(max_readings, "No complete scope tree satisfies all qeq constraints and quantifier variable bindings.")
    truncated = len(readings) > max_readings or overflow
    readings = readings[:max_readings]
    reason = ("The reading cap or bounded search budget prevented exhaustive enumeration."
              if truncated else "Every recursively nested quantifier-scope tree licensed by the supported qeq fragment was enumerated.")
    return {
        "scope_resolution": {
            "status": "LIMIT_REACHED" if truncated else "COMPLETE",
            "method": _METHOD, "reading_count": len(readings),
            "max_readings": max_readings, "enumeration_complete": not truncated,
            "reason": reason, "provenance_scope": "MRS_ANALYSIS_ONLY",
        },
        "scope_readings": readings,
        "diagnostics": ([{
            "code": "SCOPE_READING_LIMIT_REACHED", "message": reason,
            "severity": "REVIEW_NEEDED", "dimension": "ADAPTER",
        }] if truncated else []),
    }
