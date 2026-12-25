#!/bin/bash
# Runs on the test machine, after the role has been applied. One check per call.
set -euo pipefail
cd /opt/test
ok()  { echo "  ok: $1"; }
bad() { echo "FAIL: $1"; journalctl -u news-pass -n 60 --no-pager; cat /srv/mock/pings 2>/dev/null; exit 1; }
record() { python3 -c 'import json; print(*json.load(open("/var/lib/news/images.json"))["images"])' 2>/dev/null || true; }
img() { cat "image-$1"; }
faulty() { sed -i "s/^STAND_IN_FAIL=.*/STAND_IN_FAIL=$*/" /etc/news/job.env; }
present() { docker image inspect "$(img "$1")" >/dev/null 2>&1; }

# The unit's journal lines written after `mark`.
mark() { journalctl -n 0 --show-cursor | sed -n 's/^-- cursor: //p'; }
logged() { journalctl -u "$1" --after-cursor "$2" --no-pager -o cat; }

# One pass through the unit. $1: the images the attempts must use, in order.
pass() {
  local since used=() want=() v result=0
  since=$(mark); : > /srv/mock/pings
  systemctl start news-pass.service || result=1
  for v in $1; do want+=("$(img "$v")"); done
  journalctl --sync
  mapfile -t used < <(logged news-pass "$since" | sed -n 's/^attempt [0-9] of 3 for .* with //p')
  [ "${used[*]}" = "${want[*]}" ] || bad "attempts used '${used[*]}', wanted '${want[*]}'"
  return $result
}

fresh() {
  [ -z "$(news-pass fallback)" ] && [ ! -e /var/lib/news/images.json ] || bad "a new server has a record"
  faulty A
  ! pass "A A A" || bad "three faulty attempts passed"
  grep -qx /check/fail /srv/mock/pings && ! grep -qx /check /srv/mock/pings || bad "pings of a failed new server"
  [ -z "$(record)" ] || bad "a failed image was recorded"
  ok "new server, no record: nothing to fall back to, the third attempt uses the current image"
  faulty ""; pass A || bad "A"
  [ "$(record)" = "$(img A)" ] || bad "record after A: $(record)"
  grep -qx /check /srv/mock/pings || bad "success ping"
  ok "A completes a good pass and is recorded; the check pinged"
}

# The record as at the next start time: the images, and no good pass for this one.
next_start() {
  python3 -c 'import json; p="/var/lib/news/images.json"; d=json.load(open(p)); d.pop("last", None); json.dump(d, open(p,"w"))'
}

b_faulty() {
  faulty B
  pass "B B A" || bad "no fallback from faulty B"
  grep -qx /check/log /srv/mock/pings && ! grep -qxE '/check(/fail)?' /srv/mock/pings ||
    bad "a run after the good pass of its start time raised an alert"
  ok "after the good pass of a start time, a faulty run raises no alert"
  next_start
  pass "B B A" || bad "no fallback from faulty B"
  grep -qx /check/fail /srv/mock/pings && ! grep -qx /check /srv/mock/pings || bad "check not failed"
  [ "$(record)" = "$(img A)" ] || bad "record: $(record)"
  [ -e /var/lib/news/rescued ] || bad "a pass by the previous image did not hold the check"
  ok "B faulty: attempts B, B, A"
}

c_after_faulty_b() {
  present A || bad "the role did not pull the previous image A"
  faulty "B C"
  [ "$(news-pass fallback)" = "$(img A)" ] || bad "fallback is $(news-pass fallback)"
  pass "C C A" || bad "C did not fall back to A"
  ok "A good, B faulty, C released: the role pulls A by digest again and the fallback is A"
}

b_once() {
  faulty ""; pass B || bad "B"
  [ "$(record)" = "$(img B) $(img A)" ] || bad "record: $(record)"
  faulty B
  [ "$(news-pass fallback)" = "$(img A)" ] || bad "fallback is $(news-pass fallback)"
  pass "B B A" || bad "no fallback after B had one good pass"
  ok "B completes one good pass, then fails: the fallback is still A"
  faulty ""
}

registry_down() {
  docker stop registry >/dev/null
  pass B || bad "a registry fault stopped a pass"
  docker start registry >/dev/null
  ok "registry down: the pass runs (both images were pulled at release)"
}

