# Common-Sense Knowledge Expansion Plan

**Status:** Working plan; no common-sense candidates are approved by this document.
**Branch:** `knowledge/transcriber-protocol-v1`
**Purpose:** Build a broad, useful, source-traceable commonsense candidate corpus without confusing lexical taxonomy, typicality, possibility, and universal truth.

## 1. Why this is a separate workstream

The existing Open English WordNet-derived native CBit dataset contains 314,540 CBits. It is a substantial lexical resource: it represents word senses, lexical forms, taxonomic links, and selected lexical relations. It is not a substitute for everyday world knowledge.

Common-sense knowledge should cover practical relations and expectations such as:

- object parts, materials, functions, and affordances;
- ordinary physical properties and processes;
- living things, their needs, and life processes;
- everyday activities and their prerequisites or subevents;
- spatial and temporal expectations;
- social and household situations;
- ordinary tools, transport, food, weather, and environments.

These are separate semantic domains. A lexical relation, a physical fact, a typical event, and a defeasible expectation must not be treated as interchangeable.

## 2. Primary discovery resource: ConceptNet 5.7.0

The repository already contains `eru.knowledge.conceptnet_base`, an importer and read-only indexed lookup for English ConceptNet 5.7.0 assertions. It preserves:

- the original assertion URI;
- the exact original relation URI and its normalized predicate separately;
- start and end concept URIs and labels;
- source weight;
- complete source metadata JSON.

The upstream compressed TSV is approximately 498 MB and is licensed CC BY-SA 4.0. The local SQLite index is generated and ignored by Git; it is not itself a candidate corpus and should not be committed.

ConceptNet is a discovery and evidence source, not an authority that makes every assertion true. Its weights are source metadata, not calibrated probabilities or truth scores. Its source mixture includes crowdsourced statements and linked reference resources, so provenance and source quality must be considered per assertion.

## 3. Do not bulk-promote or blindly transcribe

The intended pipeline is:

1. Import the upstream English ConceptNet assertions into the existing local read-only index.
2. Retrieve bounded neighborhoods by topic and relation.
3. Preserve each original assertion URI, relation URI, weight, and metadata.
4. Filter duplicates, ambiguous phrases, low-information edges, malformed assertions, and assertions with unclear scope.
5. Review each relation mapping against Eru's actual CBit semantics.
6. Transcribe only candidates that can be represented without strengthening or changing the source meaning.
7. Keep unsupported or ambiguous assertions in unresolved records.
8. Validate IDs, provenance, CBit syntax, duplicate content, and batch references.
9. Keep all candidates isolated from approved knowledge pending human adjudication.

Do not interpret source frequency or ConceptNet weight as truth. Do not treat agreement between sources as automatic approval.

## 4. Relation mapping must be explicit

The native WordNet compiler currently maps a limited set of source relations to Eru predicates:

| Source relation | Existing Eru predicate |
|---|---|
| hypernym | `IS_A` |
| similar | `SIMILAR_TO` |
| also | `RELATED_TO` |
| entails | `ENTAILS` |
| causes | `CAUSES` |
| mero_part | `HAS_PART` |
| mero_member | `HAS_MEMBER` |
| mero_substance | `HAS_SUBSTANCE` |
| attribute | `HAS_ATTRIBUTE` |
| domain_topic | `DOMAIN_TOPIC` |
| domain_region | `DOMAIN_REGION` |

This is a WordNet-specific mapping, not permission to uppercase arbitrary ConceptNet relations and assume equivalent semantics.

ConceptNet relations that need individual review include `AtLocation`, `CapableOf`, `UsedFor`, `HasA`, `PartOf`, `MadeOf`, `HasProperty`, `ReceivesAction`, `HasPrerequisite`, `HasSubevent`, and `HasFirstSubevent`. Some may map to existing Eru predicates; others may require a separately reviewed schema change. Inverse relations must be handled deliberately, never silently flipped.

## 5. Critical representation gap: generic and defeasible knowledge

A large share of commonsense statements are generic or typical rather than universal:

- a bird can fly, but not every bird flies;
- a chair is normally used for sitting, but other uses are possible;
- rain can make surfaces wet, but the result depends on context;
- a person may use a tool for a purpose without every person doing so.

The canonical SemanticCore has scope and quantification fields, but the current candidate record contract stores a CBit string without corresponding explicit fields for those qualifiers. The CBit rulebook's frequency and prevalence components are not substitutes for generic quantification, modality, or defeasibility.

Therefore, before large-scale import, the candidate-record contract and the source-to-CBit adapter must be audited for preservation of:

- generic vs. individual scope;
- universal vs. existential vs. unresolved quantification;
- capability vs. actual occurrence;
- typicality vs. necessity;
- modality and exceptions;
- context, time, and reference class.

If a source assertion cannot be represented faithfully, it must remain unresolved. Do not encode a generic statement as an unconditional universal fact.

## 6. Quality tiers

Every candidate should be assigned a review tier in its batch metadata/report (not confused with truth status):

