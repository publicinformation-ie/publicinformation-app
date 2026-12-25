#!/usr/bin/env bash
# Proof of the news role (openspec replace-freshrss-with-python-job, task 4.4).
# A throwaway test machine (privileged container with systemd and its own
# Docker) gets the real role over ansible's docker connection. Needs local
# Docker, ansible with community.docker, and internet for the base images.
# The real inventory, group_vars and vault are never loaded.
set -euo pipefail
cd "$(dirname "$0")/../.."
HERE="$PWD/infra/news-role-test"
ROLES="$PWD/infra/ansible/roles"
NAME="news-role-test-$$"
TMP=$(mktemp -d)
trap 'docker rm -fv "$NAME" >/dev/null 2>&1 || true; rm -rf "$TMP"' EXIT

printf '[defaults]\nretry_files_enabled = False\n' > "$TMP/ansible.cfg"

echo "=== --tags news selects only the news role ==="
mkdir -p "$TMP/list/group_vars"
cp -R infra/ansible/playbook.yml infra/ansible/roles "$TMP/list/"
listed=$(cd "$TMP/list" && ANSIBLE_CONFIG="$TMP/ansible.cfg" ansible-playbook -i 'vps,' playbook.yml --tags news --list-tasks)
! grep -E '^ +[a-z_]+ : ' <<<"$listed" | grep -v '^ *news : ' || { echo "FAIL: other roles listed"; exit 1; }
echo "  ok: $(grep -c '^ *news : ' <<<"$listed") tasks, all of role news"

docker build -q -t news-role-test "$HERE" >/dev/null
for i in registry:2 python:3.12-alpine; do docker image inspect "$i" >/dev/null 2>&1 || docker pull -q "$i"; done
docker run -d --privileged --cgroupns=private --tmpfs /run --tmpfs /run/lock \
  -v /var/lib/docker -v /var/lib/containerd --name "$NAME" news-role-test >/dev/null

on() { docker exec "$NAME" "$@"; }
booted() {
  for _ in $(seq 90); do
    case $(on systemctl is-system-running 2>/dev/null || true) in running | degraded) return ;; esac
    sleep 1
  done
  echo "FAIL: the test machine did not boot"; exit 1
}
booted
on mkdir -p /opt/test
for f in machine.sh verify.sh mock.py job.py; do docker cp -q "$HERE/$f" "$NAME:/opt/test/$f"; done
on chmod 755 /opt/test/machine.sh /opt/test/verify.sh
docker save registry:2 python:3.12-alpine -o "$TMP/images.tar"
docker cp -q "$TMP/images.tar" "$NAME:/opt/test/images.tar"
on /opt/test/machine.sh prepare

printf '[testmachine]\n%s ansible_connection=community.docker.docker ansible_user=root\n' "$NAME" > "$TMP/inventory"
image() { on cat "/opt/test/image-$1"; }
apply() { # <image letter> <timer true|false> [ansible arguments]
  local img=$1 timer=$2; shift 2
  cat > "$TMP/vars.json" <<JSON
{"news_image": "$(image "$img")", "news_mode": "${NEWS_MODE:-live}", "news_timer_enabled": $timer,
 "maintainer_email": "owner@example.test",
 "vault_news_ping_pass_url": "http://127.0.0.1:8099/pass",
 "vault_news_ping_version_url": "http://127.0.0.1:8099/version",
 "vault_news_trial_ping_pass_url": "http://127.0.0.1:8099/trial-pass",
 "vault_news_trial_ping_version_url": "http://127.0.0.1:8099/trial-version",
 "news_trial_size": "64M",
 "vault_news_state_bunny_key": "test-state-key", "vault_news_feeds_bunny_key": "test-feeds-key",
 "vault_news_restic_password": "test-restic-password",
 "news_registry": "localhost:5000", "news_registry_username": "tester",
 "news_registry_password": "test-password", "news_storage_base": "http://127.0.0.1:8099",
 "news_restic_repo": "/var/lib/news-copy-repo", "news_restic_bin": "/usr/bin/restic",
 "news_memory": "128m",
 "news_job_env_extra": {"STAND_IN_FAIL": "", "STAND_IN_HANG": "", "STAND_IN_FILL": ""},
 "news_pass_env_extra": {"NEWS_RETRY_SECONDS": "1"}}
JSON
  ANSIBLE_CONFIG="$TMP/ansible.cfg" ANSIBLE_ROLES_PATH="$ROLES" \
    ansible-playbook -i "$TMP/inventory" "$HERE/playbook.yml" --tags news -e "@$TMP/vars.json" "$@" \
    > "$TMP/ansible.log" 2>&1 || { cat "$TMP/ansible.log"; echo "FAIL: ansible"; exit 1; }
}
verify() { on /opt/test/verify.sh "$@"; }

echo "=== a new server ==="
apply A false --check; echo "  ok: --check runs on a server without the role"
apply A false
[ "$(on docker image ls -q localhost:5000/news | wc -l | tr -d ' ')" = 1 ] || { echo "FAIL: pull"; exit 1; }
echo "  ok: role applied, released image pulled by digest after a registry login"
apply A false
grep -q 'changed=0 ' "$TMP/ansible.log" || { cat "$TMP/ansible.log"; echo "FAIL: second run changes"; exit 1; }
echo "  ok: a second run changes nothing"
verify fresh
verify files

echo "=== releases and the fallback ==="
apply B false; verify b_faulty
on docker rmi "$(image A)" >/dev/null
apply C false; verify c_after_faulty_b
apply B false; verify b_once
verify registry_down

echo "=== commands, limits, stop, monthly copy ==="
verify commands
verify dry_run
verify disk_output
verify limits_and_stop
verify copy

echo "=== isolation of the job ==="
verify probe "after deploy"
verify no_rules
on systemctl restart docker; sleep 5
verify probe "after a Docker restart"

echo "=== reboot, with the timer on ==="
apply B true
on systemctl is-enabled news-pass.timer news-state-copy.timer >/dev/null
on systemctl list-timers news-pass.timer --no-pager | sed -n 2p
on sh -c ': > /srv/mock/pings'
docker restart "$NAME" >/dev/null; booted
for _ in $(seq 360); do on grep -qx /pass /srv/mock/pings 2>/dev/null && break; sleep 1; done
on grep -qx /pass /srv/mock/pings || { on journalctl -u news-pass -n 40 --no-pager; echo "FAIL: no run after boot"; exit 1; }
echo "  ok: a pass ran by itself after the reboot"
sleep 3
verify probe "after a reboot"
verify disk_output

echo "=== trial mode: its folder has a fixed size ==="
NEWS_MODE=trial apply B false
verify disk_trial
docker restart "$NAME" >/dev/null; booted
on mountpoint -q /var/lib/news-trial || { echo "FAIL: the trial folder was not mounted after a reboot"; exit 1; }
echo "  ok: it is mounted again after a reboot"
echo PASS
