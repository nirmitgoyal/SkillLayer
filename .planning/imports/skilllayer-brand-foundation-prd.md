# Phase 08 PRD: SkillLayer Brand Foundation

## Source Inputs

- `AGENTS.md`
- `.planning/PROJECT.md`
- `.planning/ROADMAP.md`
- `.planning/STATE.md`
- `.planning/phases/08-skilllayer-brand-foundation/08-CONTEXT.md`
- `.planning/phases/08-skilllayer-brand-foundation/08-RESEARCH.md`
- `web/public/skilllayer/source/SkillLayer.svg`

## Outcome

SkillLayer has a single first-party brand contract for product name, default logo paths, favicon paths, technical disclosure naming, and enterprise override precedence. The canonical logo asset is treated as the source of truth, and future implementation can generate checked-in web derivatives without inventing another mark or falling back to Onyx defaults in primary demo chrome.

## Issues to Address

- Demos currently expose Onyx identity through default metadata, favicon, logo, and app-shell fallbacks before the user reaches the trust-packet value.
- Brand defaults are spread across metadata, logo rendering, static assets, enterprise settings, and Opal logo usage rather than centralized in one SkillLayer contract.
- The public product capitalization needs to be consistent: use `SkillLayer` in customer-visible UI and keep `skiLLLayer` only for repo/internal continuity where renaming would create unrelated churn.
- The first-party logo source must be portable. Implementation needs a reproducible derivative path from the committed source `web/public/skilllayer/source/SkillLayer.svg`, with `SKILLLAYER_SVG_PATH` reserved only for refreshing that source from an external design source.
- Enterprise white-label behavior must continue to override SkillLayer defaults without adding cache-busting to immutable static assets.

## Important Notes

- The canonical logo source is `web/public/skilllayer/source/SkillLayer.svg`. It is an SVG file with a `1254x1254` viewbox and embedded image data. Do not recreate, redraw, or substitute an alternate logo concept unless the user explicitly reopens logo exploration.
- Missing committed source or invalid SVG is a blocker for generation and check mode.
- Asset drift check failure means generated derivatives are stale; run `npm run brand:assets` and commit the updated outputs.
- If separate dark/logotype masters cannot be generated from the source SVG, deterministic fallback derivatives are acceptable only when the generator reports the limitation and the outputs are checked in.
- Store first-party defaults under `web/public/skilllayer/` for the first implementation pass instead of replacing legacy Onyx filenames in place.
- Customer/admin uploaded enterprise name and logo settings must win over SkillLayer defaults.
- `Powered by Onyx` is preliminarily allowed only in technical/admin/about/docs contexts that explain indexing, retrieval, diagnostics, or project history, and not in primary demo chrome.
- Phase 08 defines this allowlist boundary for Phase 09/10 leakage checks; it does not claim broad cleanup is done.
- The imported assignment asks for a before/after demo artifact before the full theme rollout. Treat that artifact as a gate before broad visual rollout, and keep the final demo-readiness pass in Phase 10.

## Implementation Strategy

1. Define a small brand contract module for default display name, technical disclosure name, favicon path, logo asset paths, and helper behavior such as custom logo detection.
2. Add a reproducible asset generation path that derives web-ready SVG, PNG, and ICO outputs from `web/public/skilllayer/source/SkillLayer.svg`.
3. Keep generated SkillLayer default asset URLs stable; apply cache-busters only to mutable uploaded enterprise logo URLs.
4. Wire server and runtime metadata defaults to the brand contract in a later implementation pass, while preserving enterprise override behavior.
5. Document the source-of-truth brand rules so later phases do not reintroduce Onyx-first chrome.

## Acceptance Criteria

1. The default customer-visible product name is `SkillLayer`.
2. The canonical logo path `web/public/skilllayer/source/SkillLayer.svg` is named in code-facing docs and used as the sole source for generated default assets.
3. The first-pass default asset target is `web/public/skilllayer/`.
4. Enterprise custom name/logo settings override SkillLayer defaults.
5. Static SkillLayer asset URLs are stable and do not receive upload-logo cache-busters.
6. Primary demo chrome has no dependency on Onyx logo, Onyx favicon, or Onyx title defaults once implementation is complete.
7. Technical disclosure copy can still say Onyx powers indexing/retrieval in allowlisted technical contexts.

## Tests

- Unit tests for brand helper defaults, enterprise override precedence, technical disclosure name, favicon path, logo asset paths, and stable static asset URLs.
- Unit tests for `DynamicMetadata` default title/favicon behavior once the brand contract is wired.
- Unit tests or component tests for default logo and folded-logo behavior, including fixed geometry and custom-logo override.
- Asset generator check mode proving checked-in derivatives are current with `web/public/skilllayer/source/SkillLayer.svg`.
- Manual or scripted render verification that the derived favicon/sidebar/app icon assets are legible at 16px, 24px, and 32px.

## Non-goals

- Do not rename the repository, package names, backend modules, or historical docs.
- Do not replace every Opal logo export as part of the first pass.
- Do not create fake skill cards, fake catalog breadth, or a marketing landing page.
- Do not implement runtime trust-packet behavior in this brand phase.
