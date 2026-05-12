# Lead Qualification Folder Contract

The v0.1 folder contains exactly five files:

```text
Lead_Qualification_Skill/
  README.md
  current_flow_audit.md
  skill_contract.json
  scenarios.json
  approval.md
```

No extra files are allowed in the folder. Real customer folders and ad hoc local fixtures should stay outside tracked source repositories. The committed `fixtures/lead-qualification/valid`, `fixtures/lead-qualification/invalid/pii`, and `fixtures/lead-qualification/invalid/bad-reference` folders are synthetic and exist for local verification.

## `skill_contract.json`

Required schema version: `lead_qualification_skill_contract.v0.1`.

Required skill version: `lead_qualification_skill.v0.1`.

Required registries:

- `fields`: `{ id, label, required }`
- `universities`: `{ id, display_name, aliases }`
- `room_types`: `{ id, label }`
- `budget_rules`: `{ id, label }`
- `actions`: `{ id, label, type }`, where `type` is one of `clarification`, `fallback`, `handoff`, `follow_up`, or `complete`
- `handoffs`: `{ id, label, owner }`
- `ambiguous_inputs`: `{ id, input, clarification_action_id }`
- `measurement_labels`: `{ id, label }`

IDs must be stable safe identifiers. Scenario references must point to these registries, and `ambiguous_inputs[].clarification_action_id` must point to an action.

## `scenarios.json`

Required schema version: `lead_qualification_scenarios.v0.1`.

Required top-level shape:

- `schema_version`
- `scenarios`, with 1 to 24 scenarios

Each scenario must include:

- `id`
- `title`
- `channel`, either `chat` or `voice`
- `class_tags`
- `source_summary_ids`
- `input_summary`
- `expected`

The `expected` object must include:

- `field_ids`
- `action_id`
- `measurement_label_ids`

The `expected` object may include `university_id`, `room_type_id`, `budget_rule_id`, `handoff_id`, and `ambiguous_input_id` when those facts are expected for the scenario.

The validator checks scenario matrix coverage for the closed class-tag set:

| Class tag | Minimum scenarios | Requires chat/voice parity |
|---|---:|---|
| `clear_complete` | 2 | No |
| `vague_university` | 2 | Yes |
| `misspelled_university` | 1 | No |
| `campus_ambiguity` | 1 | No |
| `multiple_universities` | 1 | No |
| `unknown_university` | 1 | No |
| `missing_room_type` | 2 | Yes |
| `room_type_synonym` | 1 | No |
| `missing_budget` | 1 | No |
| `invalid_budget` | 2 | Yes |
| `third_party_contact` | 1 | No |
| `non_english_or_accented` | 1 | No |
| `abandoned_flow` | 1 | No |
| `duplicate_lead` | 2 | Yes |
| `conflicting_facts_across_turns` | 2 | Yes |
| `human_fallback` | 2 | Yes |

Required parity classes are `vague_university`, `missing_room_type`, `invalid_budget`, `duplicate_lead`, `conflicting_facts_across_turns`, and `human_fallback`. Each parity group must contain exactly one `chat` scenario and one `voice` scenario with the same `parity_group_id`, matching class tags, and matching expected outcome.

## `current_flow_audit.md`

This file carries sanitized source summaries, not raw transcripts. Scenario `source_summary_ids` must refer to exact IDs declared in the audit table.

## `approval.md`

`approval.md` owns the content lock. Its content-lock table includes all five files:

- `README.md`
- `current_flow_audit.md`
- `skill_contract.json`
- `scenarios.json`
- `approval.md`

The content-lock value is a normalized SHA-256 hash. For the `approval.md` self-hash rule, the SHA-256 cell for the `approval.md` row is blanked before hashing so the file can lock itself.

The current proof accepts `Approval state: draft`. Blocked or unknown states block approval until review resolves them.

## Agent Skills Package Wrapper

The five-file `Lead_Qualification_Skill/` contract remains the legacy validation fixture for lead-qualification folder content. Milestone 2 also validates Agent Skills folder and ZIP packages before SkillLayer creates or updates a private GitHub PR.

The Agent Skills-compatible package name is lowercase and hyphenated:

```text
lead-qualification-skill/
  SKILL.md
  resources/
    lead-qualification-policy.md
```

The ZIP package must contain exactly that single folder root:

```text
lead-qualification-skill.zip
  lead-qualification-skill/
    SKILL.md
    resources/
      lead-qualification-policy.md
```

`SKILL.md` frontmatter must use `name: lead-qualification-skill`. SkillLayer may still display `Lead_Qualification_Skill` as the user-facing name in the Skills tab.

In the private repo, packages live under `skills/`:

```text
skills/lead-qualification-skill/
```

Each company has one private skills repo. This repo uses only the synthetic local example `skilllayer-synthetic/private-skills`; real customer repo names and real customer packages stay outside tracked source by default.

User review, edits, commits, and pushes happen in the private GitHub repo or local Git tooling outside SkillLayer. SkillLayer does not render raw package contents, diffs, or folder editor controls in the Milestone 2 Skills tab.
