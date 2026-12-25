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
| `/var/lib/news/output` | the job's output: a 16 MB filesystem in memory (`news_output_size`) |
| `/var/lib/news-trial.img` | trial mode: a filesystem of `news_trial_size` (1G) mounted on `/var/lib/news-trial` |

Both are lines in `/etc/fstab` with `nofail`; the units require them
(`RequiresMountsFor`). Docker keeps at most two 10 MB log files of the job's
container. `news_trial_size` is used when the file is first made; to change it,
unmount and delete the file (this drops the trial's state) and apply again. The
job runs as user 10710, which no other service here uses.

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
| trial and live | `vault_news_ping_url` |
| live only | `vault_news_state_bunny_key`, `vault_news_feeds_bunny_key`, `vault_restic_password` (the backup role's; the news state has its own repository) |

`vault_news_ping_url` must be the address of a **new** healthchecks.io check,
made for this job. Neither the role nor `news-pass` can tell it from the check of
the FreshRSS job, so only this keeps a trial from pinging that one.

The check's schedule is `0 12,20 * * *` in trial mode and `0 10,18 * * *` in
live mode, `Europe/Dublin`, 2 hours grace. Change it at the switch, when
`news_mode` changes. `news-pass`'s README says what pings it; after the previous
image has been used it stays down until the current image has a good pass.

The zone names are in `defaults/main.yml`. The Bunny account key is on the server
for the Caddy role; the job's container is never given it.

## Release

From this directory, after the network steps in
`../../../news-network-test/APPLY.md` (vault option as there):

    ansible-playbook playbook.yml --tags news --list-tasks
    ansible-playbook playbook.yml --tags news --check --diff
    ansible-playbook playbook.yml --tags news

Before applying a new `news_image`, do a dry run with it on the server. The role
has logged the server in to the registry:

    docker pull ghcr.io/publicinformation-ie/publicinformation-news-job@sha256:DIGEST
    news --image ghcr.io/publicinformation-ie/publicinformation-news-job@sha256:DIGEST run --dry-run

It saves and publishes nothing and leaves the record of good images alone. Old
items in its list stop the release. `--image` allows nothing but
`run --dry-run`. On the first release there is no state to read; skip it.

Run `news status` on the server first: the fallback it shows for the new image
goes into the news repository's `NEWS_PREVIOUS_IMAGE` variable.

## First state (`import`)

Put the FreshRSS snapshot, the recovery database, the state files and the two
owner files in one folder on the server, readable by user 10710:

    chmod -R a+rX /root/news-import
    news --input /root/news-import import \
      --snapshot /input/snapshot.db.gz --recovery /input/recovery.db \
      --state-dir /input/state \
      --overrides /input/source-overrides.toml --exclusions /input/exclusions.toml

Then set `news_timer_enabled: true` and apply again. Turning the timer on runs
a pass at once if the machine has been up for 3 minutes. Delete the folder
afterwards.

In live mode each pass loads the owner files that CI released. A trial never
reaches the real zones; give it the files, from a checkout of the news repository's
`main`, after `import` and after each change:

    news --input /root/news-owner upload-owner-files --commit COMMIT \
      --overrides /input/source-overrides.toml --exclusions /input/exclusions.toml

In trial mode the state is in `/var/lib/news-trial`. Before importing for real,
apply with `news_mode: live` and the timer off, then import again: trial and
live states are separate.

## Stop

`news_timer_enabled: false` and apply, or `systemctl disable --now
news-pass.timer news-state-copy.timer`. Stopping `news-pass.service` kills the
container.
