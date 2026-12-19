"""
structure.py
------------
Generic hierarchical structure (section 2 of the spec) + a minimal
bootstrap chunker that turns a classified token stream into that
structure (section 3).

--------------------------------------------------------------------------
THE ONE HARDCODED STRUCTURAL RULE IN THIS FILE, MADE EXPLICIT
--------------------------------------------------------------------------
Everywhere else in this project we've been careful to isolate hardcoded
assumptions instead of letting them spread invisibly through the code.
Here is the one for this file, stated plainly instead of left implicit:

    A noun phrase is (DETERMINER)? (ADJECTIVE)* NOUN -- and the NOUN is
    whichever content word comes immediately before something
    closed-class (an auxiliary, a conjunction, or the end of the phrase).
    A verb phrase is (AUXILIARY)? VERB (NOUN_PHRASE)? -- the VERB is
    whichever content word comes immediately after the subject NP (or
    after an auxiliary, if present).

This is an SVO-order assumption, and it is the single biggest thing
standing between this file and "solves English." It's stated as ONE rule
here, not dozens of per-construction regexes, which is the actual point
of this iteration -- see README.md for what happens when this assumption
doesn't hold (e.g. passive voice), which is: it fails honestly (returns
NeedsInput), not silently wrong.

A second, smaller hardcoded decision: a leading modifier token is only
treated as ADJECTIVE if there's ALREADY prior evidence for that (status
LIKELY or CONFIRMED from earlier teaching). On first exposure to a
brand-new word in modifier position, this chunker does NOT try to guess
whether it's an adjective or a compound-noun-piece -- see README's "what
this still cannot do" for why that's a real, documented gap rather than
an attempted (and probably wrong) guess.
"""

from __future__ import annotations
from dataclasses import dataclass, field

from eru.language.categories import (
    CategoryLearner, DETERMINER, ADJECTIVE, NOUN, VERB, AUXILIARY, CONJUNCTION, PREPOSITION,
    AUX_RELATION, STATUS_LIKELY, STATUS_CONFIRMED,
)
from eru.language.concepts import tokenize
from eru.semantics.semantic import (
    Constituent,
    SemanticStatus,
    StructuralAnalysis,
    StructuralReading,
)

SUBJECT = "SUBJECT"
OBJECT = "OBJECT"
HEAD = "HEAD"
MODIFIER = "MODIFIER"

_TRUSTED_ADJ_STATUSES = (STATUS_LIKELY, STATUS_CONFIRMED)
_NON_HEAD_CATEGORIES = (DETERMINER, AUXILIARY, CONJUNCTION, PREPOSITION)


@dataclass
class Node:
    """Generic constituent tree node -- deliberately NOT specialized per
    English construction. A leaf has `token` set; an internal node has
    `children` and no token."""
    label: str
    children: list = field(default_factory=list)
    token: str | None = None

    def render(self, indent: int = 0) -> str:
        prefix = "    " * indent
        line = f"{prefix}{self.label}" + (f": {self.token}" if self.token is not None else "")
        lines = [line]
        for c in self.children:
            lines.append(c.render(indent + 1))
        return "\n".join(lines)

    def leaves(self):
        if self.token is not None:
            yield self
        for c in self.children:
            yield from c.leaves()


@dataclass
class ClassifiedToken:
    text: str
    category: str
    confidence: float
    status: str
    source: str                 # "seed" | "learned" | "learned_phrase" | "none"
    relation: str | None = None  # set only for AUXILIARY tokens


@dataclass
class NPInfo:
    det: ClassifiedToken | None
    modifiers: list             # list[ClassifiedToken]
    head: ClassifiedToken


@dataclass
class VPInfo:
    aux: ClassifiedToken | None
    verb: ClassifiedToken
    obj: NPInfo | None


@dataclass
class RelationSpan:
    """One clause's worth of structure, ready to become a Triple. A
    sentence with coordination ("runs and can sit") produces MULTIPLE
    spans sharing the same subject."""
    subject: NPInfo
    relation: str
    verb_word: str
    obj: NPInfo | None


