"""Conservative enumeration of a supported MRS quantifier-scope fragment."""
from __future__ import annotations
from itertools import islice, permutations
from math import factorial
from typing import Any, Mapping

DEFAULT_MAX_SCOPE_READINGS = 64
_METHOD = "BOUNDED_SIMPLE_MRS_QUANTIFIER_CHAIN_V1"

def _is_quantifier(ep: Any) -> bool:
    method = getattr(ep, "is_quantifier", None)
    if callable(method):
        try:
            if method(): return True
        except Exception: pass
    args = getattr(ep, "args", {}) or {}
    return (str(getattr(ep, "predicate", "")).lower().endswith("_q")
            and isinstance(args.get("ARG0"), str)
            and isinstance(args.get("RSTR"), str)
            and isinstance(args.get("BODY"), str))

def _unsupported(max_readings: int, reason: str) -> dict[str, Any]:
    return {
        "scope_resolution": {"status":"UNSUPPORTED_STRUCTURE","method":_METHOD,
            "reading_count":0,"max_readings":max_readings,"enumeration_complete":False,
            "reason":reason,"provenance_scope":"MRS_ANALYSIS_ONLY"},
        "scope_readings":[],
        "diagnostics":[{"code":"SCOPE_RESOLUTION_UNSUPPORTED","message":reason,
            "severity":"REVIEW_NEEDED","dimension":"ADAPTER"}],
    }

