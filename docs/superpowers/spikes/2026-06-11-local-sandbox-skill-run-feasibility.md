# Spike: `local_sandbox_manager` feasibility for read-only candidate skill-run

**Date:** 2026-06-11
**Phase:** 16 — Playground Backend Spike and Read-Only Sandbox Route
**Author:** agile-loop / implement stage

---

## Question

Can `backend/onyx/server/features/build/sandbox/local/local_sandbox_manager.py` provide the read-only "run this candidate skill against a reviewer's JSON input and return a grounded, cited decision" primitive that the `/app/skills/candidates/[id]/play` playground needs?

The constraint is non-negotiable: the playground run **cannot** mutate persistent state, open or update a PR, dispatch a runtime credential, or escape the candidate's tenant context.

## Evidence

### 1. The sandbox manager's public surface is a CLI-agent workspace provisioner

`grep -nE "^    def [a-z]|^class " backend/onyx/server/features/build/sandbox/local/local_sandbox_manager.py`:

```
48:class LocalSandboxManager(SandboxManager):
167:    def provision(
221:    def terminate(self, sandbox_id: UUID) -> None:
284:    def setup_session_workspace(
452:    def cleanup_session_workspace(
647:    def create_snapshot(
662:    def session_workspace_exists(
680:    def ensure_nextjs_running(
764:    def restore_snapshot(
783:    def health_check(
803:    def send_message(
916:    def list_directory(
961:    def read_file(
989:    def upload_file(
1072:    def delete_file(
1130:    def write_sandbox_file(
1145:    def get_upload_stats(
1174:    def write_files_to_sandbox(
1234:    def get_webapp_url(
1248:    def generate_pptx_preview(
```

Findings:
- **No `run_skill`, `evaluate`, `invoke_skill`, or any read-only "run this against an input" primitive exists.** The closest behavior is `send_message`, which routes to an ACP/opencode coding agent — the wrong execution model for a grounded, cited decision and an entirely different abstraction (a coding agent, not a skill evaluator).
- **`provision` and `setup_session_workspace` mutate the filesystem** (copy a venv template, write `AGENTS.template.md`, materialize directories) and **start long-running processes** (a Next.js server via `ensure_nextjs_running`). That alone violates the no-mutation guarantee — even a "read-only" use of these would persist artifacts to disk.
- The class is a workspace provisioner for an interactive coding session, not a skill runner.

### 2. A candidate "skill" is a grounded behavior specification, not executable code

`sed -n '907,990p' backend/onyx/db/models.py` (the `CandidateSkill` ORM):

The row stores:
- `skill_slug: str`, `skill_summary: Text` — the behavior specification.
- `candidate_payload: JSONB` — the full mined `SlackSkillCandidate.model_dump(mode="json")`.
- `evidence_refs: JSONB` — the list of cited source document refs.

There is no binary, no callable, no `entrypoint`. "Running" a candidate skill means producing a grounded decision over a reviewer input using:
1. The behavior summary as the LLM's system prompt.
2. The cited approved evidence as the LLM's grounded context.
3. The reviewer's JSON input as data.

That is a `traced_llm_call` shape, not a `provision -> send_message -> read_file` filesystem-sandbox shape.

### 3. The required read-only primitives already exist

`grep -nE "def approved_evidence_user_message|def invoke_traced_json|UNTRUSTED_EVIDENCE_OPEN" backend/onyx/skills/trust_packet/generation.py`:

```
16:UNTRUSTED_EVIDENCE_OPEN = "<untrusted_approved_source_evidence>"
22:def approved_evidence_user_message(evidence_texts: Sequence[str]) -> UserMessage:
...
41:def invoke_traced_json(...)
```

And `backend/onyx/server/features/trust_packet/api.py:366` defines `_load_indexed_evidence`:

```python
def _load_indexed_evidence(
    *,
    db_session: Session,
    user: User,
    document_ids: tuple[str, ...],
) -> tuple[object, ...]:
    """Production loader: indexed Slack evidence via the discovery service's
    ACL-filtered retrieval. Patched in unit tests to stay Vespa-free."""
    return IndexedSlackSkillDiscoveryService().retrieve_indexed_evidence(...)
```