@dataclass
class StructureResult:
    tree: Node
    spans: list          # list[RelationSpan]
    classified: list      # list[ClassifiedToken], for evidence write-back
    trace: list            # list[str]


@dataclass
class NeedsInput:
    """Returned instead of guessing when the bootstrap heuristic genuinely
    can't place a word. Carries enough for a caller (interactive.py) to
    ask a real question and retry with the answer as new evidence."""
    question: str
    reason: str
    trace: list


_BE_FORMS = {"am", "is", "are", "was", "were", "be", "been", "being"}
_SUBORDINATORS = {"because", "if", "when", "although", "unless", "while", "since"}
_RELATIVE_MARKERS = {"that", "which", "who"}
_PREPOSITION_WORDS = {
    "of", "in", "on", "at", "with", "from", "under", "over", "by", "near",
}


def analyze_constituents(sentence: str, category_learner=None) -> StructuralAnalysis:
    """Build a shallow, read-only constituent analysis without teaching.

    Closed-class boundaries and visible morphology provide structural
    evidence. Unknown open-class roles remain candidates rather than being
    written into CategoryLearner or treated as facts.
    """
    tokens = tokenize(sentence)
    trace = [f"INPUT: {sentence}", f"TOKENIZATION: {tokens}"]
    if not tokens:
        return StructuralAnalysis(
            SemanticStatus.UNKNOWN, (), ("empty_input",), tuple(trace)
        )

    category_learner = category_learner or CategoryLearner()
    trace.append("STRUCTURAL EVIDENCE: closed-class anchors, morphology, and supplied category evidence only")
    for token in tokens:
        category, confidence, status, source = category_learner.seed_or_learned(token)
        trace.append(
            f"CATEGORY: {token} -> {category} "
            f"(status={status}, confidence={confidence:.2f}, source={source})"
        )

    if tokens[0] in _SUBORDINATORS:
        clause = _clause_constituent(tokens[1:], category_learner)
        children = [Constituent("SUBORDINATOR", tokens[0])]
        if clause is None:
            children.append(Constituent("UNANALYZED_CLAUSE", " ".join(tokens[1:])))
        else:
            children.append(clause)
        root = Constituent("SUBORDINATE_CLAUSE", children=tuple(children))
        return _analysis(
            SemanticStatus.INCOMPLETE,
            (StructuralReading(root, 0.8, ("subordinator introduces dependent clause",)),),
            ("missing_main_clause",),
            trace,
        )

    copula_index = next(
        (index for index, token in enumerate(tokens) if token in _BE_FORMS),
        None,
    )
    if copula_index is not None and 0 < copula_index < len(tokens) - 1:
        root = _clause_constituent(tokens, category_learner)
        if root is not None:
            unresolved = _uncertain_open_roles(tokens, category_learner)
            return _analysis(
                SemanticStatus.UNDERSTOOD,
                (StructuralReading(
                    root,
                    0.8,
                    ("copula separates subject constituent from predicate complement",),
                ),),
                unresolved,
                trace,
            )

    modal_index = next(
        (
            index for index, token in enumerate(tokens)
            if category_learner.seed_or_learned(token)[0] == AUXILIARY
            and AUX_RELATION.get(token) is not None
        ),
        None,
    )
    if modal_index is not None and 0 < modal_index < len(tokens) - 1:
        root = _modal_clause_constituent(tokens, modal_index, category_learner)
        if root is not None:
            unresolved = _uncertain_open_roles(tokens, category_learner)
            return _analysis(
                SemanticStatus.UNDERSTOOD,
                (StructuralReading(
                    root,
                    0.8,
                    ("modal auxiliary separates subject from predicate",),
                ),),
                unresolved,
                trace,
            )

    if any(token.endswith("'s") and len(token) > 2 for token in tokens):
        root = _possessive_constituent(tokens, category_learner)
        return _analysis(
            SemanticStatus.UNDERSTOOD,
            (StructuralReading(root, 0.85, ("possessive clitic marks possessor relationship",)),),
            (),
            trace,
        )

    prep_index = next(
        (
            index for index, token in enumerate(tokens)
            if token in _PREPOSITION_WORDS and 0 < index < len(tokens) - 1
        ),
        None,
    )
    if prep_index is not None:
        root = _prepositional_np(tokens, prep_index, category_learner)
        return _analysis(
            SemanticStatus.UNDERSTOOD,
            (StructuralReading(
                root,
                0.8,
                (f"preposition {tokens[prep_index]!r} links a phrase to its complement",),
            ),),
            (),
            trace,
        )

    relative_index = next(
        (index for index, token in enumerate(tokens) if token in _RELATIVE_MARKERS),
        None,
    )
    if relative_index is not None and relative_index > 0 and relative_index < len(tokens) - 1:
        antecedent = _np_constituent(tokens[:relative_index], category_learner)
        relative = Constituent(
            "RELATIVE_CLAUSE",
            children=(
                Constituent("RELATIVE_MARKER", tokens[relative_index]),
                Constituent("CLAUSE_FRAGMENT", " ".join(tokens[relative_index + 1:])),
                Constituent("UNRESOLVED_GAP"),
            ),
        )
        root = Constituent("NOUN_PHRASE", children=(antecedent, relative))
        return _analysis(
            SemanticStatus.INCOMPLETE,
            (StructuralReading(root, 0.7, ("relative marker attaches a clause fragment to its antecedent",)),),
            ("relative_gap",),
            trace,
        )

    conjunction_index = next(
        (index for index, token in enumerate(tokens) if token in {"and", "or"}),
        None,
    )
    if conjunction_index is not None and conjunction_index > 0 and conjunction_index < len(tokens) - 1:
        left = _np_constituent(tokens[:conjunction_index], category_learner)
        right = _np_constituent(tokens[conjunction_index + 1:], category_learner)
        root = Constituent(
            "COORDINATION",
            children=(
                Constituent("CONJUNCTION", tokens[conjunction_index]),
                left,
                right,
            ),
        )
        return _analysis(
            SemanticStatus.UNDERSTOOD,
            (StructuralReading(root, 0.7, ("conjunction coordinates two constituent sequences",)),),
            ("open_class_roles",),
            trace,
        )

    participle_index = next(
        (index for index, token in enumerate(tokens) if token.endswith("ing") and index > 0),
        None,
    )
    if participle_index is not None and tokens[-1].endswith("ly"):
        nominal = _np_constituent(tokens[:participle_index], category_learner)
        participle = Constituent(
            "PARTICIPIAL_PHRASE",
            children=(
                Constituent("VERB_CANDIDATE", tokens[participle_index]),
                Constituent("ADVERB_CANDIDATE", tokens[-1]),
            ),
        )
        modifier_reading = Constituent("NOUN_PHRASE", children=(nominal, participle))
        predicate_reading = Constituent(
            "CLAUSE_FRAGMENT",
            children=(
                Constituent("SUBJECT_CANDIDATE", " ".join(tokens[:participle_index])),
                participle,
            ),
        )
        evidence = ("-ing form and -ly form identify a participial/adverbial sequence",)
        return _analysis(
            SemanticStatus.AMBIGUOUS,
            (
                StructuralReading(modifier_reading, 0.55, evidence + ("participial phrase may modify preceding nominal",)),
                StructuralReading(predicate_reading, 0.45, evidence + ("predicate attachment is also possible without clause context",)),
            ),
            ("participial_attachment", "open_class_roles"),
            trace,
        )

    if tokens[0] in {"the", "a", "an"}:
        content = tokens[1:]
        if not content:
            root = Constituent(
                "INCOMPLETE_NOUN_PHRASE",
                children=(Constituent("DETERMINER", tokens[0]), Constituent("MISSING_HEAD")),
            )
            return _analysis(
                SemanticStatus.INCOMPLETE,
                (StructuralReading(root, 0.9, ("determiner requires a nominal continuation",)),),
                ("missing_head",),
                trace,
            )
        if len(content) == 1:
            category, confidence, status, source = category_learner.seed_or_learned(content[0])
            if category == ADJECTIVE and status in _TRUSTED_ADJ_STATUSES:
                child = Constituent("MODIFIER", content[0])
                missing = Constituent("MISSING_HEAD")
                unresolved = ("missing_head",)
                evidence = (
                    f"category evidence identifies {content[0]} as an adjective",
                    f"category evidence source={source}, confidence={confidence:.2f}",
                )
            elif category == NOUN and status in _TRUSTED_ADJ_STATUSES:
                child = Constituent("HEAD_CANDIDATE", content[0])
                missing = Constituent("MISSING_PREDICATE")
                unresolved = ("missing_clause_predicate",)
                evidence = (
                    f"category evidence identifies {content[0]} as a noun",
                    f"category evidence source={source}, confidence={confidence:.2f}",
                )
            else:
                child = Constituent("HEAD_OR_MODIFIER_CANDIDATE", content[0])
                missing = Constituent("MISSING_HEAD_IF_MODIFIER")
                unresolved = ("head_role_unresolved",)
                evidence = ("determiner anchors a noun phrase; open-class role remains unknown",)
            root = Constituent(
                "INCOMPLETE_NOUN_PHRASE",
                children=(
                    Constituent("DETERMINER", tokens[0]),
                    child,
                    missing,
                ),
            )
            return _analysis(
                SemanticStatus.INCOMPLETE,
                (StructuralReading(root, 0.75, evidence),),
                unresolved,
                trace,
            )
        readings = _np_readings(tokens, category_learner)
        return _analysis(
            SemanticStatus.AMBIGUOUS,
            readings,
            ("pre_head_roles_unresolved",),
            trace,
        )

    if len(tokens) > 1:
        prep_index = next(
            (index for index, token in enumerate(tokens) if token in _PREPOSITION_WORDS),
            None,
        )
        if prep_index is not None:
            root = _prepositional_np(tokens, prep_index, category_learner)
            return _analysis(
                SemanticStatus.UNDERSTOOD,
                (StructuralReading(root, 0.65, ("preposition marks a phrase boundary",)),),
                ("open_class_roles",),
                trace,
            )
        if tokens[0].endswith("ing") and tokens[-1].endswith("ly"):
            root = Constituent(
                "VERB_PHRASE_FRAGMENT",
                children=(
                    Constituent("VERB_CANDIDATE", tokens[0]),
                    Constituent("ADVERB_CANDIDATE", tokens[-1]),
                ),
            )
            return _analysis(
                SemanticStatus.INCOMPLETE,
                (StructuralReading(root, 0.75, ("-ing and -ly morphology suggests verb-adverb grouping",)),),
                ("missing_subject",),
                trace,
            )
        readings = _np_readings(tokens, category_learner, determiner=None)
        return _analysis(
            SemanticStatus.AMBIGUOUS,
            readings,
            ("open_class_roles_unresolved",),
            trace,
        )

    root = Constituent("LEXICAL_ITEM", tokens[0])
    return _analysis(
        SemanticStatus.UNKNOWN,
        (StructuralReading(root, 0.25, ("single open-class item has no contextual category evidence",)),),
        ("lexical_category_unknown",),
        trace,
    )


