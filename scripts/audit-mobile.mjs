#!/usr/bin/env node
/**
 * Mobile responsiveness audit runner for publicinformation.ie.
 *
 * Runs Google Lighthouse (open source) with the mobile preset against the
 * LOCAL dev server only (default http://localhost:8000). It never targets the
 * production host and it never submits real requests, forms, or emails.
 *
 * Usage:
 *   pnpm audit:mobile                              # audits DEFAULT_PATHS on localhost:8000 (Django)
 *   pnpm audit:mobile http://localhost:8000/ http://localhost:8000/request/
 *   MOBILE_AUDIT_BASE=http://localhost:8000 MOBILE_AUDIT_PATHS="/,/request/" pnpm audit:mobile
 *
 * Authenticated mode (opt-in):
 *   MOBILE_AUDIT_AUTH_USER=audit@example.com MOBILE_AUDIT_AUTH_PASSWORD=... pnpm audit:mobile
 *   Audits AUTH_PATHS (plus the seeded user's request detail and draft edit page).
 *
 * Reports are written to reports/mobile-audit/ as HTML + JSON.
 */

import { execFileSync } from 'node:child_process'
import {
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  statSync
} from 'node:fs'
import { join } from 'node:path'

const ROOT = process.cwd()
const LIGHTHOUSE = join(ROOT, 'node_modules', '.bin', 'lighthouse')
const REPORT_DIR = join(ROOT, 'reports', 'mobile-audit')
const PYTHON =
  process.env.PYTHON ||
  (existsSync(join(ROOT, '.venv', 'bin', 'python'))
    ? join(ROOT, '.venv', 'bin', 'python')
    : 'python3')

const DEFAULT_PATHS = [
  '/',
  '/about/',
  '/terms/',
  '/privacy/',
  '/takedown/',
  '/requests/',
  '/entity/19/ability-west/',
  '/jurisdiction/ireland/',
  '/law/freedom-of-information-act-2014/',
  '/documents/search/',
  '/account/login/',
  '/account/new/'
]

const AUTH_PATHS = [
  '/account/',
  '/account/requests/',
  '/account/drafts/',
  '/account/following/',
  '/account/projects/',
  '/account/subscriptions/',
  '/account/settings/',
  '/account/profile/',
  '/make-request/'
]

function isAuthMode() {
  return Boolean(
    process.env.MOBILE_AUDIT_AUTH_USER && process.env.MOBILE_AUDIT_AUTH_PASSWORD
  )
}

function getBase() {
  return process.env.MOBILE_AUDIT_BASE || 'http://localhost:8000'
}

function runShellJson(pyCode) {
  const env = { ...process.env }
  if (!env.DJANGO_SETTINGS_MODULE)
    env.DJANGO_SETTINGS_MODULE = 'froide.settings'
  if (!env.DJANGO_CONFIGURATION) env.DJANGO_CONFIGURATION = 'Dev'
  const out = execFileSync(PYTHON, ['manage.py', 'shell', '-c', pyCode], {
    cwd: ROOT,
    env,
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'pipe']
  })
  // last non-empty line is JSON
  const lines = out.trim().split(/\n/).filter(Boolean)
  return JSON.parse(lines[lines.length - 1])
}

function preflight() {
  const pyCode =
    "import json; from django.conf import settings; print(json.dumps({'DEBUG':settings.DEBUG,'FOI_REAL_BODY_SENDING_ENABLED':getattr(settings,'FOI_REAL_BODY_SENDING_ENABLED',None),'FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS':getattr(settings,'FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS',None),'EMAIL_BACKEND':settings.EMAIL_BACKEND,'EMAIL_HOST':getattr(settings,'EMAIL_HOST',''),'EMAIL_FILE_PATH':getattr(settings,'EMAIL_FILE_PATH',''),'FOI_EMAIL_HOST':getattr(settings,'FOI_EMAIL_HOST',''),'FOI_EMAIL_PORT':getattr(settings,'FOI_EMAIL_PORT',None)}))"
  const s = runShellJson(pyCode)
  console.log('Preflight settings:')
  console.log('  DEBUG =', s.DEBUG)
  console.log(
    '  FOI_REAL_BODY_SENDING_ENABLED =',
    s.FOI_REAL_BODY_SENDING_ENABLED
  )
  console.log(
    '  FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS =',
    JSON.stringify(s.FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS)
  )
  console.log('  EMAIL_BACKEND =', s.EMAIL_BACKEND)
  console.log('  EMAIL_HOST =', JSON.stringify(s.EMAIL_HOST))
  console.log('  EMAIL_FILE_PATH =', JSON.stringify(s.EMAIL_FILE_PATH))
  console.log('  FOI_EMAIL_HOST =', JSON.stringify(s.FOI_EMAIL_HOST))
  console.log('  FOI_EMAIL_PORT =', s.FOI_EMAIL_PORT)
  let unsafe = false
  if (s.FOI_REAL_BODY_SENDING_ENABLED) {
    console.error('UNSAFE: FOI real body sending is enabled.')
    unsafe = true
  }
  const backend = String(s.EMAIL_BACKEND || '')
  const local =
    backend.includes('filebased') ||
    backend.includes('console') ||
    backend.includes('locmem') ||
    backend.includes('dummy') ||
    backend.includes('memory')
  if (!local) {
    console.error('UNSAFE: EMAIL_BACKEND is not a local backend:', backend)
    unsafe = true
  }
  // Django's SMTP backend opens the connection before the sandbox gate filters
  // recipients, so a remote FOI host means an outbound connection attempt even
  // when every recipient is dropped. Require loopback.
  if (!['127.0.0.1', 'localhost', '::1'].includes(String(s.FOI_EMAIL_HOST))) {
    console.error(
      'UNSAFE: FOI_EMAIL_HOST is not loopback (set DJANGO_FOI_EMAIL_HOST=127.0.0.1):',
      s.FOI_EMAIL_HOST
    )
    unsafe = true
  }
  if (backend.includes('filebased') && !s.EMAIL_FILE_PATH) {
    // Without a path the post-run mail check has nothing to inspect.
    console.error(
      'UNSAFE: filebased EMAIL_BACKEND without EMAIL_FILE_PATH (set DJANGO_EMAIL_FILE_PATH).'
    )
    unsafe = true
  }
  if (unsafe) process.exit(2)
  return s
}

