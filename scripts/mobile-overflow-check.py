#!/usr/bin/env python
"""Logged-in horizontal-overflow check at phone widths. Dev-only.

Logs in as the seeded audit user (scripts/seed-audit-user.py), then at 320,
360 and 412 CSS px wide:

* loads every logged-in page and checks ``scrollWidth == clientWidth``,
  naming the outermost elements that stick out when it does not;
* drives the logged-in actions and re-checks after each: unfollow and follow,
  save settings / profile / user details, edit a draft, and (once, at 360 px)
  submit one NOT-public request to the practice authority.

Run it against the mail-safe audit server only (see
docs/MOBILE_RESPONSIVENESS_AUDIT.md): the submission sends FOI mail through the
sandbox gate. Exits non-zero when any check overflows.

Usage:
    source scripts/mobile-audit-env.sh
    python scripts/mobile-overflow-check.py [--base http://localhost:8000]
        [--no-submit] [--draft-id N]

Credentials come from MOBILE_AUDIT_AUTH_USER / MOBILE_AUDIT_AUTH_PASSWORD
(default: the seeded audit@example.com / auditpassword). Needs Playwright's
Chromium (``playwright install chromium``).
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WIDTHS = [320, 360, 412]
PRACTICE_BODY_SLUG = "practice-authority"

OVERFLOW_JS = """() => {
  const vw = document.documentElement.clientWidth;
  const sw = document.documentElement.scrollWidth;
  const offenders = [];
  if (sw > vw + 1) {
    for (const el of document.body.querySelectorAll('*')) {
      const r = el.getBoundingClientRect();
      if (r.width && r.right > vw + 1 && getComputedStyle(el).position !== 'fixed') {
        if (!offenders.some(o => o.el.contains(el))) {
          offenders.push({el, right: Math.round(r.right)});
        }
      }
    }
  }
  const describe = (e) => e.tagName.toLowerCase()
    + (e.id ? '#' + e.id : '')
    + (typeof e.className === 'string' && e.className.trim()
        ? '.' + e.className.trim().split(/\\s+/).join('.') : '');
  return {vw, sw, offenders: offenders.slice(0, 6).map(o => {
    const chain = [];
    for (let e = o.el, i = 0; e && i < 4; e = e.parentElement, i++) chain.push(describe(e));
    return chain.join(' < ') + ' right=' + o.right;
  })};
}"""


def resolve_draft_id(user_email):
    code = (
        "import json; from froide.foirequest.models import RequestDraft; "
        f"d=RequestDraft.objects.filter(user__email={user_email!r}).order_by('-id').first(); "
        "print(json.dumps(d.id if d else None))"
    )
    out = subprocess.run(
        [sys.executable, "manage.py", "shell", "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return json.loads(out.strip().splitlines()[-1])


def main():
    parser = argparse.ArgumentParser(description="Logged-in mobile overflow check")
    parser.add_argument(
        "--base", default=os.environ.get("MOBILE_AUDIT_BASE", "http://localhost:8000")
    )
    parser.add_argument(
        "--draft-id", type=int, help="default: the audit user's newest draft"
    )
    parser.add_argument(
        "--no-submit", action="store_true", help="skip the request submission"
    )
    args = parser.parse_args()

    base = args.base.rstrip("/")
    user = os.environ.get("MOBILE_AUDIT_AUTH_USER", "audit@example.com")
    password = os.environ.get("MOBILE_AUDIT_AUTH_PASSWORD", "auditpassword")
    draft_id = args.draft_id or resolve_draft_id(user)
    if not draft_id:
        sys.exit("No draft for the audit user; run scripts/seed-audit-user.py first.")

    pages = [
        "/account/requests/",
        "/account/drafts/",
        "/account/following/",
        "/account/projects/",
        "/account/subscriptions/",
        "/account/settings/",
        "/account/profile/",
        "/request/audit-practice-request/",
        "/request/audit-followed-request/",
        f"/make-request/draft/{draft_id}/",
        "/make-request/",
        f"/make-request/to/{PRACTICE_BODY_SLUG}/",
    ]
    results = []

    def check(page, label, width):
        page.wait_for_load_state("networkidle")
        r = page.evaluate(OVERFLOW_JS)
        status = "OVERFLOW" if r["sw"] > r["vw"] + 1 else "ok"
        results.append((width, label, status, r["sw"], r["vw"], r["offenders"]))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in WIDTHS:
            ctx = browser.new_context(
                viewport={"width": width, "height": 800},
                device_scale_factor=2,
                is_mobile=True,
                has_touch=True,
            )
            page = ctx.new_page()
            page.goto(base + "/account/login/")
            page.fill("[name=username]", user)
            page.fill("[name=password]", password)
            page.locator("form [type=submit]:visible").first.click()
            page.wait_for_url("**/account/**")

            for path in pages:
                resp = page.goto(base + path)
                final = page.url.replace(base, "")
                label = f"GET {path} ({resp.status})" + (
                    f" -> {final}" if final != path else ""
                )
                check(page, label, width)

            # Seeded state is "following": unfollow, then follow again.
            page.goto(base + "/request/audit-followed-request/")
            for step in ("unfollow", "follow"):
                page.locator(
                    "form[id^=followrequest-form] button[type=submit]"
                ).first.click()
                page.wait_for_timeout(800)
                check(page, f"action {step}", width)

            # Save the settings forms without changing values.
            for action, label in (
                ("/account/change-settings/", "save settings"),
                ("/account/change-profile/", "save profile"),
                ("/account/change_user/", "save user details"),
            ):
                page.goto(base + "/account/settings/")
                page.locator(
                    f"form[action^='{action}'] button[type=submit]"
                ).first.click()
                check(page, f"action {label} -> {page.url.replace(base, '')}", width)

            page.goto(base + f"/make-request/draft/{draft_id}/")
            page.wait_for_load_state("networkidle")
            subject = page.locator("[name=subject]")
            if subject.count():
                subject.first.fill(f"Audit draft request {width}")
            check(page, "action edit draft", width)

            if width == 360 and not args.no_submit:
                submit_private_request(page, base, width, check)
            ctx.close()
        browser.close()

    bad = 0
    for width, label, status, sw, vw, offenders in results:
        print(f"{width:>4} {status:<8} {label}  (scroll {sw} / viewport {vw})")
        for o in offenders:
            print("         ", o)
        bad += status != "ok"
    print(f"\n{len(results)} checks, {bad} with horizontal overflow")
    return 1 if bad else 0


def submit_private_request(page, base, width, check):
    """Submit one request to the practice authority, explicitly NOT public."""
    page.goto(base + f"/make-request/to/{PRACTICE_BODY_SLUG}/")
    page.wait_for_load_state("networkidle")
    page.fill("[name=subject]", "Audit overflow check request")
    page.fill("[name=body]", "Please send the practice decision letter.")
    page.locator("[name=confirm]").click()
    page.locator("#step_write_request .btn-primary").click()
    check(page, "action submit: visibility step", width)
    radios = page.locator("#step_request_public input[type=radio][name=public]")
    values = [radios.nth(i).get_attribute("value") for i in range(radios.count())]
    private = [i for i, v in enumerate(values) if str(v).lower() in ("0", "false")]
    if not private:
        raise SystemExit(
            f"No 'not public' choice on the visibility step ({values}); refusing to submit."
        )
    radios.nth(private[0]).check()
    page.locator("#step_request_public .btn-primary").click()
    check(page, "action submit: review step", width)
    page.locator("#send-request-button").click()
    page.wait_for_load_state("networkidle")
    check(page, f"action submit -> {page.url.replace(base, '')}", width)


if __name__ == "__main__":
    sys.exit(main())