def _analysis(status, readings, unresolved, trace) -> StructuralAnalysis:
    trace = list(trace)
    trace.append(f"ANALYSIS STATUS: {status.value}")
    for index, reading in enumerate(readings, 1):
        trace.append(f"READING {index} (support={reading.confidence:.2f}): {'; '.join(reading.evidence)}")
    return StructuralAnalysis(status, tuple(readings), tuple(unresolved), tuple(trace))


def _np_constituent(tokens: list[str], category_learner) -> Constituent:
    if not tokens:
        return Constituent("MISSING_NOUN_PHRASE")
    children = []
    if category_learner.seed_or_learned(tokens[0])[0] == DETERMINER:
        children.append(Constituent("DETERMINER", tokens[0]))
        tokens = tokens[1:]
    if tokens:
        for token in tokens[:-1]:
            category, _, status, _ = category_learner.seed_or_learned(token)
            role = "MODIFIER" if category == ADJECTIVE and status in _TRUSTED_ADJ_STATUSES else "PRE_HEAD_CANDIDATE"
            children.append(Constituent(role, token))
        children.append(Constituent("HEAD_CANDIDATE", tokens[-1]))
    return Constituent("NOUN_PHRASE", children=tuple(children))


def _modal_clause_constituent(
    tokens: list[str],
    modal_index: int,
    category_learner,
) -> Constituent | None:
    subject_tokens = tokens[:modal_index]
    predicate_tokens = tokens[modal_index + 1:]
    if not subject_tokens or not predicate_tokens:
        return None
    subject = _np_constituent(subject_tokens, category_learner)
    predicate = Constituent(
        "PREDICATE",
        children=(
            Constituent(
                "PREDICATE_COMPLEMENT",
                children=tuple(
                    Constituent("VERB_CANDIDATE", token)
                    for token in predicate_tokens
                ),
            ),
        ),
    )
    return Constituent(
        "CLAUSE",
        children=(
            Constituent("SUBJECT", children=(subject,)),
            Constituent("AUXILIARY", tokens[modal_index]),
            predicate,
        ),
    )


