# EruMap design notes

This document records the agreed foundation for Eru's `.erumap` format.
It is a design specification, not an implemented reader or writer. The
format is being designed in stages:

1. Concepts and identity
2. Relationships
3. Rules
4. Contexts
5. History

Only the shared identity foundation and concept-container rules are
specified here. The remaining container schemas must be designed after
inspecting the corresponding Eru data; they are intentionally not guessed
in advance.

## Design principles

- The file represents an Eru semantic map; it is not an arbitrary dump of
  runtime objects.
- Keep it lightweight, readable, inspectable, and manually editable.
- Give meaning to a data container by the collection it is in. For
  example, an object in `concepts` is a concept container. Do not add a
  redundant `"type": "concept"` field.
- For a data container, `id` is the only required field. Optional fields
  describe the identified item.
- Missing information remains missing. Loading a map must not invent
  meanings, evidence, confidence, or relationships.
- Preserve explicit structure and references; do not hide semantic content
  in opaque serialized Python objects.
- Add fields only when an actual Eru capability needs them.

## Syntax and root document

`.erumap` uses standard JSON syntax. The extension identifies the document
as an Eru map; the contents remain valid JSON so standard parsers and
formatters can read it. A custom prefix such as `MAP,` is not part of the
file syntax.

The minimal valid root document is:

```json
{
  "format": "erumap",
  "id": "atheria",
  "version": 1,
  "name": "Atheria",
  "concepts": [],
  "relationships": [],
  "rules": [],
  "contexts": [],
  "history": []
}
```

Root-field decisions:

- `format` is required and has the literal value `"erumap"`.
- `id` is required and identifies this map, not a concept in the map.
- `version` is required and is the format/schema version, not the software
  version that wrote the file.
- `name` is optional display text.
- `concepts`, `relationships`, `rules`, `contexts`, and `history` are
  always-present arrays. An unused collection is represented as `[]`.
- Root identity and data-container identity are separate. Their detailed
  uniqueness rules must not be conflated.

Version 1 has no implemented compatibility policy yet. Before a reader is
implemented, it must be specified how unsupported versions and unknown
optional fields are handled. A reader must not silently reinterpret an
unsupported version as version 1.

## What Eru currently calls a concept

There is not currently one shared concept object used throughout Eru:

- `eru.language.lexicon.Concept` has a canonical `name`, observed
  `surface_forms`, and lexicon relations.
- The lexicon creates placeholder concepts for relation targets, so a
  concept can have no observed surface forms.
- `eru.knowledge.graph.graph` stores subject and object nodes as strings in
  triples/edges; graph nodes are not lexical `Concept` instances.
- `eru.language.concepts` converts phrases to canonical strings using a deliberately
  small normalizer. Those strings can be lossy and are not a general
  word-sense identity system.
- `eru.semantics.semantic.Entity` holds a name, lexical status, and
  optional surface form. It is a semantic representation, not the shared
- `eru.knowledge.core.semantic_core.Concept` is a separate canonical,
  in-memory identity model. It is not a lexical concept and is not currently
  persisted through `.erumap`.
- The lexicon can split senses, currently generating names such as
  `BANK (sense 2)`. That numbering depends on the current in-memory sense
  count and is not a suitable persistent identifier.

Therefore an `.erumap` concept ID is the stable map identity. Existing
runtime strings may be used as input when migrating data, but must not
silently be treated as universally stable map IDs without a migration
policy.

## Concept identity rules

1. A concept container identifies exactly one concept node in this map.
2. Every map concept has one `id`, and concept IDs are unique within that
   map's `concepts` array.
3. Identity is determined only by exact ID equality. Matching labels,
   surface forms, capitalization after normalization, or similar
   spellings do not merge concepts.
4. Once an ID has been assigned and written, it remains stable if the
   concept's label, description, observed forms, position, or other
   optional data changes.
5. Do not reuse an ID for a different concept after removing the old
   concept. Renaming, merging, splitting, redirects, and aliases need
   explicit relationship/history rules later; they must not be inferred
   from an ID edit.
6. A distinct sense is a distinct concept container with a distinct ID.
   Two sense containers may list the same surface form. A shared surface
   form does not mean the concepts are identical or that the ambiguity has
   been resolved.
