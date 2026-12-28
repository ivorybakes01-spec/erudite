# English text → ELR → CBit drafts

## Current entry point

The current end-to-end text pipeline is eru.translation.ace_pipeline. It coordinates plain-text segmentation, ACE/ERG parsing, the parser-independent ELR adapter, ELR validation, and the ELR-to-CBitInput formatter.

Run it from the repository root with the project's active Python environment:

```bash
python -m eru.translation "The dog chased the cat." --grammar ~/grammars/erg-2025-x86-64-0.9.34.dat --ace ~/.local/opt/ace-0.9.34/ace --output translation-report.json
```

A UTF-8 text file can be translated with:

```bash
python -m eru.translation --input-file article.txt --grammar ~/grammars/erg-2025-x86-64-0.9.34.dat --ace ~/.local/opt/ace-0.9.34/ace --output article-report.json
```

The --ace option may be omitted when ACE is available through the executable search path. The --output option may be omitted to write the JSON report to standard output. PyDelphin, ACE, and a compiled ERG grammar image must be available to the active environment.

## Try sentences interactively

For quick experiments, start the reusable prompt:

```bash
python -m eru.translation --interactive --grammar ~/grammars/erg-2025-x86-64-0.9.34.dat --ace ~/.local/opt/ace-0.9.34/ace
```

Type an English sentence at `english>`. The prompt prints analysis and formatting statuses, then shows each CBit draft in a compact form. If ACE returns multiple interpretations, they are shown separately; the translator does not choose one for you. Unsupported structures show their review issues instead of receiving a guessed CBit. Enter `/quit` or press Ctrl-D to exit. The interactive session keeps one ACE parser process open while you try multiple inputs.

For a single sentence without the full JSON report, add `--summary`:

```bash
python -m eru.translation "The dog chased the cat." --grammar ~/grammars/erg-2025-x86-64-0.9.34.dat --ace ~/.local/opt/ace-0.9.34/ace --summary
```

Use the default JSON mode and `--output` when you want to inspect or save the complete ELR and accounting report.

## Report contents

The JSON report has three top-level fields:

- **elr:** the complete ELR document, including the original text, paragraph and sentence spans, every successfully decoded ACE interpretation, analyzer metadata, and diagnostics.
- **formatting:** the independent document-level formatting report. Each sentence and interpretation has its own formatting status, CBitInput drafts, typed event relationships, issues, and accounting.
- **validation_issues:** structural ELR validation failures. CBit formatting is not run if the generated ELR document fails structural validation.

Every ACE result that can be decoded is retained as a separate ELR interpretation. ACE result order and score are provenance metadata only; the pipeline does not choose a winning parse. A sentence that ACE cannot parse is retained with an explicit failed analysis record and no fabricated CBit output.

The CLI returns 0 when a report is produced without total analyzer failure, 1 when every sentence analysis fails, and 2 for invalid generated ELR or command/configuration errors. A successful process exit does not mean every sentence received a CBit draft; inspect the independent analysis and formatting statuses in the report.

## Segmentation behavior and current limits

Blank lines delimit paragraphs. Terminal punctuation is used for conservative sentence segmentation, with a small set of common abbreviations protected. The original source text is never rewritten, and every paragraph and sentence receives an absolute Unicode-code-point source span.

This is an initial deterministic segmenter, not a complete linguistic sentence-boundary detector. Ambiguous abbreviations, headings, tables, lists, references, and wiki markup need a later document-ingestion layer. A plain-text article export can be supplied with --input-file; this command does not fetch Wikipedia pages or preserve their full markup structure yet.

## Transfer and abstention policy

The ACE/ERG adapter preserves analyzer structures and alternatives in ELR. The CBit formatter consumes only parser-independent ELR roles and features. Semantic argument roles are assigned only through reviewed predicate-specific mappings; analyzer positions such as ARG1 and ARG2 are not universal semantic roles.

The current reviewed ACE/ERG mappings cover _chase_v_1 and _give_v_1. For event-variable features, the formatter recognizes only the ordinary ERG defaults `SF=prop` (declarative sentence force) and `MOOD=indicative` as safe-to-omit grammatical metadata. These defaults are not copied into `CBitInput`; they remain in ELR and receive `PRESERVED_IN_ELR` accounting entries. This is an explicit formatting policy, not silent feature deletion. Other sentence-force values (including questions and commands), non-default mood (including subjunctive), unknown values, and unrecognized features remain review conditions because the current Reasoning input has no matching fields. The current CBit formatter also supports only a conservative subset of event frames and explicit typed event links. Unsupported quantification/scope, negation, questions, aspect, modality, voice, unresolved references, unmapped arguments, and other unrepresented structures remain in ELR and produce review outcomes instead of inaccurate CBit drafts.

Grounded top-level qeq constraints are retained as explicitly marked handle-scope-only records. The formatter tolerates only that exact structural form; it does not interpret it as quantifier meaning or semantic scope.

A CBitInput is a formatting draft only. Parsing does not create a Proposition, Event, Evidence, Derivation, assessment, proof, or knowledge-status change. The application/Reasoning layer remains responsible for its own authorization and evidence policies.

## Module boundaries

- ace_pipeline.py: document segmentation, ACE process lifecycle, result collection, ELR document assembly, validation, report serialization, and CLI.
- ace_erg_adapter.py: ACE/ERG MRS → ELR conversion.
- elr.py: ELR document model and structural validation.
- elr_to_cbit.py: parser-independent ELR → current CBitInput formatting.
- english_to_cbit.py: legacy direct-MRS transfer prototype retained for compatibility and older tests; it is not the new end-to-end entry point.

The Reasoning-side CBitInput contract remains authoritative. This pipeline does not modify Reasoning interfaces.
