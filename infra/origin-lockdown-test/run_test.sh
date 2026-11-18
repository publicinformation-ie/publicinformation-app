#!/usr/bin/env bash
# Origin lockdown proof: runs the Caddy role's refresh script against fake
# curl/ufw/systemctl/caddy binaries (all calls logged) and checks the sticky
# union, the abort-on-bad-fetch safety, rule ordering and idempotence.
set -euo pipefail
cd "$(dirname "$0")/../.."
SCRIPT="$PWD/infra/ansible/roles/caddy/templates/refresh-bunny-trusted-proxies.sh.j2"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin"
export T PATH="$T/bin:$PATH"
export BUNNY_STATE_DIR="$T/state" BUNNY_CADDY_OUT="$T/caddy.snip" BUNNY_CADDY_BIN="$T/bin/caddy"
export BUNNY_URL4=http://fake/v4 BUNNY_URL6=http://fake/v6 BUNNY_LOCK="$T/lock"

# macOS has no flock(1): shim `flock -w N FD` with python fcntl (same semantics
# on the inherited descriptor). On Linux the real flock is used.
if ! command -v flock >/dev/null; then
cat > "$T/bin/flock" <<'S'
#!/usr/bin/env bash
exec python3 -c 'import fcntl,sys; fcntl.flock(int(sys.argv[-1]), fcntl.LOCK_EX)' "$@"
S
fi

cat > "$T/bin/curl" <<'S'
#!/usr/bin/env bash
out=; url=
while [ $# -gt 0 ]; do case $1 in -o) out=$2; shift;; http*) url=$1;; esac; shift; done
echo "curl $url" >> "$T/calls"
case $url in
  */v4) cp "$T/v4.json" "$out"; printf '%s' "${CODE4:-200}";;
  */v6) cp "$T/v6.json" "$out"; printf '%s' "${CODE6:-200}";;
esac
[ -z "${CURL_FAIL:-}" ]
S
cat > "$T/bin/systemctl" <<'S'
#!/usr/bin/env bash
exit 0
S
cat > "$T/bin/caddy" <<'S'
#!/usr/bin/env bash
echo "caddy $*" >> "$T/calls"
S
cat > "$T/bin/ufw" <<'S'
#!/usr/bin/env bash
# stateful fake: $T/rules lines "<port-spec>|<source>|<comment>"
echo "ufw $*" >> "$T/calls"
[ -n "${UFW_SLEEP:-}" ] && { echo "start $$" >> "$T/serial"; sleep "$UFW_SLEEP"; echo "end $$" >> "$T/serial"; }
a=("$@"); [ "${a[0]}" = --force ] && a=("${a[@]:1}")
case ${a[0]} in
  status)
    echo "Status: active"; echo
    while IFS='|' read -r p s c; do
      printf '%-12s ALLOW        %s%s\n' "$p" "$s" "${c:+   # $c}"
    done < "$T/rules";;
  allow)  # allow proto tcp from C to any port P comment X  |  allow 22
    if [ "${a[1]}" != proto ]; then echo "${a[1]}|Anywhere|" >> "$T/rules"; else
    echo "${a[8]}/tcp|${a[4]}|${a[10]}" >> "$T/rules"; fi;;
  delete) # delete allow SPEC | delete allow proto tcp from C to any port P
    if [ "${a[2]}" = proto ]; then pat="^${a[9]}/tcp\|${a[5]}\|"; else pat="^${a[2]}\|Anywhere\|\$"; fi
    grep -v -E "$pat" "$T/rules" > "$T/rules.n" || true; mv "$T/rules.n" "$T/rules";;
esac
S
chmod +x "$T/bin/"*

