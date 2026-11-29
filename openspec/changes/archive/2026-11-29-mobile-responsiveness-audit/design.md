# Design

## Context

- The mobile audit tooling is in place: `lighthouse` (devDependency), `scripts/audit-mobile.mjs`, the `pnpm audit:mobile` script, and `docs/MOBILE_RESPONSIVENESS_AUDIT.md` (see proposal.md - Why).
- Audit ran against the dev stack (Django on localhost:8000, Vite assets on localhost:5173) over every login-free public route.
- Findings (spec `ui/mobile-responsiveness`): touch targets too small on all 12 pages (`target-size = 0`), images lack explicit `width`/`height` on all pages (`unsized-images`), visible-label / accessible-name mismatch on 11 pages (`label-content-name-mismatch`), CLS 0.49 on `/account/new/`, and `documents/search/` additionally fails `select-name`, `heading-order`, `agent-accessibility-tree` (accessibility: 89).
- Frontend is Vite + Vue 3 with SCSS under `frontend/styles/` and components under `frontend/javascript/components/`; Django templates feed the frontend via manifest tags.
- Dev-server-only artifacts (console errors, cache lifetimes, latency, network dependency tree) are out of scope — they vanish in production.

## Goals / Non-Goals

**Goals:**
- Make every login-free public page pass the mobile usability criteria in spec `ui/mobile-responsiveness` under a Lighthouse mobile-preset audit:
  - `target-size` score = 1 (adequate touch-target size and spacing)
  - `unsized-images` score = 1 (explicit `width`/`height` on images)
  - `label-content-name-mismatch` score = 1 (visible labels match accessible names)
  - `cumulative-layout-shift` below 0.25 on `/account/new/`
  - `meta-viewport` score = 1 (valid viewport meta tag)
- Keep Performance ≥ 90 and Accessibility ≥ 90 on all public pages.

**Non-Goals:**
- Login-required routes (make-request, project, account settings, letter, proof, moderation, etc.) — explicitly out of scope per the request.
- Fixing dev-server-only audit artifacts (console errors, cache, latency, network tree) — not present in production.
- Introducing a new CSS framework or design-system overhaul; fixes stay within existing SCSS/Vue component structure.

## Decisions

### 1. Fix via existing SCSS + Vue components, no new framework
**Rationale:** The frontend already uses SCSS with Bootstrap as the component base; adding a framework would be a larger change than the findings warrant. Targeted SCSS rules (min touch-target size, image aspect-ratio preservation) and Vue template edits (explicit img dimensions, label associations) cover all findings.
**Alternatives considered:**
- Tailwind / utility-first: rejected — would require a new build dependency and a broader refactor.
- PostCSS plugin for touch-target enforcement: rejected — adds runtime complexity for a static rule expressible in SCSS.

### 2. Enforce a minimum touch-target size globally via SCSS
**Rationale:** `target-size` failed on all 12 pages, so a global rule (e.g., min 44×44 px touch area with adequate spacing on interactive elements) is more efficient than per-component fixes.
**Alternatives considered:** Per-component padding fixes — rejected, inconsistent and easy to miss new components.

### 3. Add explicit `width`/`height` to images at the template/component level
**Rationale:** `unsized-images` failed on all pages; this is a markup fix, not CSS. `width`/`height` lets the browser reserve layout space, which also helps CLS.
**Alternatives considered:** CSS `aspect-ratio` alone — rejected; it doesn't satisfy Lighthouse's `unsized-images` audit, which checks for explicit HTML attributes.

### 4. Fix `/account/new/` CLS by reserving space for late-injected content
**Rationale:** CLS 0.49 indicates content shifts after load (likely form/intro content injected by JS). Reserve minimum heights or set `visibility`/`opacity` transitions so nothing jumps.
**Alternatives considered:** `content-visibility` — rejected; doesn't address the specific shift culprits flagged by `cls-culprits-insight`.

## Risks / Trade-offs

[Global min touch-target may enlarge some desktop UI] → Mitigation: scope the rule to interactive elements only and verify desktop layouts still look intended at common breakpoints.

[Image `width`/`height` values may distort if aspect ratios differ from source] → Mitigation: use the image's intrinsic dimensions where known; pair with `object-fit`/`width:100%;height:auto` patterns where dimensions can't be predetermined.

[Label/accessible-name fixes could change visible text] → Mitigation: keep visible text unchanged; adjust `aria-label`, `aria-labelledby`, or `<label>` association instead.

[Not all public pages could be audited — no published requests in dev DB] → Mitigation: request pages (`/request/<slug>/`) are login-free and should be added to `scripts/audit-mobile.mjs` `DEFAULT_PATHS` once a sample request exists in a test/staging DB; re-run `pnpm audit:mobile` to confirm.

## Migration Plan

Deploy frontend SCSS/Vue changes with the next regular deploy; no database migrations, no API changes, no breaking changes. Rollback is a simple revert of the frontend commit if any mobile regression appears.

## Open Questions

None. All decisions are resolvable from the audit findings and existing frontend structure; no question would change the specs, approach, or task breakdown.
