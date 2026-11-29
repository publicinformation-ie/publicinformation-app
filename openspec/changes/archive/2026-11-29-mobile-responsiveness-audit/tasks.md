# Tasks

## 1. Global minimum touch-target size

- [x] 1.1 Add a global SCSS rule enforcing a minimum touch-target size (e.g. 44×44 px) with adequate spacing on all interactive elements (buttons, links, form controls) and verify the rule compiles with `pnpm lint`
- [x] 1.2 Apply the rule across `frontend/styles/` so every login-free public page passes Lighthouse `target-size`, and verify by re-running `pnpm audit:mobile` on all public routes (`target-score` = 1 on each)

## 2. Explicit image dimensions

- [x] 2.1 Add explicit `width` and `height` attributes to every `` on public pages (or `width:100%;height:auto` with intrinsic dimensions where known), verifying against `frontend/javascript/components/` templates
- [x] 2.2 Confirm `unsized-images` score = 1 on all public pages by re-running `pnpm audit:mobile`

## 3. Visible-label / accessible-name alignment

- [x] 3.1 Fix visible-label / accessible-name mismatches on public pages (adjust `aria-label`, `aria-labelledby`, or `<label>` association without changing visible text), focused on forms and buttons/components
- [x] 3.2 Confirm `label-content-name-mismatch` score = 1 on all public pages by re-running `pnpm audit:mobile`

## 4. Layout shift on /account/new/

- [x] 4.1 Eliminate cumulative layout shift on `/account/new/` by reserving space for late-injected content (minimum heights or fade-in transitions), per design decision 4
- [x] 4.2 Confirm `cumulative-layout-shift` below 0.25 on `/account/new/` by re-running `pnpm audit:mobile`

## 5. documents/search accessibility

- [x] 5.1 Add an associated `<label>` to the `<select>` on `/documents/search/` and fix heading order / accessibility-tree issues flagged by Lighthouse
- [x] 5.2 Confirm Accessibility score returns to ≥ 95 on `/documents/search/` by re-running `pnpm audit:mobile`

## 6. Final verification

- [x] 6.1 Re-run `pnpm audit:mobile` against all public routes and confirm every page meets the spec thresholds (touch targets, unsized images, label-name match, CLS, viewport)
- [x] 6.2 Run `pnpm lint` and `ruff check` to confirm no lint regressions from the frontend changes
- [x] 6.3 Document any remaining mobile findings in `docs/MOBILE_RESPONSIVENESS_AUDIT.md` if new pages or routes surface

## Workflow follow-up

- Once implementation is complete and verified, run `openspec archive mobile-responsiveness-audit` to finalize the change per the project's review requirements.