def _np_readings(tokens: list[str], category_learner, determiner: str | None = "AUTO"):
    if determiner == "AUTO" and tokens[0] in {"the", "a", "an"}:
        det, body = tokens[0], tokens[1:]
    else:
        det, body = determiner, tokens
    prefix = (Constituent("DETERMINER", det),) if det else ()
    if len(body) < 2:
        root = Constituent(
            "INCOMPLETE_NOUN_PHRASE",
            children=prefix + tuple(Constituent("PRE_HEAD_CANDIDATE", token) for token in body)
            + (Constituent("MISSING_HEAD"),),
        )
        return (StructuralReading(root, 0.6, ("nominal anchor lacks a confidently identified head",)),)
    lexical_evidence = [
        category_learner.seed_or_learned(token)
        for token in body[:-1]
    ]
    roles_known = all(
        category in {ADJECTIVE, NOUN} and status in _TRUSTED_ADJ_STATUSES
        for category, _, status, _ in lexical_evidence
    )
    if roles_known:
        role_children = tuple(
            Constituent("MODIFIER" if category == ADJECTIVE else "NOMINAL_MODIFIER", token)
            for token, (category, _, _, _) in zip(body[:-1], lexical_evidence)
        )
        root = Constituent(
            "NOUN_PHRASE",
            children=prefix + role_children + (Constituent("HEAD_CANDIDATE", body[-1]),),
        )
        evidence = tuple(
            f"{token} classified as {category} from {source} evidence ({confidence:.2f})"
            for token, (category, confidence, _, source) in zip(body[:-1], lexical_evidence)
        )
        return (StructuralReading(root, min(item[1] for item in lexical_evidence), evidence),)

    modifier_sequence = Constituent(
        "PRE_HEAD_MODIFIER_SEQUENCE_CANDIDATE",
        children=tuple(Constituent("TOKEN_CANDIDATE", token) for token in body[:-1]),
    )
    nominal_sequence = Constituent(
        "PRE_HEAD_NOMINAL_SEQUENCE_CANDIDATE",
        children=tuple(Constituent("TOKEN_CANDIDATE", token) for token in body[:-1]),
    )
    modifier_root = Constituent(
        "NOUN_PHRASE",
        children=prefix + (modifier_sequence, Constituent("HEAD_CANDIDATE", body[-1])),
    )
    nominal_root = Constituent(
        "NOUN_PHRASE",
        children=prefix + (nominal_sequence, Constituent("HEAD_CANDIDATE", body[-1])),
    )
    evidence = ("determiner/position and right edge provide a nominal phrase frame",)
    return (
        StructuralReading(modifier_root, 0.55, evidence + ("pre-head items may be modifiers",)),
        StructuralReading(nominal_root, 0.45, evidence + ("pre-head items may be nominal compounds",)),
    )