files() {
  local f
  for f in job.env news-pass.env restic.pass state-copy.env; do
    [ "$(stat -c '%U %a' /etc/news/$f)" = "root 600" ] || bad "$f: $(stat -c '%U %a' /etc/news/$f)"
  done
  [ "$(stat -c '%a' /etc/news)" = 700 ] || bad "/etc/news mode"
  ! grep -Eq 'PING|HEALTHCHECKS|/check|test-restic' /etc/news/job.env || bad "a ping address or the restic password in job.env"
  grep -q "PIN_OWN_ADDRESSES='.*5\.6\.7\.8" /etc/news/news-pass.env || bad "own addresses"
  local u
  for u in news-pass news-tests; do
    [ "$(systemctl show -p TimeoutStartUSec --value $u.service)" = infinity ] || bad "$u has a start timeout"
  done
  systemd-analyze verify /etc/systemd/system/news-*.{service,timer} 2>&1 | grep -i news && bad "systemd-analyze" || true
  ok "secrets files are root only, no ping address for the container, no start timeout"
}

commands() {
  grep -q '^command status version B' <<<"$(news status)" || bad "news status"
  mkdir -p /root/in; echo hello > /root/in/a-file; chmod -R a+rX /root/in
  news --input /root/in import --snapshot /input/a-file > out
  grep -qx 'uid 10710 input a-file' out && grep -qx 'read hello' out || bad "import input: $(cat out)"
  ok "news status and news --input FOLDER import work, as user 10710"
  # The lock: a command waits and says who holds it.
  flock /var/lib/news/work.lock sleep 4 & sleep 1
  grep -q 'waiting for the lock' <<<"$(news status)" || bad "no wait for the lock"; wait
  ok "a command waits for the lock"
  local since; since=$(mark)
  systemctl start news-tests.service || bad "news-tests"
  grep -q '^command test-sources --due' <<<"$(journalctl --sync; logged news-tests "$since")" || bad "news-tests ran something else"
  ok "news-tests runs test-sources --due"
}

# A dry run with an image that is not released: it runs, and the record stays.
dry_run() {
  local before; before=$(cat /var/lib/news/images.json)
  news --image "$(img C)" run --dry-run > out || bad "dry run: $(cat out)"
  grep -qx 'dry run by version C' out || bad "dry run: $(cat out)"
  [ "$(cat /var/lib/news/images.json)" = "$before" ] || bad "a dry run changed the record"
  ! news --image "$(img C)" publish >/dev/null 2>&1 || bad "--image ran another command"
  ok "news --image NEW run --dry-run works, records nothing, and allows nothing else"
}

requires() {  # requires FOLDER: neither unit runs without that mount
  local u
  for u in news-pass news-tests; do
    systemctl show -p RequiresMountsFor --value $u.service | tr ' ' '\n' | grep -qx "$1" ||
      bad "$u.service does not require $1"
  done
}

size_of() { df --output=size -B1M "$1" | tail -1 | tr -d ' '; }

# A job that writes without end fills its own filesystem, not the server's.
disk_output() {
  mountpoint -q /var/lib/news/output || bad "output is not a filesystem of its own"
  requires /var/lib/news/output
  [ "$(findmnt -no FSTYPE /var/lib/news/output)" = tmpfs ] || bad "output is not in memory"
  [ "$(size_of /var/lib/news/output)" = 16 ] || bad "output: $(size_of /var/lib/news/output) MB"
  sed -i 's/^STAND_IN_FILL=.*/STAND_IN_FILL=1/' /etc/news/job.env
  local since; since=$(mark)
  ! systemctl start news-pass.service || bad "a pass with a full output folder was good"
  journalctl --sync
  grep -qx 'filled /output after 1[0-9] MB' <<<"$(logged news-pass "$since")" || bad "no limit on /output"
  sed -i 's/^STAND_IN_FILL=.*/STAND_IN_FILL=/' /etc/news/job.env
  pass B || bad "the next pass did not clear the folder"
  ok "a job that fills /output stops at 16 MB, and the next pass runs"
}

disk_trial() {
  local dir=/var/lib/news-trial
  mountpoint -q $dir || bad "the trial folder is not a filesystem of its own"
  requires $dir
  [ "$(size_of $dir)" -le 64 ] || bad "trial: $(size_of $dir) MB"
  news fill /trial/state > out || bad "fill: $(cat out)"
  grep -Eqx 'filled /trial/state after [0-9]{2} MB' out || bad "no limit on /trial: $(cat out)"
  rm -f $dir/state/fill
  ok "a job that fills the trial folder stops at its size"
}

running() { docker ps -q --filter name='^/news-job$'; }