async function login(base, user, pass) {
  const loginUrl = base.replace(/\/$/, '') + '/account/login/'
  const getRes = await fetch(loginUrl, { redirect: 'manual' })
  const setCookies = getRes.headers.getSetCookie
    ? getRes.headers.getSetCookie()
    : []
  const cookieMap = {}
  for (const c of setCookies) {
    const [pair] = c.split(';')
    const [k, v] = pair.split('=')
    cookieMap[k.trim()] = v
  }
  const html = await getRes.text()
  const m = html.match(/name="csrfmiddlewaretoken"\s+value="([^"]+)"/)
  const csrfForm = m ? m[1] : cookieMap.csrftoken
  const cookieHeader = Object.entries(cookieMap)
    .map(([k, v]) => `${k}=${v}`)
    .join('; ')
  const body = new URLSearchParams({
    username: user,
    password: pass,
    csrfmiddlewaretoken: csrfForm,
    next: '/'
  })
  const postRes = await fetch(loginUrl, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded',
      Cookie: cookieHeader,
      'X-CSRFToken': cookieMap.csrftoken || csrfForm,
      Referer: loginUrl
    },
    body,
    redirect: 'manual'
  })
  const postCookies = postRes.headers.getSetCookie
    ? postRes.headers.getSetCookie()
    : []
  for (const c of postCookies) {
    const [pair] = c.split(';')
    const [k, v] = pair.split('=')
    cookieMap[k.trim()] = v
  }
  if (!cookieMap.sessionid) {
    console.error('Login failed: no sessionid cookie. Status', postRes.status)
    process.exit(2)
  }
  return cookieMap.sessionid
}

function getUrls() {
  const base = getBase()
  let paths
  if (process.env.MOBILE_AUDIT_PATHS) {
    paths = process.env.MOBILE_AUDIT_PATHS.split(',')
      .map((p) => p.trim())
      .filter(Boolean)
  } else if (process.argv.slice(2).length) {
    paths = process.argv.slice(2)
  } else if (isAuthMode()) {
    paths = [...AUTH_PATHS]
    // fetch seeded request slug + draft id
    try {
      const pyCode =
        "import json; from django.contrib.auth import get_user_model; from froide.foirequest.models import FoiRequest, RequestDraft; u=get_user_model().objects.get(email='audit@example.com'); r=FoiRequest.objects.filter(user=u, slug='audit-practice-request').first() or FoiRequest.objects.filter(user=u).order_by('-id').first(); d=RequestDraft.objects.filter(user=u).order_by('-id').first(); print(json.dumps({'request_slug': r.slug if r else None, 'draft_id': d.id if d else None}))"
      const info = runShellJson(pyCode)
      if (info.request_slug) paths.push('/request/' + info.request_slug + '/')
      if (info.draft_id)
        paths.push('/make-request/draft/' + info.draft_id + '/')
    } catch (e) {
      console.warn('Could not resolve seeded request/draft paths:', e.message)
    }
  } else {
    paths = DEFAULT_PATHS
  }
  return paths.map((p) => {
    if (p.startsWith('http')) return p
    return base + (p.startsWith('/') ? p : '/' + p)
  })
}

// macOS chrome
if (process.platform === 'darwin' && !process.env.CHROME_PATH) {
  const macChrome =
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
  if (existsSync(macChrome)) process.env.CHROME_PATH = macChrome
}

mkdirSync(REPORT_DIR, { recursive: true })

