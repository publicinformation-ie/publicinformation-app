#!/usr/bin/env node
/**
 * Summarise Lighthouse reports written by scripts/audit-mobile.mjs as one
 * table: performance, accessibility, CLS, the mobile threshold audits and any
 * failing accessibility audit ids.
 *
 * By default it keeps the newest report per requested URL in
 * reports/mobile-audit/. Pass --since <epoch-seconds> to limit it to one run
 * (e.g. `date +%s` captured before `pnpm audit:mobile`).
 *
 * Usage:
 *   node scripts/summarize-mobile-audit.mjs [reportDir] [--since <epoch>]
 */

import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

const args = process.argv.slice(2)
let since = 0
const sinceIdx = args.indexOf('--since')
if (sinceIdx !== -1) {
  since = Number(args[sinceIdx + 1]) * 1000
  args.splice(sinceIdx, 2)
}
const dir = args[0] || join(process.cwd(), 'reports', 'mobile-audit')

const newest = new Map()
for (const f of readdirSync(dir).filter((f) => f.endsWith('.report.json'))) {
  const p = join(dir, f)
  const mtime = statSync(p).mtimeMs
  if (mtime < since) continue
  const report = JSON.parse(readFileSync(p, 'utf8'))
  const key = report.requestedUrl
  if (!newest.has(key) || newest.get(key).mtime < mtime) {
    newest.set(key, { mtime, report })
  }
}

const score = (audits, id) => {
  const a = audits[id]
  if (!a) return 'n/a'
  if (a.score === null) return a.scoreDisplayMode // e.g. notApplicable
  return a.score === 1 ? 'pass' : `FAIL ${a.score}`
}

const rows = [...newest.values()].map(({ report }) => {
  const a = report.audits
  const a11yIds = new Set(
    report.categories.accessibility.auditRefs.map((r) => r.id)
  )
  const a11yFails = Object.values(a)
    .filter(
      (x) =>
        a11yIds.has(x.id) &&
        x.score !== null &&
        x.score < 1 &&
        ['binary', 'numeric'].includes(x.scoreDisplayMode)
    )
    .map((x) => x.id)
  const requested = new URL(report.requestedUrl).pathname
  const final = new URL(report.finalDisplayedUrl || report.finalUrl).pathname
  return {
    route: final === requested ? requested : `${requested} -> ${final}`,
    perf: Math.round(report.categories.performance.score * 100),
    a11y: Math.round(report.categories.accessibility.score * 100),
    cls: a['cumulative-layout-shift'].numericValue.toFixed(3),
    target: score(a, 'target-size'),
    unsized: score(a, 'unsized-images'),
    labelName: score(a, 'label-content-name-mismatch'),
    viewport: score(a, 'meta-viewport'),
    a11yFails: a11yFails.join(' ')
  }
})

if (!rows.length) {
  console.error(`No reports found in ${dir}`)
  process.exit(1)
}
rows.sort((x, y) => x.route.localeCompare(y.route))
console.table(rows)