def resolve_quantifier_scope_readings(mrs: Any, predicate_ids: Mapping[int,str],
        clause_id: str, *, max_readings: int=DEFAULT_MAX_SCOPE_READINGS) -> dict[str,Any]:
    """Enumerate all readings in a flat MRS fragment with one shared body."""
    if isinstance(max_readings,bool) or not isinstance(max_readings,int) or max_readings<1:
        raise ValueError("max_readings must be a positive integer")
    rels=list(getattr(mrs,"rels",()) or ())
    quantifiers=[ep for ep in rels if _is_quantifier(ep)]
    if not quantifiers:
        return {"scope_resolution":{"status":"NOT_APPLICABLE","method":_METHOD,
            "reading_count":0,"max_readings":max_readings,"enumeration_complete":True,
            "reason":"No quantifier predications were identified.",
            "provenance_scope":"MRS_ANALYSIS_ONLY"},"scope_readings":[],"diagnostics":[]}
    labels={}
    for ep in rels:
        args=getattr(ep,"args",{}) or {}; label=getattr(ep,"label",None) or args.get("LBL")
        if not isinstance(label,str) or not label:
            return _unsupported(max_readings,"A predication has no usable scope label.")
        labels.setdefault(label,[]).append(ep)
    hcons_by_hi={}
    for hc in list(getattr(mrs,"hcons",()) or ()):
        hi=getattr(hc,"hi",None)
        if isinstance(hi,str): hcons_by_hi.setdefault(hi,[]).append(hc)
    def qeq_target(handle):
        if not isinstance(handle,str): return None
        cs=hcons_by_hi.get(handle,[])
        if len(cs)!=1 or str(getattr(cs[0],"relation","")).lower()!="qeq": return None
        low=getattr(cs[0],"lo",None)
        return low if isinstance(low,str) and low in labels else None
    top_handle=getattr(mrs,"top",None); top_label=qeq_target(top_handle)
    if top_label is None:
        return _unsupported(max_readings,"The top handle does not resolve through one qeq to a known label.")
    terminal_eps=labels[top_label]
    q_objects={id(ep) for ep in quantifiers}
    if any(_is_quantifier(ep) for ep in terminal_eps):
        return _unsupported(max_readings,"The terminal body scope contains a quantifier.")
    records=[]; allowed_labels={top_label}; consumed={top_handle}
    seen_quantifier_labels=set(); seen_restriction_labels=set()
    for quantifier in quantifiers:
        args=getattr(quantifier,"args",{}) or {}
        variable=args.get("ARG0"); qid=predicate_ids.get(id(quantifier))
        qlabel=getattr(quantifier,"label",None) or args.get("LBL")
        rlabel=qeq_target(args.get("RSTR")); blabel=qeq_target(args.get("BODY"))
        if not isinstance(variable,str) or not isinstance(qid,str) or not isinstance(qlabel,str) or rlabel is None or blabel!=top_label:
            return _unsupported(max_readings,"A quantifier lacks a uniquely grounded variable, label, restriction, or common body qeq.")
        if qlabel == top_label or rlabel == top_label or qlabel == rlabel:
            return _unsupported(max_readings,"Quantifier, restriction, and terminal labels must be distinct in the supported fragment.")
        if qlabel in seen_quantifier_labels or rlabel in seen_restriction_labels:
            return _unsupported(max_readings,"Quantifier or restriction labels are shared; this is outside the supported fragment.")
        if qlabel in seen_restriction_labels or rlabel in seen_quantifier_labels:
            return _unsupported(max_readings,"Quantifier and restriction labels overlap; this is outside the supported fragment.")
        seen_quantifier_labels.add(qlabel); seen_restriction_labels.add(rlabel)
        restriction_eps=labels[rlabel]
        quantifiees=[ep for ep in rels if id(ep) not in q_objects and
            (getattr(ep,"args",{}) or {}).get("ARG0")==variable]
        if len(quantifiees)!=1 or quantifiees[0] not in restriction_eps:
            return _unsupported(max_readings,"A bound variable does not identify exactly one predication in its restriction scope.")
        used=any(variable in [v for role,v in (getattr(ep,"args",{}) or {}).items()
            if role not in {"ARG0","LBL","CARG","RSTR","BODY"}] for ep in terminal_eps)
        if not used: return _unsupported(max_readings,"A bound variable is not referenced by the terminal body scope.")
        for ep in restriction_eps+terminal_eps:
            if _is_quantifier(ep): return _unsupported(max_readings,"Nested quantifiers are outside the supported fragment.")
            ep_args=getattr(ep,"args",{}) or {}
            if any(isinstance(v,str) and v.startswith("h") for role,v in ep_args.items()
                if role not in {"ARG0","LBL","CARG"}):
                return _unsupported(max_readings,"A restriction or body scope contains a nested scopal argument.")
        allowed_labels.update((qlabel,rlabel)); consumed.update((args.get("RSTR"),args.get("BODY")))
        records.append({"predicate_id":qid,"lexical_identity":str(getattr(quantifier,"predicate","")),
            "bound_variable":variable,"restriction_label":rlabel,
            "restriction_predicate_ids":[predicate_ids[id(ep)] for ep in restriction_eps if id(ep) in predicate_ids]})
    if set(labels)!=allowed_labels:
        return _unsupported(max_readings,"Additional scope labels occur outside the supported flat quantifier fragment.")
    if set(hcons_by_hi)!=consumed or any(len(items)!=1 for items in hcons_by_hi.values()):
        return _unsupported(max_readings,"Additional, duplicate, or unconsumed handle constraints occur.")
    records.sort(key=lambda x:x["predicate_id"]); total=factorial(len(records))
    candidates=list(islice(permutations(records),max_readings+1))
    truncated=len(candidates)>max_readings or total>max_readings
    candidates=candidates[:max_readings]
    terminal={"node_type":"SCOPE","scope_label":top_label,
        "predicate_ids":[predicate_ids[id(ep)] for ep in terminal_eps if id(ep) in predicate_ids]}
    readings=[]
    for index,order in enumerate(candidates,1):
        tree=terminal
        for item in reversed(order):
            tree={"node_type":"QUANTIFIER","predicate_id":item["predicate_id"],
                "lexical_identity":item["lexical_identity"],"bound_variable":item["bound_variable"],
                "restriction":{"scope_label":item["restriction_label"],
                    "predicate_ids":item["restriction_predicate_ids"]},"body":tree}
        readings.append({"scope_reading_id":f"{clause_id}.SR{index}",
            "quantifier_order":[item["predicate_id"] for item in order],
            "tree":tree,"completeness":"COMPLETE"})
    status="LIMIT_REACHED" if truncated else "COMPLETE"
    reason="The configured limit prevented exhaustive enumeration." if truncated else "Every quantifier ordering licensed by the supported flat MRS fragment was enumerated."
    return {"scope_resolution":{"status":status,"method":_METHOD,"reading_count":len(readings),
        "max_readings":max_readings,"enumeration_complete":not truncated,"reason":reason,
        "provenance_scope":"MRS_ANALYSIS_ONLY"},"scope_readings":readings,
        "diagnostics":[{"code":"SCOPE_READING_LIMIT_REACHED","message":reason,
            "severity":"REVIEW_NEEDED","dimension":"ADAPTER"}] if truncated else []}