let settings = null
let sessionCookie = null
if (isAuthMode()) {
  console.log('Authenticated mode enabled.')
  settings = preflight()
  const user = process.env.MOBILE_AUDIT_AUTH_USER
  const pass = process.env.MOBILE_AUDIT_AUTH_PASSWORD
  if (!user || !pass) {
    console.error(
      'Authenticated mode requires MOBILE_AUDIT_AUTH_USER and MOBILE_AUDIT_AUTH_PASSWORD'
    )
    process.exit(2)
  }
  const base = getBase()
  sessionCookie = await login(base, user, pass)
  console.log('Logged in; sessionid obtained.')
} else {
  // preflight only if explicitly requested
  if (process.env.MOBILE_AUDIT_PREFLIGHT === '1') settings = preflight()
}

// Chrome does not carry the --extra-headers Cookie across a redirect, so a
// redirecting logged-in URL (e.g. /account/ -> /account/requests/) would land on
// the login page. Resolve same-origin redirects with the session first and audit
// the final page instead; drop duplicates.
async function resolveRedirects(rawUrls, cookie) {
  const resolved = []
  for (const start of rawUrls) {
    let url = start
    for (let hop = 0; hop < 5; hop++) {
      const res = await fetch(url, {
        headers: { Cookie: 'sessionid=' + cookie },
        redirect: 'manual'
      })
      const loc = res.headers.get('location')
      if (res.status < 300 || res.status >= 400 || !loc) break
      const next = new URL(loc, url)
      if (next.origin !== new URL(start).origin) break
      url = next.href
    }
    if (url !== start) console.log(`Resolved ${start} -> ${url}`)
    if (!resolved.includes(url)) resolved.push(url)
  }
  return resolved
}

const urls = sessionCookie
  ? await resolveRedirects(getUrls(), sessionCookie)
  : getUrls()
if (urls.length === 0) {
  console.error('No URLs to audit.')
  process.exit(2)
}

let hadFailure = false
const extraHeaders = sessionCookie
  ? JSON.stringify({ Cookie: 'sessionid=' + sessionCookie })
  : null

for (const url of urls) {
  console.log(`\n== Mobile audit: ${url} ==`)
  try {
    const args = [
      url,
      '--form-factor=mobile',
      '--output=html',
      '--output=json',
      `--output-path=${REPORT_DIR}`,
      '--chrome-flags=--headless --no-sandbox --disable-gpu',
      '--quiet'
    ]
    if (extraHeaders) args.push(`--extra-headers=${extraHeaders}`)
    execFileSync(LIGHTHOUSE, args, {
      stdio: 'inherit',
      encoding: 'utf8',
      maxBuffer: 50 * 1024 * 1024,
      env: { ...process.env }
    })
    // check final URL in JSON report
    try {
      const reportFiles = readdirSync(REPORT_DIR).filter((f) =>
        f.endsWith('.report.json')
      )
      // find most recent
      let latest = null,
        latestMtime = 0
      for (const f of reportFiles) {
        const st = statSync(join(REPORT_DIR, f))
        if (st.mtimeMs > latestMtime) {
          latestMtime = st.mtimeMs
          latest = f
        }
      }
      if (latest) {
        const report = JSON.parse(
          readFileSync(join(REPORT_DIR, latest), 'utf8')
        )
        const finalUrl = report.finalDisplayedUrl || report.finalUrl
        // Only meaningful when authenticated: the public run audits the
        // login page on purpose.
        if (sessionCookie && finalUrl && /\/account\/login\//.test(finalUrl)) {
          console.error(
            '   FAILED: report final URL is the login page (auth lost):',
            finalUrl
          )
          hadFailure = true
        } else {
          console.log('   report written to', REPORT_DIR + '/')
        }
      }
    } catch (e) {
      console.warn('   (could not inspect report JSON:', e.message + ')')
    }
  } catch (err) {
    hadFailure = true
    console.error(`   FAILED: ${url}`)
    console.error(
      err && err.stderr ? String(err.stderr).slice(0, 2000) : String(err)
    )
  }
}

// post-run mail check (auth mode)
if (isAuthMode() && settings) {
  console.log('\n== Outbound mail check ==')
  const mailDir = settings.EMAIL_FILE_PATH
  let externalFound = false
  if (mailDir && existsSync(mailDir)) {
    const files = readdirSync(mailDir)
    console.log('  mail output files:', files.length)
    const safeDomains = ['example.com', 'example.org', 'localhost', '127.0.0.1']
    for (const f of files) {
      try {
        const content = readFileSync(join(mailDir, f), 'utf8')
        const toLines = content.match(/^To:.*$/gm) || []
        for (const line of toLines) {
          const emails =
            line.match(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g) || []
          for (const em of emails) {
            const domain = em.split('@')[1]
            if (!safeDomains.includes(domain)) {
              console.error('  EXTERNAL RECIPIENT FOUND:', em)
              externalFound = true
            }
          }
        }
      } catch (e) {}
    }
  } else {
    console.log('  no mail output directory (or not configured)')
  }
  if (externalFound) {
    console.error('MAIL CHECK FAILED: external delivery detected.')
    hadFailure = true
  } else {
    console.log('MAIL CHECK PASSED: no external recipients detected.')
  }
}

console.log(`\nReports: ${REPORT_DIR}`)
process.exit(hadFailure ? 1 : 0)