mk() { # mk <v4-prefix-count> -> JSON arrays
  python3 -c "
import json
print(json.dumps(['10.0.%d.%d'%(i//250,i%250+1) for i in range($1)]))" > "$T/v4.json"
  echo '["2a02:6ea0::/32","2a02:6ea1::/32"]' > "$T/v6.json"
}
reset_calls() { : > "$T/calls"; }
ok()   { echo "  ok: $1"; }
bad()  { echo "FAIL: $1"; cat "$T/err" 2>/dev/null; echo "--- calls ---"; cat "$T/calls"; exit 1; }
count(){ grep -c -E "$1" "$T/calls" || true; }
run()  { bash "$SCRIPT" 2>"$T/err"; }

printf '22/tcp|Anywhere|\n80|Anywhere|\n443/tcp|Anywhere|\n' > "$T/rules"
: > "$T/calls"
NOW0=1800000000

echo "== 1. normal run adds rules, then removes blanket rules =="
mk 60
BUNNY_NOW=$NOW0 run
[ "$(count '^ufw allow proto tcp')" = 124 ] || bad "expected 124 allow calls (62 entries x 2 ports)"
grep -q '^22/tcp|Anywhere|$' "$T/rules" || bad "SSH rule disturbed"
grep -q 'Anywhere|$' <(grep -E '^(80|443)' "$T/rules") && bad "blanket 80/443 remain"
first_del=$(grep -n -E '^ufw --force delete' "$T/calls" | head -1 | cut -d: -f1)
last_add=$(grep -n -E '^ufw allow' "$T/calls" | tail -1 | cut -d: -f1)
[ "$last_add" -lt "$first_del" ] || bad "a delete happened before the last add"
[ "$(count '^caddy reload')" = 1 ] || bad "expected one caddy reload"
grep -q '2a02:6ea0::/32' "$T/caddy.snip" || bad "IPv6 missing from caddy snippet"
ok "124 adds precede blanket delete; SSH kept; caddy reloaded once"

echo "== 2. second identical run changes nothing =="
reset_calls
BUNNY_NOW=$((NOW0+3600)) run
[ "$(count '^ufw (allow|.*delete)')" = 0 ] || bad "unexpected ufw add/delete"
[ "$(count '^caddy reload')" = 0 ] || bad "unexpected caddy reload"
ok "no ufw add/delete, no caddy reload"

echo "== 3. delisted 10 days ago: kept; 31 days ago: pruned + rule deleted =="
mk 59   # drops 10.0.0.60
NOW1=$((NOW0+10*86400))
reset_calls; BUNNY_NOW=$NOW1 run
grep -q '^10.0.0.60/32' "$BUNNY_STATE_DIR/seen.tsv" || bad "10-day delisted entry pruned"
[ "$(count '^ufw (allow|.*delete)')" = 0 ] || bad "ufw touched while entry within retention"
grep -q '10.0.0.60' "$T/caddy.snip" || bad "10-day entry missing from caddy snippet"
ok "10-day entry kept in state, snippet and ufw"
NOW2=$((NOW0+31*86400))
reset_calls; BUNNY_NOW=$NOW2 run
grep -q '10.0.0.60' "$BUNNY_STATE_DIR/seen.tsv" && bad "31-day entry not pruned"
[ "$(count 'delete allow proto tcp from 10.0.0.60 ')" = 2 ] || bad "expected 2 ufw deletes for pruned entry"
[ "$(count '^ufw allow')" = 0 ] || bad "unexpected add"
[ "$(count '^caddy reload')" = 1 ] || bad "snippet changed, expected reload"
ok "31-day entry pruned; its 2 ufw rules deleted; caddy reloaded"

echo "== 4. failures leave everything untouched =="
cp "$BUNNY_STATE_DIR/seen.tsv" "$T/state.before"; cp "$T/rules" "$T/rules.before"; cp "$BUNNY_CADDY_OUT" "$T/snip.before"
check_untouched() {
  [ "$(count '^ufw')" = 0 ] || bad "$1: ufw called"
  [ "$(count '^caddy')" = 0 ] || bad "$1: caddy called"
  cmp -s "$BUNNY_STATE_DIR/seen.tsv" "$T/state.before" || bad "$1: state changed"
  cmp -s "$T/rules" "$T/rules.before" || bad "$1: rules changed"
  cmp -s "$BUNNY_CADDY_OUT" "$T/snip.before" || bad "$1: snippet changed"
  ok "$1: no changes"
}
expect_fail() { if BUNNY_NOW=$((NOW2+100*86400)) run; then bad "$label should exit non-zero"; fi; }
mk 60
label="curl failure";   reset_calls; CURL_FAIL=1 expect_fail; check_untouched "$label"
label="HTTP 500";       reset_calls; CODE6=500 expect_fail; check_untouched "$label"
label="empty list";     reset_calls; echo '[]' > "$T/v4.json"; expect_fail; check_untouched "$label"
label="tiny list";      reset_calls; mk 5; expect_fail; check_untouched "$label"
label="garbage entry";  reset_calls; mk 60; echo '["10.0.0.1","evil"]' > "$T/v6.json"; expect_fail; check_untouched "$label"
label="not JSON";       reset_calls; mk 60; echo '<html>' > "$T/v4.json"; expect_fail; check_untouched "$label"

echo "== 6. first run bootstraps state from the pre-sticky Caddy snippet =="
export BUNNY_STATE_DIR="$T/state-seed"
printf 'trusted_proxies static 192.0.2.9/32 10.0.0.1/32\nclient_ip_headers X-Real-Ip\n' > "$BUNNY_CADDY_OUT"
reset_calls; mk 60
BUNNY_NOW=$NOW0 run || bad "seeded run failed: $(cat "$T/err")"
grep -q '^192.0.2.9/32	' "$BUNNY_STATE_DIR/seen.tsv" || bad "delisted edge from old snippet not seeded"
[ "$(grep -c '^10.0.0.1/32	' "$BUNNY_STATE_DIR/seen.tsv")" = 1 ] || bad "seeded entry duplicated a fetched one"
grep -q '192.0.2.9/32' "$BUNNY_CADDY_OUT" || bad "seeded edge missing from new snippet"
grep -q '192.0.2.9' "$T/rules" || bad "seeded edge has no ufw rule"
BUNNY_NOW=$((NOW0+31*86400)) run
grep -q '192.0.2.9' "$BUNNY_STATE_DIR/seen.tsv" && bad "seeded edge not pruned after 31 days"
ok "seeded from old snippet, deduped, ages out"

echo "== 7. no run ever deletes port 22 =="
grep -E '^ufw .*delete' "$T/calls" | grep -qE '(allow|port) 22\b' && bad "a delete call mentions port 22"
ok "no 22 deletions in the last case log"

echo "== 8. SSH safety net re-adds a missing 22 rule, once =="
export BUNNY_STATE_DIR="$T/state-ssh"; rm -f "$BUNNY_CADDY_OUT"; mk 60
printf '80|Anywhere|\n443/tcp|Anywhere|\n' > "$T/rules"; reset_calls
BUNNY_NOW=$NOW0 run || bad "ssh-net run failed: $(cat "$T/err")"
[ "$(count '^ufw allow 22$')" = 1 ] || bad "expected one 'ufw allow 22'"
grep -q '^22|Anywhere|' "$T/rules" || bad "22 rule not in rules"
grep -q 'WARNING: SSH allow rule was missing' "$T/err" || bad "no warning on stderr"
reset_calls; BUNNY_NOW=$NOW0 run || bad "second ssh-net run failed"
[ "$(count '^ufw allow 22$')" = 0 ] || bad "second run re-added 22"
[ "$(grep -c '^22|' "$T/rules")" = 1 ] || bad "22 rule duplicated"
grep -E '^ufw .*delete' "$T/calls" | grep -qE '(allow|port) 22\b' && bad "a delete call mentions port 22"
ok "22 re-added once with warning, not again, never deleted"

echo "== 9. concurrent runs are serialised =="
export BUNNY_STATE_DIR="$T/state-ser"; rm -f "$BUNNY_CADDY_OUT"; mk 3; echo '[]' >/dev/null
printf '22/tcp|Anywhere|\n80|Anywhere|\n443/tcp|Anywhere|\n' > "$T/rules"; : > "$T/serial"
export BUNNY_MIN_ENTRIES=1
UFW_SLEEP=0.05 BUNNY_NOW=$NOW0 bash "$SCRIPT" 2>"$T/err1" & p1=$!
UFW_SLEEP=0.05 BUNNY_NOW=$NOW0 bash "$SCRIPT" 2>"$T/err2" & p2=$!
wait $p1 || bad "concurrent run 1 failed: $(cat "$T/err1")"
wait $p2 || bad "concurrent run 2 failed: $(cat "$T/err2")"
[ "$(wc -l < "$T/serial")" -gt 4 ] || bad "serial log too short; ufw not exercised"
awk 'NR%2==1 && $1!="start"{exit 1} NR%2==0 && ($1!="end" || $2!=prev){exit 1} {prev=$2}' "$T/serial" || { cat "$T/serial" | head -20; bad "ufw calls interleaved"; }
ok "no interleaving across $(wc -l < "$T/serial") ufw events"
unset BUNNY_MIN_ENTRIES

echo "PASS: origin-lockdown"