- **Tier A — direct and clear:** unambiguous relation, clear concepts, precise source assertion, faithful mapping.
- **Tier B — usable with qualification:** understandable but requires preserving genericity, context, modality, or source limitations.
- **Tier C — review required:** ambiguous sense, questionable scope, inverse mapping, or uncertain relation semantics.
- **Excluded:** stereotype, subjective opinion, unsafe instruction, unsupported causal claim, low-information association, or malformed assertion.

Tier is a workflow priority, not a probability or confidence score.

## 7. Initial topic programme

Build the corpus in bounded, independently reviewable topic batches:

1. **Physical objects and affordances:** parts, materials, ordinary functions, tools, containers, furniture, clothing, transport.
2. **Physical processes:** motion, support, containment, heating/cooling, melting/freezing, wetness, light, sound, gravity.
3. **Living things:** broad organism needs, growth, reproduction, habitats, food relations, and life processes.
4. **Everyday activities:** cooking, cleaning, travel, communication, learning, sleep, and common task sequences.
5. **Places and environments:** ordinary locations, spatial containment, weather, day/night, and environmental relationships.
6. **Social situations:** communication, cooperation, ownership, exchange, roles, and common interpersonal expectations.

Each batch should aim for meaningful coverage rather than an arbitrary record count. Related candidates should be grouped so that review can detect contradictions and missing qualifiers.

## 8. Validation requirements

For each batch:

- verify every candidate against the actual CBit parser/schema;
- verify that every source and provenance link resolves;
- retain the exact source assertion identifier and source metadata;
- check duplicate propositions across prior batches and existing native data where feasible;
- flag near-duplicates that differ in scope, sense, direction, or modality;
- report unsupported relations and unrepresentable qualifiers;
- report candidate counts by topic, relation, and review tier;
- distinguish structural validation from factual adjudication;
- run local tests when a local checkout and source data are available;
- never write to the approved knowledge store.

## 9. Immediate next engineering steps

1. Inspect the full ConceptNet importer and its tests.
2. Inspect the canonical SemanticCore and candidate-record schema for generic scope, quantification, modality, and context preservation.
3. Define a reviewed ConceptNet-to-Eru relation mapping table with explicit directionality.
4. Add tests for mapping, inverse relations, unsupported relations, and metadata preservation.
5. Acquire/import the ConceptNet dump locally, without committing the raw dump or generated database.
6. Produce a small audited pilot from physical objects and everyday activities.
7. Expand in large, coherent batches only after the pilot passes structural and semantic review.

## 10. Non-negotiable boundary

A commonsense candidate means that a source asserts or records a proposition. It does not mean that Eru should universally believe it. Preserve exceptions, context, source identity, uncertainty, and the distinction between what is possible, typical, necessary, and actually observed.


## Progress update — source-preserving audit pipeline

The ConceptNet index is now schema version 2 and stores the exact source relation URI separately from the normalized relation name. The reader rejects older index versions with explicit rebuild guidance. A version-2 candidate semantic envelope now preserves polarity, scope, quantification, semantic status, context, modality, qualifiers, source assertion identity, relation URI, weight, and complete source metadata. Its truth status is fixed to NOT_ADJUDICATED, and unresolved semantic values remain unresolved.

A bounded, deduplicating JSONL review exporter now queries exact English terms and emits audit records only. It creates no candidate or approved records and blocks output paths under an approved directory. Focused tests have been added for index URI retention, relation policy, envelope round-tripping, and export safeguards.

**Validation status:** 22 focused tests are authored but have not been executed in this remote GitHub-editing session. The exporter has not been run against a real ConceptNet index. No ConceptNet dump has been downloaded or indexed here, and no common-sense proposition candidates have been added. The envelope still needs parser/schema-backed CBit correspondence validation before candidate ingestion.

## Progress update — relation gate implemented

A conservative ConceptNet relation review gate now exists in `eru/knowledge/conceptnet_policy.py`, with focused tests in `tests/knowledge/test_conceptnet_policy.py` and its policy documented in `docs/knowledge/CONCEPTNET_RELATION_POLICY.md`.

The gate currently marks only ConceptNet IsA as mapping-eligible, with direction preserved and semantic fields KIND + EVERY. It holds typical capability, typical causation, typical/inherent location, purpose, property, prerequisite, event-subpart, creator, and mixed possession/part relations for schema review. Unknown relations are held by default. Missing source metadata blocks eligibility. Audit records preserve source metadata and weight while marking truth status NOT_ADJUDICATED.

This is deliberately not yet a bulk importer. The candidate record contract still needs a versioned canonical semantic envelope for polarity, scope, quantification, and context before generic assertions can be safely serialized. The ConceptNet index now uses schema version 2 and retains the exact relation URI separately from its normalized predicate. A versioned candidate semantic envelope also preserves polarity, scope, quantification, context, modality, qualifiers, and source identity. Parser/schema correspondence validation and bulk topic export remain outstanding.

**Validation status:** focused unit tests have been authored but not executed in this remote GitHub-editing session. No ConceptNet dump has been downloaded or indexed here, and no commonsense proposition candidates have been added by this engineering change.