def _clause_constituent(tokens: list[str], category_learner):
    copula_index = next(
        (index for index, token in enumerate(tokens) if token in _BE_FORMS),
        None,
    )
    if copula_index is None or copula_index == 0 or copula_index == len(tokens) - 1:
        return None
    subject = _np_constituent(tokens[:copula_index], category_learner)
    predicate_tokens = tokens[copula_index + 1:]
    negated = predicate_tokens[0] == "not"
    if negated:
        predicate_tokens = predicate_tokens[1:]
    if not predicate_tokens:
        return None

    if predicate_tokens[0] in _PREPOSITION_WORDS and len(predicate_tokens) > 1:
        predicate_complement = Constituent(
            "PREDICATE_COMPLEMENT",
            children=(
                Constituent(
                    "PREPOSITIONAL_PHRASE",
                    children=(
                        Constituent("PREPOSITION", predicate_tokens[0]),
                        _np_constituent(predicate_tokens[1:], category_learner),
                    ),
                ),
            ),
        )
    else:
        predicate_complement = Constituent(
            "PREDICATE_COMPLEMENT",
            children=tuple(
                Constituent(
                    "ADVERB_CANDIDATE" if token.endswith("ly") else "PREDICATE_CANDIDATE",
                    token,
                )
                for token in predicate_tokens
            ),
        )

    predicate = Constituent(
        "PREDICATE",
        children=(predicate_complement,),
    )
    children = [
        Constituent("SUBJECT", children=(subject,)),
        Constituent("COPULA", tokens[copula_index]),
    ]
    if negated:
        children.append(Constituent("NEGATION", "not"))
    children.append(predicate)
    return Constituent(
        "CLAUSE",
        children=tuple(children),
    )


