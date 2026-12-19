Eru English -> CBit prototype (alpha)
=====================================

WHAT IT DOES
- Uses ACE + a compiled DELPH-IN grammar (normally ERG) through PyDelphin.
- Retrieves multiple parse candidates.
- Preserves the complete SimpleMRS string for each parse.
- Converts MRS to a readable DMRS graph summary.
- Attempts a conservative CBit draft only when there is exactly one clear
  lexical event predicate and its ARG1/ARG2 participants can be resolved.
- Writes structured JSON so the next transfer-engine iteration can inspect it.

WHAT IT DOES NOT DO YET
This is not a complete English-to-CBit translator. It does not yet reliably
transfer tense, aspect, negation, quantifiers, recipient/source/location roles,
properties, relative clauses, conditionals, coordination, content clauses,
pronoun antecedents, or ambiguity across readings. It abstains when its simple
heuristic cannot resolve a participant. It does not train on the 100 examples.

INSTALL
1. Install ACE and obtain/compile an ERG grammar image (.dat) separately.
2. Install PyDelphin in your Python environment:
      python3 -m pip install pydelphin
3. Put eru_translate.py somewhere convenient.

RUN
    python3 eru_translate.py "Tom gave Anna a book." --grammar /path/to/erg.dat

If ACE is not on PATH:
    python3 eru_translate.py "Cats sleep." --grammar /path/to/erg.dat --ace /path/to/ace

Save the full result:
    python3 eru_translate.py "Cats sleep." --grammar /path/to/erg.dat --json cats.json

The output is intentionally verbose: inspect the MRS and DMRS before trusting a
CBit draft. The draft is not validated against the complete linguistic meaning.

NEXT DEVELOPMENT STEP
Build explicit, testable MRS/DMRS -> CBit transfer rules from confirmed rulebook
conventions and non-hold-out examples. Keep proposed [P]/NEEDS REVIEW conventions
separate. Add rule-level provenance and tests. Never use Hold-out=Yes rows for
rule extraction or tuning.
