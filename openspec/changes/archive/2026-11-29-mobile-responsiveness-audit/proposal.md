# Proposal

## Why

The publicinformation.ie webapp must have all of its functions visible and usable on a mobile device. A Lighthouse mobile-preset audit of every login-free public route found that, while pages load quickly (Performance 100) and are SEO-friendly (SEO 100), every page has touch targets that are too small for reliable mobile use (`target-size = 0` on all 12 audited pages), images lack explicit width/height (`unsized-images` on all pages), and most pages have visible-label / accessible-name mismatches. One page (`/account/new/`) also suffers cumulative layout shift (CLS 0.49). These are mobile usability and accessibility gaps that prevent the goal of "all functions visible and usable on a mobile device."

## What Changes

- Add Lighthouse mobile audit tooling: `scripts/audit-mobile.mjs` plus the `pnpm audit:mobile` script (`lighthouse` devDependency), with documentation in `docs/MOBILE_RESPONSIVENESS_AUDIT.md`.
- Remediate the mobile issues surfaced by the audit across the public frontend: ensure adequate touch-target size and spacing on all pages, add explicit `width`/`height` to images, fix visible-label / accessible-name mismatches, and eliminate layout shift on `/account/new/`.
- Capture the audit findings and remediation requirements in this OpenSpec change (proposal, spec, design, tasks).

## Capabilities

### New Capabilities

- `ui/mobile-responsiveness`: Defines requirements that every login-free public page meets mobile usability criteria — sufficient touch-target size/spacing, sized images (no layout shift as they load), matching visible labels and accessible names, and no disruptive cumulative layout shift. Each requirement is verifiable on a mobile viewport (Lighthouse mobile preset or equivalent device emulation).

### Modified Capabilities

- None. (`site-content` covers static page copy, not mobile behavior; no requirement there changes.)

## Impact

- `frontend/styles/` (SCSS) and `frontend/javascript/components/` for the touch-target, image-sizing, label, and layout-shift fixes.
- `frontend/package.json` (+ `lighthouse` devDependency), `scripts/audit-mobile.mjs`, `docs/MOBILE_RESPONSIVENESS_AUDIT.md` for audit tooling.
- `openspec/changes/mobile-responsiveness-audit/` for this change's planning artifacts.
- No public API changes, no breaking changes.