7. IDs are opaque strings to Eru, but their v1 syntax is lowercase ASCII
   kebab-case: one or more lowercase letters or digits, with non-empty
   components separated by single hyphens (for example `"bee"`,
   `"bank-financial"`, or `"sense-7f3a"`). A slug is a convention, not a
   substitute for uniqueness, nor a claim about the concept's meaning.
8. Do not use an order-dependent suffix such as `"sense-2"` as the only
   disambiguator when a stable distinguishing label or opaque unique ID
   can be assigned. IDs must not be regenerated from the array order.
9. The map has one concept container for each canonical concept identity
   represented by the map, including concepts that currently have no
   lexical forms. Graph or relationship endpoints must not be treated as
   implicit concepts merely because a string appears in an edge. The
   relationship stage will define the precise reference-validation rule.
10. Surface forms are descriptions/observations, not identity keys. The
    same form may belong to more than one concept, particularly for
    unresolved polysemy.
11. Do not use a concept ID as a display label by implication. A UI can
    display the ID when no label exists, but that is a presentation
    fallback, not semantic data.

IDs are compared exactly and are case-sensitive; because v1 IDs must be
lowercase, `"Bee"` is invalid rather than an alternate spelling of
`"bee"`. A validator should reject empty, malformed, or duplicate IDs
rather than repairing or normalizing them silently. Human-facing labels
and surface forms may use other scripts and capitalization.

## Concept container

The smallest valid concept container is:

```json
{ "id": "bee" }
```

An example with optional observed forms and visual position is:

```json
{
  "id": "bee",
  "surface_forms": ["bee", "bees"],
  "x": 310,
  "y": 124,
  "position_source": "user"
}
```

Proposed concept-field rules:

| Field | Required | Meaning |
|---|---:|---|
| `id` | Yes | Stable identity of this concept in this map |
| `surface_forms` | No | Surface strings associated with the concept; not proof that two forms are synonyms |
| `label` | No | Optional human-facing label, independent of identity |
| `x` | No | Optional horizontal visual-map position |
| `y` | No | Optional vertical visual-map position |
| `position_source` | No | Optional indication of how the saved position was chosen |

`label` is optional display text; it is not a definition, synonym rule, or
identity key. No separate `name` field is currently needed for concepts
because `id` already identifies the container and `label` gives display
text when desired.

Position is presentation state attached to a concept, not semantic
meaning. The visualizer may create a position when neither coordinate is
present and save it. Reopening the map should preserve saved coordinates;
dragging a node should update them. `position_source` has no meaning in
the absence of a saved position. Layout algorithms, z-coordinates, and
layout metadata are out of scope.

The original requirement makes `x`, `y`, and `position_source` individually
optional. Whether a partial coordinate pair is accepted as a usable
position is not yet specified; the visualizer must not treat a lone
coordinate as a complete point until that validation rule is decided.

## Not part of the concept container yet

The current Eru architecture stores several evidence systems separately.
Putting their state directly on a concept container without a persistence
model could collapse distinctions or duplicate evidence:

- Learned relationships belong to the relationship-design stage.
- Graph evidence, inference paths, and confidence belong to relationships
  and their provenance, to be designed next.
- Category learning is evidence about surface forms and their usage.
- Morphology learning records observed transformations between surface
  forms.
- Word-shape/composition hypotheses have their own evidence and lifecycle.
- Working discourse context is temporary and should not automatically
  become permanent map state.
- Memory history is a replayable event log with status transitions, not
  simply a property of a concept.

These fields are not ruled out forever. They are deferred until their
current data models and persistence requirements have been analyzed.

## Examples

An unresolved word or graph placeholder is valid without a known form:

```json
{ "id": "flarn" }
```

Two senses may share a surface form without being collapsed:

```json
[
  { "id": "bank-financial", "surface_forms": ["bank"] },
  { "id": "bank-river-edge", "surface_forms": ["bank"] }
]
```

These entries state that Eru has two distinct concept identities associated
with the spelling `"bank"`. They do not claim that either sense is selected
in a particular sentence.

## Decisions still open before implementing concepts

- A stable ID-assignment/migration policy for importing current canonical
  strings and current sense-split names.
- The precise shape and ordering policy for `surface_forms`.
- Whether a map reader preserves unknown optional fields when reading and
  writing, and how it reports unsupported format versions.
- Validation behavior for partial visual coordinates.

These are open implementation details, not reasons to add more required
concept fields. The concept identity model above is the working design
baseline. Relationship containers are the next design stage.
