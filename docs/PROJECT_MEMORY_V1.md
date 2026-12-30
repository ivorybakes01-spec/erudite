# Project Memory v1

Project continuity is a typed layer over Memory Core. It does not guess which
project a message concerns: callers explicitly create a project and explicitly
attach each update, unresolved question, or next step to its project ID.

## API

- `ProjectMemory(store)`
- `create_project(title, source=..., origin=..., epistemic_status=...)`
- `add_update(project_id, content, source=..., origin=..., epistemic_status=...)`
- `add_open_question(...)`
- `add_next_step(...)`
- `add_correction(project_id, corrected_memory_id, content, source=...)`
- `suggest_projects(query, limit=...)` (candidate retrieval only)
- `context(project_id)`

The returned `ProjectContext` groups the project root, updates, open questions,
next steps, and corrections. A correction is a new record linked to both its
project and the earlier entry it corrects; the original is never overwritten.
Corrections default to TOLD / REPORTED and do not automatically adjudicate the
corrected record. Membership is represented in both directions through related
memory IDs and explicit project tags. The context reader checks those links.

## Epistemic safeguards

New project entries default to TOLD / REPORTED. A next step is a recorded
intention, not proof that the step was completed. An open question is not
silently answered or removed when a later update is added. Historical changes
remain available through the Memory Core event ledger. Archiving a project
prevents new entries and hides it from active context; it does not delete history.

## Limits

This layer does not automatically classify conversational messages, infer
project membership, decide that a task is complete, resolve competing updates,
or generate summaries. Candidate search is lexical and never selects a project.
The caller must explicitly choose the project ID and entry type. A correction
must target a record already linked to the same project.