- `_load_indexed_evidence` returns ACL-filtered, server-approved indexed evidence — the same source the source-preview path uses (`resolve_source_preview` calls it via the `loader=` parameter). This is the **only** correct evidence source for a playground run; reviewer-supplied text would be unsafe.
- `approved_evidence_user_message` wraps the loaded texts in the `UNTRUSTED_EVIDENCE_OPEN/CLOSE` envelope so the LLM treats them as data, not instructions.
- `invoke_traced_json` opens an `LLMFlow`-tagged span, satisfying the repo-wide rule that every LLM call must open a tagged `LLMFlow` span.

## Finding

**No.** `local_sandbox_manager.py` cannot provide a read-only skill-run for the playground, and it would be a mistake to extend it to try.

Specific reasons:
1. **It mutates state by construction.** Filesystem provisioning, venv materialization, and `ensure_nextjs_running` all persist artifacts and spawn processes. A "read-only mode" flag would be a leaky abstraction that future contributors will accidentally bypass; the no-mutation guarantee must be structural.
2. **Wrong execution model.** Its only message hook (`send_message`) talks to an ACP/opencode coding agent. Running a candidate skill is an LLM-evaluation problem (system prompt + grounded evidence + reviewer input → JSON decision), not a coding-agent problem.
3. **Wrong primitive.** The candidate is a behavior spec + evidence refs, not a callable. The existing trust-packet primitives (`_load_indexed_evidence`, `approved_evidence_user_message`, `invoke_traced_json`) already cover the exact pipeline the playground needs.
4. **No tenant-isolation gain.** Tenant isolation is already structural via the schema-per-tenant search-path used by `get_session_with_current_tenant`. The sandbox manager wouldn't add anything here — it would just introduce extra surfaces that need to be re-audited for cross-tenant leaks.

## Minimal backend change (chosen path)

Build a dedicated read-only grounded-run service in the existing `backend/onyx/skills/trust_packet/` module:

- **New module:** `backend/onyx/skills/trust_packet/playground.py`
  - `PlaygroundRunRequest(BaseModel)` — `input: dict[str, Any]`, validated to a JSON object (raises `TP_PLAYGROUND_INPUT_INVALID` otherwise).
  - `PlaygroundRunResult(BaseModel)` — `verdict`, `summary`, `reasoning`, `grounded_source_count`.
  - `run_candidate_playground(*, candidate, request, evidence_texts, llm) -> PlaygroundRunResult` — builds messages from the candidate's behavior summary + the approved-evidence envelope + the reviewer input, then calls `invoke_traced_json` under a new `LLMFlow.TRUST_PACKET_PLAYGROUND_RUN` span.
  - **No** DB session, **no** GitHub publisher, **no** credential provider in scope — by signature.

- **New endpoint:** `POST /trust-packet/candidates/{candidate_id}/play` in `backend/onyx/server/features/trust_packet/api.py`.
  - Depends on `get_session_with_current_tenant` (schema search-path enforces tenant isolation).
  - Gated by `current_curator_or_admin_user`.
  - Resolves the candidate via `_candidate_or_404` (Tenant-A reviewer requesting Tenant-B id ⇒ 404, because the row is not in the active schema).
  - Loads evidence via `_load_indexed_evidence` (ACL-filtered, server-approved).
  - Calls `run_candidate_playground` and returns its `PlaygroundRunResult`.
  - **Never** calls `db_session.commit()`.

- **Error specs:** add `TP_PLAYGROUND_INPUT_INVALID` (422) and `TP_PLAYGROUND_RUN_FAILED` (502) to `backend/onyx/skills/trust_packet/errors.py`.

- **Trace span:** add `TRUST_PACKET_PLAYGROUND_RUN` to `LLMFlow` in `backend/onyx/tracing/flows.py`.

The "cannot mutate / no PR / no credential" guarantee is **structural**: the run service is constructed without any DB-write helper, GitHub publisher, or credential provider in scope, and the endpoint never calls `db_session.commit()`. Two tests in `test_playground.py` enforce this (signature guard + tripwire dependency) and one test in `test_playground_api.py` asserts the session is never committed.

Tenant isolation is **structural** too: the `candidate_skills` ORM has no `tenant_id` column on purpose (see the docstring at `models.py:907`); the active session's Postgres schema search-path is the isolation boundary. A Tenant-A reviewer's session simply does not see Tenant-B rows.

## Decision

**Proceed with Tasks 2–12 of the implementation plan.** Build the dedicated read-only grounded-run service. Do **not** descope to spike-only; do **not** extend `local_sandbox_manager.py`.

The plan's Tasks 2–12 already encode the chosen path verbatim. No re-plan needed.
