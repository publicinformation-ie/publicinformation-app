# news

Runs the publicinformation-news job on this server (openspec
`replace-freshrss-with-python-job` in that repository, task 4.4). The network
isolation is installed always; the job only once `news_image` is set.

| On the server | What it is |
|---|---|
| `news-pass`, `news` | `/usr/local/sbin`; `news ...` is `news-pass command ...` |
| `news-pass.service` / `.timer` | passes, catch-up runs, a run after boot |
| `news-tests.service` | source tests, started by `news-pass` after a good morning pass |
| `news-state-copy.service` / `.timer` | monthly, live mode: latest state to its own restic repository, 12 months |
| `/etc/news/` | root only: `job.env` (given to the container), `news-pass.env`, `restic.pass`, `state-copy.env` |
| `/var/lib/news`, `/var/lib/news-trial` | record of good images, action list; the trial's state and feeds |

`files/news_pass.py` is a copy of `deploy/news-pass/news_pass.py` from
publicinformation-news. After a change there, copy it again and run
`bash infra/news-role-test/check_copy_parity.sh`. Proof: `bash
infra/news-role-test/run_test.sh`.

## Settings

In `group_vars/all/vars.yml`:

| Name | Meaning |
|---|---|
| `news_image` | `ghcr.io/publicinformation-ie/publicinformation-news-job@sha256:...`, as CI printed it |
| `news_mode` | `trial` or `live` |
| `news_timer_enabled` | timers on; keep `false` until `news import` has run |

In the vault (`vault_ghcr_read_token` is the search role's and must be able to
read the news image):

| Mode | Variables |
|---|---|
| trial | `vault_news_trial_ping_pass_url`, `vault_news_trial_ping_version_url` |
| live | `vault_news_ping_pass_url`, `vault_news_ping_version_url`, `vault_news_state_bunny_key`, `vault_news_feeds_bunny_key`, `vault_news_restic_password` |

The zone names are in `defaults/main.yml`. The Bunny account key is never put
on the server.

## Release

From this directory, after the network steps in
`../../../news-network-test/APPLY.md` (vault option as there):

    ansible-playbook playbook.yml --tags news --list-tasks
    ansible-playbook playbook.yml --tags news --check --diff
    ansible-playbook playbook.yml --tags news

Run `news status` on the server first: the fallback it shows for the new image
goes into the news repository's `NEWS_PREVIOUS_IMAGE` variable.

## First state (`import`)

Put the FreshRSS snapshot, the recovery database, the state files and the two
owner files in one folder on the server, readable by user 10001:

    chmod -R a+rX /root/news-import
    news --input /root/news-import import \
      --snapshot /input/snapshot.db.gz --recovery /input/recovery.db \
      --state-dir /input/state \
      --overrides /input/source-overrides.toml --exclusions /input/exclusions.toml

Then set `news_timer_enabled: true` and apply again. Turning the timer on runs
a pass at once if the machine has been up for 3 minutes. Delete the folder
afterwards.

In trial mode the state is in `/var/lib/news-trial`. Before importing for real,
apply with `news_mode: live` and the timer off, then import again: trial and
live states are separate.

## Stop

`news_timer_enabled: false` and apply, or `systemctl disable --now
news-pass.timer news-state-copy.timer`. Stopping `news-pass.service` kills the
container.
