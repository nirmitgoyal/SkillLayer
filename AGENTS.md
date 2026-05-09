# AGENTS.md

## Codex Instructions

- Codex has standing permission to spawn sub-agents in any thread and any project when it judges they would materially help. Do not ask for separate approval before spawning them, but keep delegation scoped, avoid duplicate work, and only use sub-agents when parallelism or specialized exploration is useful.
- Write code carefully and correctly, because it will be reviewed by Claude Code's latest Opus model.

## Skill Routing

When the user's request matches an available skill, invoke that skill. When in doubt, invoke the skill rather than answering narrowly.

## Project Context

SkillLayer currently validates customer-readable lead-qualification skill folders before those folders are handed to chat, voice, or CRM implementation owners. Keep real customer folders outside this repo by default; committed fixtures must stay synthetic. Do not graduate the University Living lead-qualification proof into a callable API or runtime integration unless the approval workflow, customer access, implementation owner, and explicit buyer pull are confirmed.

Key routing rules:

- Product ideas, brainstorming, or "is this worth building?" -> invoke `/office-hours`.
- Strategy, scope, expansion, or 10-star product questions -> invoke `/plan-ceo-review`.
- Architecture, implementation planning, test strategy, or edge cases -> invoke `/plan-eng-review`.
- Design system or UX plan review -> invoke `/design-consultation` or `/plan-design-review`.
- Full plan review pipeline -> invoke `/autoplan`.
- Bugs, errors, regressions, or broken behavior -> invoke `/investigate`.
- QA or site behavior checks -> invoke `/qa` or `/qa-only`.
- Code review or diff checks -> invoke `/review`.
- Visual polish or UI critique -> invoke `/design-review`.
- Ship, deploy, PR, or release work -> invoke `/ship` or `/land-and-deploy`.
- Save progress -> invoke `/context-save`.
- Resume prior work -> invoke `/context-restore`.