def _possessive_constituent(tokens: list[str], category_learner) -> Constituent:
    index = next(i for i, token in enumerate(tokens) if token.endswith("'s") and len(token) > 2)
    possessor = tokens[index][:-2]
    possessed_tokens = tokens[index + 1:]
    return Constituent(
        "POSSESSIVE_NOUN_PHRASE",
        children=(
            Constituent("POSSESSOR", possessor),
            Constituent(
                "POSSESSED",
                children=(_np_constituent(possessed_tokens, category_learner),),
            ),
        ),
    )


def _prepositional_np(tokens: list[str], index: int, category_learner) -> Constituent:
    return Constituent(
        "NOUN_PHRASE_WITH_PREPOSITION",
        children=(
            _np_constituent(tokens[:index], category_learner),
            Constituent(
                "PREPOSITIONAL_PHRASE",
                children=(
                    Constituent("PREPOSITION", tokens[index]),
                    _np_constituent(tokens[index + 1:], category_learner),
                ),
            ),
        ),
    )


def _uncertain_open_roles(tokens: list[str], category_learner) -> tuple[str, ...]:
    return tuple(
        f"category_unverified:{token}"
        for token in tokens
        if token != "not"
        if category_learner.seed_or_learned(token)[0] == "UNKNOWN"
    )


def _collapse_learned_aux_phrases(tokens: list[str], learned_grammar) -> list:
    """Fold any ESTABLISHED/LIKELY multi-token learned connector (e.g.
    ("are","capable","of") -> CAN, discovered by sal.py in the previous
    iteration) into a single opaque unit before classification. This is
    explicitly REUSING that existing mechanism rather than re-deriving
    "are capable of is an auxiliary phrase" from scratch -- internal POS
    analysis of learned connector phrases is out of scope (see README)."""
    if learned_grammar is None:
        return list(tokens)
    rules = [r for r in learned_grammar.all_rules() if r.status() in ("ESTABLISHED", "LIKELY")]
    rules.sort(key=lambda r: -len(r.fixed_tokens))
    out = []
    i, n = 0, len(tokens)
    while i < n:
        matched = None
        for r in rules:
            m = len(r.fixed_tokens)
            if m > 1 and i + m <= n and tuple(tokens[i:i + m]) == r.fixed_tokens:
                matched = (r, m)
                break
        if matched:
            r, m = matched
            out.append((" ".join(tokens[i:i + m]), r.relation))
            i += m
        else:
            out.append(tokens[i])
            i += 1
    return out