limits_and_stop() {
  sed -i 's/^STAND_IN_HANG=.*/STAND_IN_HANG=1/' /etc/news/job.env
  systemctl start --no-block news-pass.service
  for _ in $(seq 30); do [ -n "$(running)" ] && break; sleep 1; done
  local got
  got=$(docker inspect news-job -f '{{.HostConfig.Memory}} {{.HostConfig.MemorySwap}} {{.HostConfig.NanoCpus}} {{.HostConfig.PidsLimit}} {{.HostConfig.ReadonlyRootfs}} {{.HostConfig.CapDrop}} {{.Config.User}} {{.HostConfig.NetworkMode}} {{.HostConfig.OomScoreAdj}} {{.HostConfig.LogConfig.Type}} {{index .HostConfig.LogConfig.Config "max-size"}} {{index .HostConfig.LogConfig.Config "max-file"}}')
  [ "$got" = "134217728 134217728 1000000000 256 true [ALL] 10710:10710 pinews 500 json-file 10m 2" ] || bad "limits: $got"
  ! grep -Eq 'PING|/check' <<<"$(docker inspect news-job -f '{{json .Config.Env}}')" || bad "ping address in the container"
  ok "container limits as set, and it has no ping address"
  systemctl stop news-pass.service
  [ -z "$(running)" ] && [ -z "$(docker ps -aq --filter name='^/news-job$')" ] || bad "a container was left"
  sed -i 's/^STAND_IN_HANG=.*/STAND_IN_HANG=/' /etc/news/job.env
  ok "stopping the unit kills and removes the container"
}

copy() {
  local zone=/srv/mock/storage/publicinformation-news-state/state name=state/news-20261223T100000Z.db.gz i
  mkdir -p $zone; echo state-one | gzip > /srv/mock/storage/publicinformation-news-state/$name
  echo '{"good": 1}' > $zone/good.json
  python3 - "$name" <<'PY'
import hashlib, json, sys
from pathlib import Path
root = Path("/srv/mock/storage/publicinformation-news-state")
data = (root / sys.argv[1]).read_bytes()
(root / "state/latest.json").write_text(json.dumps(
    {"state": sys.argv[1], "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}))
PY
  export RESTIC_REPOSITORY=/var/lib/news-copy-repo RESTIC_PASSWORD_FILE=/etc/news/restic.pass
  mkdir -p /var/lib/news-state-copy
  for i in $(seq 14 -1 1); do
    date > /var/lib/news-state-copy/old
    restic backup -q --host news --tag news-state --time "$(date -d "$(date +%Y-%m-15) -$i months" '+%F 04:30:00')" /var/lib/news-state-copy
  done
  systemctl start news-state-copy.service || bad "state copy: $(journalctl -u news-state-copy --no-pager -o cat | tail)"
  local n; n=$(restic snapshots --json | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')
  [ "$n" = 12 ] || bad "$n copies kept, wanted 12"
  restic restore -q latest --target /tmp/restored
  cmp /tmp/restored/var/lib/news-state-copy/state.db.gz /srv/mock/storage/publicinformation-news-state/$name || bad "restored state differs"
  ! grep -q test-state-key <<<"$(journalctl -u news-state-copy --no-pager)" || bad "key in the log"
  ok "monthly copy: the latest state, restorable, 12 kept"
  : > /srv/mock/mail
  echo damaged >> /srv/mock/storage/publicinformation-news-state/$name
  ! systemctl start news-state-copy.service 2>/dev/null || bad "a damaged state was copied"
  grep -q 'monthly state copy failed' /srv/mock/mail || bad "no mail"
  ok "a state that does not match latest.json fails the unit and sends mail"
}

probe() {  # $1: label
  local t; t=$(./machine.sh targets)
  # Control, with the server's own network: every target is listening, so the
  # test can fail.
  # shellcheck disable=SC2086
  docker run --rm --network host "$(img B)" probe $(./machine.sh targets | tr ' ' '\n' | grep -v %) 9.9.9.9\;80 > control
  ! grep -qv '^OPEN ' control ||
    { grep -v ^OPEN control; bad "$1: control target not listening"; }
  # The job itself, started by news-pass.
  # shellcheck disable=SC2086
  news probe $t '9.9.9.9;80' > seen || { cat seen; bad "$1: probe"; }
  grep -qx 'OPEN 9.9.9.9;80' seen || bad "$1: the public internet is not reachable"
  ! grep '^OPEN ' seen | grep -vx 'OPEN 9.9.9.9;80' || bad "$1: the job reached the above"
  ok "$1: $(grep -c ^blocked seen) targets blocked from the job ($(grep -c ^OPEN control) listening), public address open"
}

no_rules() {
  iptables -D INPUT -j NEWS-INPUT
  ! news status >/dev/null 2>&1 || bad "news-pass ran without the rules"
  systemctl restart news-firewall
  ok "news-pass does not start the job without the firewall rules"
}

"$@"