def classify_tokens(tokens: list[str], category_learner, learned_grammar=None) -> list[ClassifiedToken]:
    units = _collapse_learned_aux_phrases(tokens, learned_grammar)
    out = []
    for u in units:
        if isinstance(u, tuple):
            text, relation = u
            out.append(ClassifiedToken(text, AUXILIARY, 1.0, STATUS_CONFIRMED, "learned_phrase", relation))
        else:
            cat, conf, status, source = category_learner.seed_or_learned(u)
            relation = AUX_RELATION.get(u.lower()) if cat == AUXILIARY else None
            out.append(ClassifiedToken(u, cat, conf, status, source, relation))
    return out


def _np_node(info: NPInfo) -> Node:
    node = Node("NOUN_PHRASE")
    if info.det:
        node.children.append(Node("DETERMINER", token=info.det.text))
    for m in info.modifiers:
        node.children.append(Node("ADJECTIVE", token=m.text))
    node.children.append(Node("NOUN", token=info.head.text))
    return node


def parse_structure(sentence: str, category_learner, learned_grammar=None) -> StructureResult | NeedsInput:
    trace = [f"INPUT: {sentence}"]
    tokens = tokenize(sentence)
    trace.append(f"TOKENIZATION: {tokens}")

    classified = classify_tokens(tokens, category_learner, learned_grammar)
    trace.append("CATEGORY EVIDENCE:")
    for c in classified:
        trace.append(f"    {c.text} -> {c.category}  (status={c.status}, "
                      f"confidence={c.confidence:.2f}, source={c.source})")

    n = len(classified)
    pos = 0

    def read_np():
        nonlocal pos
        det = None
        if pos < n and classified[pos].category == DETERMINER:
            det = classified[pos]
            pos += 1
        modifiers = []
        while (pos < n and classified[pos].category == ADJECTIVE
               and classified[pos].status in _TRUSTED_ADJ_STATUSES):
            modifiers.append(classified[pos])
            pos += 1
        if pos >= n or classified[pos].category in _NON_HEAD_CATEGORIES:
            pos -= len(modifiers)
            if det:
                pos -= 1
            return None
        head = classified[pos]
        # Genuine ambiguity check: if this word already has strong,
        # uncontradicted evidence for being a VERB, don't silently
        # overrule that just because it's sitting in noun position --
        # this is the actual "ask when unsure" trigger, not the
        # positional bootstrap (which is fine with UNKNOWN words).
        if head.category == VERB and head.status in _TRUSTED_ADJ_STATUSES:
            return "AMBIGUOUS"
        pos += 1
        return NPInfo(det=det, modifiers=modifiers, head=head)

    subject = read_np()
    if subject == "AMBIGUOUS":
        word = classified[pos].text
        return NeedsInput(
            question=f'Is "{word}" a NOUN here? I have stronger evidence it\'s usually a VERB.',
            reason=f'"{word}" expected in subject/noun position, but has established VERB evidence',
            trace=trace,
        )
    if subject is None:
        return NeedsInput(
            question="What is the subject of this sentence? I couldn't find a noun phrase to start with.",
            reason="no determiner/content-word found in subject position",
            trace=trace,
        )

    def read_vp():
        nonlocal pos
        start = pos
        aux = None
        if pos < n and classified[pos].category == AUXILIARY:
            aux = classified[pos]
            pos += 1
            if aux.relation is None:
                # An auxiliary word IS present (is/are/was/were/have/
                # has/do/does/did...) but this chunker has no mapping
                # for what it means (copula sentences aren't handled
                # yet -- see module docstring). This is NOT the same
                # situation as "no auxiliary at all" (which correctly
                # falls through to DOES below) -- conflating the two
                # was a real bug: it silently mis-parsed "A bat is
                # equipment." as BAT-DOES-EQUIPMENT. Fail honestly
                # instead of guessing.
                pos = start
                return None
        if pos >= n or classified[pos].category in _NON_HEAD_CATEGORIES:
            pos = start
            return None
        verb = classified[pos]
        # Symmetric ambiguity check: don't silently treat an
        # established NOUN as a VERB just because of its position.
        if verb.category == NOUN and verb.status in _TRUSTED_ADJ_STATUSES:
            return "AMBIGUOUS"
        pos += 1
        obj = None
        if pos < n and classified[pos].category not in (CONJUNCTION,):
            save = pos
            obj = read_np()
            if obj in (None, "AMBIGUOUS"):
                pos = save
                obj = None
        return VPInfo(aux=aux, verb=verb, obj=obj)

    top_children = [_np_node(subject)]
    spans: list[RelationSpan] = []

    def emit(vp: VPInfo) -> None:
        relation = vp.aux.relation if (vp.aux and vp.aux.relation) else "DOES"
        vp_node = Node("VERB_PHRASE")
        if vp.aux:
            vp_node.children.append(Node("AUXILIARY", token=vp.aux.text))
        vp_node.children.append(Node("VERB", token=vp.verb.text))
        if vp.obj:
            vp_node.children.append(_np_node(vp.obj))
        top_children.append(vp_node)
        spans.append(RelationSpan(subject=subject, relation=relation, verb_word=vp.verb.text, obj=vp.obj))

    vp1 = read_vp()
    if vp1 == "AMBIGUOUS":
        word = classified[pos].text
        return NeedsInput(
            question=f'Is "{word}" a VERB here? I have stronger evidence it\'s usually a NOUN.',
            reason=f'"{word}" expected in verb position, but has established NOUN evidence',
            trace=trace,
        )
    if vp1 is None:
        return NeedsInput(
            question=f'What does "{subject.head.text}" do in this sentence? '
                      f"I found a subject but no verb after it.",
            reason="no verb-shaped token found after the subject noun phrase",
            trace=trace,
        )
    emit(vp1)

    # Coordination: CONJUNCTION + another VP, sharing the SAME subject.
    # This is deliberately narrow: only "one subject, multiple verb
    # phrases" is handled (e.g. "The dog runs and can sit."). The
    # reverse shape -- multiple coordinated subjects sharing one verb
    # ("The dog and the cat run.") -- is NOT handled; see README.
    while pos < n and classified[pos].category == CONJUNCTION:
        conj = classified[pos]
        save = pos
        pos += 1
        vp_next = read_vp()
        if vp_next in (None, "AMBIGUOUS"):
            pos = save
            break
        top_children.append(Node("CONJUNCTION", token=conj.text))
        emit(vp_next)

    if pos != n:
        leftover = [c.text for c in classified[pos:]]
        return NeedsInput(
            question=f"I parsed part of this sentence but didn't know what to do with: "
                      f"\"{' '.join(leftover)}\". What role does that play?",
            reason=f"unconsumed tokens after structural parse: {leftover}",
            trace=trace,
        )

    tree = Node("SENTENCE", children=top_children)
    trace.append("STRUCTURE DISCOVERED:")
    trace.append(tree.render(indent=1))
    return StructureResult(tree=tree, spans=spans, classified=classified, trace=trace)


def signature_of(tree: Node) -> tuple:
    """The flat category-label sequence of a parsed tree's leaves --
    what grammar_patterns.py actually learns over. E.g.
    (DETERMINER, NOUN, VERB, DETERMINER, NOUN)."""
    return tuple(leaf.label for leaf in tree.leaves())
