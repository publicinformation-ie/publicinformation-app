#!/usr/bin/env bash
# Runs inside the container.
set -uo pipefail
R=/ansible/roles
FILTER=$R/caddy/files/caddy-abuse.filter.conf
SCRIPT=$R/caddy/files/fail2ban-bunny-block
ACTION=$R/caddy/files/bunny-block.action.conf
fails=0
ok()   { echo "  ok: $1"; }
bad()  { echo "FAIL: $1"; fails=$((fails+1)); }
chk()  { if eval "$2"; then ok "$1"; else bad "$1"; fi; }

for f in "$FILTER" "$SCRIPT" "$ACTION"; do
  [ -f "$f" ] || { bad "missing role file $f"; echo "$fails failure(s)"; exit 1; }
done
install -m 0644 "$FILTER" /etc/fail2ban/filter.d/caddy-abuse.conf
install -m 0644 "$ACTION" /etc/fail2ban/action.d/bunny-block.conf
install -m 0750 "$SCRIPT" /usr/local/bin/fail2ban-bunny-block

echo "== filter: fail2ban-regex =="
line() { # ts client_ip method uri status [remote_ip] [ua]
  printf '{"level":"info","ts":%s,"logger":"http.log.access.log0","msg":"handled request","request":{"remote_ip":"%s","remote_port":"25483","client_ip":"%s","proto":"HTTP/1.1","method":"%s","host":"foi.publicinformation.ie","uri":"%s","headers":{"User-Agent":["%s"]}},"bytes_read":154,"duration":0.547565286,"size":2947,"status":%s,"resp_headers":{}}\n' \
    "$1" "${6:-203.0.113.10}" "$2" "$3" "$4" "${7:-x}" "$5"
}
T=1788654567.6166475
L=/tmp/lines.log
rx() { fail2ban-regex -v "$L" /etc/fail2ban/filter.d/caddy-abuse.conf 2>&1; }
matched() { rx | sed -nE 's/^Lines: [0-9]+ lines, [0-9]+ ignored, ([0-9]+) matched.*/\1/p'; }

line $T 198.51.100.7 GET /foo 429 > $L
chk "429 matches" '[ "$(matched)" = 1 ]'
chk "429 extracts client_ip" 'rx | grep -q "198.51.100.7"'
chk "ts parsed (2026 epoch date)" 'rx | grep -Eq "(2026-09-06 00:29:27|Sep 0?6 00:29:27 2026)"'
for u in login signup reset; do
  line $T 198.51.100.8 POST /account/$u/ 200 > $L
  chk "POST /account/$u/ 200 matches" '[ "$(matched)" = 1 ]'
done
line $T 198.51.100.9 POST "/account/login/?next=/x" 302 > $L
chk "POST login with query matches" '[ "$(matched)" = 1 ]'
line $T 198.51.100.10 GET /account/login/ 403 > $L
chk "403 on /account/ matches" '[ "$(matched)" = 1 ]'
line $T 198.51.100.11 GET /protected/abc/file.pdf 403 > $L
chk "403 on /protected/ matches" '[ "$(matched)" = 1 ]'
# no-match cases
: > $L
line $T 198.51.100.12 GET /foo 404 >> $L
line $T 198.51.100.12 GET /foo 200 >> $L
line $T 198.51.100.12 GET /account/login/ 200 >> $L
line $T 198.51.100.12 GET /request/ 403 >> $L
line $T 198.51.100.12 POST /api/emailconnect-webhook/ 200 >> $L
chk "404/200 GET, other 403, webhook POST do not match" '[ "$(matched)" = 0 ]'
# remote_ip (edge) must never be the extracted host
line $T 198.51.100.13 GET /foo 429 192.0.2.99 > $L
chk "edge remote_ip not extracted" '! rx | grep -q "192.0.2.99"'
chk "visitor extracted when edge differs" 'rx | grep -q "198.51.100.13"'
# abusive-looking value only in remote_ip / a header: no ban
line $T 198.51.100.14 GET /foo 200 198.51.100.15 > $L
chk "benign line with remote_ip only: no match" '[ "$(matched)" = 0 ]'
# header injection: escaped fake fields inside a UA value must not match
line $T 198.51.100.16 GET /foo 200 203.0.113.10 'a\",\"status\":429,\"x' > $L
chk "escaped status in UA does not match" '[ "$(matched)" = 0 ]'
# headers containing braces/quotes between uri and status still match
printf '{"level":"info","ts":%s,"logger":"x","msg":"handled request","request":{"remote_ip":"203.0.113.10","remote_port":"1","client_ip":"198.51.100.17","proto":"HTTP/1.1","method":"GET","host":"h","uri":"/foo","headers":{"User-Agent":["a}{\\"b"],"X":["}}"]}},"bytes_read":0,"duration":0.1,"size":1,"status":429,"resp_headers":{}}\n' $T > $L
chk "429 with braces/quotes in headers matches" '[ "$(matched)" = 1 ]'

echo "== config + never-ban =="
mkdir -p /t && cd /t
cat > proxies.caddy <<'P'
trusted_proxies static 192.0.2.0/24 192.0.3.5/32 2001:db8:bb::/48
client_ip_headers X-Real-Ip
P
cat > cfg.json <<'P'
{"pullzone_ids":[6353547],"proxies_file":"/t/proxies.caddy","never_ban":["127.0.0.0/8","::1","10.9.9.9","46.62.250.157","167.235.79.12","2a01:4f9:c013:62da::1"]}
P
echo "fake-key-DO-NOT-LEAK-123" > key
chmod 600 key
export BUNNY_BLOCK_CONFIG=/t/cfg.json BUNNY_KEY_FILE=/t/key BUNNY_API_BASE=http://127.0.0.1:18099
S=/usr/local/bin/fail2ban-bunny-block
for ip in 192.0.2.77 192.0.3.5 2001:db8:bb::1 127.0.0.1 ::1 10.9.9.9 46.62.250.157 167.235.79.12 2a01:4f9:c013:62da::1 ::ffff:127.0.0.1; do
  chk "check $ip -> ignore (exit 0)" "$S check $ip >/dev/null 2>&1"
done
chk "TEST-NET IP not ignored (exit 1)" '! $S check 198.51.100.50 >/dev/null 2>&1'
chk "192.0.3.6 (outside /32) not ignored" '! $S check 192.0.3.6 >/dev/null 2>&1'
BUNNY_BLOCK_CONFIG=/t/missing.json chk "missing config -> ignore all" '$S check 198.51.100.50 >/dev/null 2>&1'
cp cfg.json cfg2.json; sed -i 's#/t/proxies.caddy#/t/nope.caddy#' cfg2.json
BUNNY_BLOCK_CONFIG=/t/cfg2.json chk "missing proxies file -> ignore all" '$S check 198.51.100.50 >/dev/null 2>&1'
echo "trusted_proxies static 192.0.2.0/24 garbage" > bad.caddy
sed 's#/t/proxies.caddy#/t/bad.caddy#' cfg.json > cfg3.json
BUNNY_BLOCK_CONFIG=/t/cfg3.json chk "unparsable proxies -> ignore all" '$S check 198.51.100.50 >/dev/null 2>&1'
echo "# nothing" > empty.caddy
sed 's#/t/proxies.caddy#/t/empty.caddy#' cfg.json > cfg4.json
BUNNY_BLOCK_CONFIG=/t/cfg4.json chk "no trusted_proxies line -> ignore all" '$S check 198.51.100.50 >/dev/null 2>&1'
chk "non-IP arg rejected (exit 2, not ignore)" '$S check notanip >/dev/null 2>&1; [ $? -eq 2 ]'

echo "== action script vs mock Bunny API =="
rm -f /tmp/mock.log; touch /tmp/mock.log
python3 /h9/mock_bunny.py 18099 &
MOCK=$!
for _ in $(seq 1 30); do python3 -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:18099/x')" 2>/dev/null; [ -s /tmp/mock.log ] && break; sleep 0.2; done
: > /tmp/mock.log
OUT=/tmp/out.txt
$S add 198.51.100.50 >$OUT 2>&1; rc=$?
chk "add exits 0" '[ $rc -eq 0 ]'
chk "add POSTs addBlockedIp with body+AccessKey" 'grep -q "\"p\": \"/pullzone/6353547/addBlockedIp\".*\"key\": \"fake-key-DO-NOT-LEAK-123\".*198.51.100.50" /tmp/mock.log'
n1=$(grep -c addBlockedIp /tmp/mock.log)
$S add 198.51.100.50 >$OUT 2>&1
chk "second add is idempotent (no second POST)" '[ "$(grep -c addBlockedIp /tmp/mock.log)" = "$n1" ]'
$S remove 198.51.100.50 >$OUT 2>&1
chk "remove POSTs removeBlockedIp" 'grep -q "removeBlockedIp" /tmp/mock.log'
$S remove 198.51.100.50 >$OUT 2>&1
chk "remove of absent IP skips POST" '[ "$(grep -c removeBlockedIp /tmp/mock.log)" = 1 ]'
: > /tmp/mock.log
for ip in 127.0.0.1 46.62.250.157 2a01:4f9:c013:62da::1 192.0.2.77 10.9.9.9; do $S add $ip >$OUT 2>&1; rc=$?; [ $rc -eq 0 ] || bad "never-ban add $ip exit $rc"; done
chk "never-ban IPs never reach mock" '[ ! -s /tmp/mock.log ]'
chk "refusal is logged" 'grep -qi refused $OUT'
BUNNY_BLOCK_CONFIG=/t/missing.json $S add 198.51.100.50 >$OUT 2>&1
chk "missing config: add refuses, no API call" '[ ! -s /tmp/mock.log ]'
$S add 198.51.100.66 >$OUT 2>&1; rc=$?
chk "400 from API -> exit 1" '[ $rc -eq 1 ]'
chk "failure logs status code" 'grep -q 400 $OUT'
$S add not-an-ip >$OUT 2>&1; rc=$?
chk "invalid IP arg -> exit 2" '[ $rc -eq 2 ]'
BUNNY_API_BASE=http://127.0.0.1:1 $S add 198.51.100.51 >$OUT 2>&1; rc=$?
chk "unreachable API -> exit 1" '[ $rc -eq 1 ]'
# key never in any output
cat /tmp/out.txt > /tmp/allout.txt
for a in "add 198.51.100.66" "add 198.51.100.50" "remove 198.51.100.50" "check 198.51.100.50"; do $S $a >>/tmp/allout.txt 2>&1; done
BUNNY_API_BASE=http://127.0.0.1:1 $S add 198.51.100.51 >>/tmp/allout.txt 2>&1
chk "API key never in stdout/stderr" '! grep -q "fake-key-DO-NOT-LEAK" /tmp/allout.txt'
kill $MOCK 2>/dev/null

echo "== action conf =="
chk "actionban uses add <ip>" 'grep -Eq "^actionban *=.*fail2ban-bunny-block add <ip>" /etc/fail2ban/action.d/bunny-block.conf'
chk "actionunban uses remove <ip>" 'grep -Eq "^actionunban *=.*fail2ban-bunny-block remove <ip>" /etc/fail2ban/action.d/bunny-block.conf'
chk "no wiping actionstart/actionstop/actionflush" '! grep -Eq "^(actionstart|actionstop|actionflush) *=.*[a-z]" /etc/fail2ban/action.d/bunny-block.conf'

echo "== jail loads in real fail2ban 1.0.2 =="
install -m 0644 /dev/null /etc/fail2ban/jail.d/defaults-debian.conf
printf '[DEFAULT]\nbackend = systemd\n' > /etc/fail2ban/jail.d/defaults-debian.conf
mkdir -p /mnt/data/caddy && : > /mnt/data/caddy/access.log
JAIL=$R/caddy/templates/caddy-abuse.jail.j2
BASEJ=$R/base/templates/fail2ban-defaults.local.j2
for f in $JAIL $BASEJ; do [ -f $f ] || bad "missing $f"; done
render() { # crude jinja stand-in: loops expanded by python3
python3 - "$1" <<'PY'
import re, sys
t = open(sys.argv[1]).read()
V = {"data_dir": "/mnt/data", "ansible_default_ipv4.address": "10.9.9.9"}
t = re.sub(r"\{%-?\s*for .*?%\}(.*?)\{%-?\s*endfor\s*-?%\}", lambda m: "".join(m.group(1).replace("{{ item }}", x) for x in ["46.62.250.157","167.235.79.12","2a01:4f9:c013:62da::1"]), t, flags=re.S)
t = re.sub(r"\{%.*?%\}", "", t, flags=re.S)
t = re.sub(r"\{\{\s*([\w.]+)[^}]*\}\}", lambda m: V.get(m.group(1), ""), t)
sys.stdout.write(t)
PY
}
render $JAIL > /etc/fail2ban/jail.d/caddy-abuse.local
render $BASEJ > /etc/fail2ban/jail.d/00-defaults.local
cat > /etc/fail2ban/jail.d/sshd.local <<'J'
[sshd]
enabled = false
J
mkdir -p /etc/caddy && cp /t/proxies.caddy /etc/caddy/bunny-trusted-proxies.caddy
chk "jail has backend = polling" 'grep -Eq "^backend *= *polling" /etc/fail2ban/jail.d/caddy-abuse.local'
chk "jail uses bunny-block action" 'grep -Eq "^action *= *bunny-block" /etc/fail2ban/jail.d/caddy-abuse.local'
chk "jail maxretry 10 / findtime 600 / bantime 3600" 'grep -q "maxretry = 10" /etc/fail2ban/jail.d/caddy-abuse.local && grep -q "findtime = 600" /etc/fail2ban/jail.d/caddy-abuse.local && grep -q "bantime = 3600" /etc/fail2ban/jail.d/caddy-abuse.local'
chk "jail ignoreip lists gateway + loopback" 'grep -E "^ignoreip" /etc/fail2ban/jail.d/caddy-abuse.local | grep -q "46.62.250.157" && grep -E "^ignoreip" /etc/fail2ban/jail.d/caddy-abuse.local | grep -q "127.0.0.0/8"'
chk "jail ignorecommand wired to check" 'grep -Eq "^ignorecommand *= */usr/local/bin/fail2ban-bunny-block check <ip>" /etc/fail2ban/jail.d/caddy-abuse.local'
chk "jail does not use remote_ip" '! grep -q remote_ip /etc/fail2ban/jail.d/caddy-abuse.local'
chk "base DEFAULT ignoreip has gateway" 'grep -E "^ignoreip" /etc/fail2ban/jail.d/00-defaults.local | grep -q "2a01:4f9:c013:62da::1"'
# bunny key/config for the real server run point at the mock paths
export BUNNY_BLOCK_CONFIG=/t/cfg.json
fail2ban-server --test -c /etc/fail2ban >/tmp/f2b-test.txt 2>&1
chk "fail2ban --test config OK" 'grep -q "OK: configuration test is successful" /tmp/f2b-test.txt'
# live run: start server, check jail backend, ignore a gateway IP
fail2ban-server -b -x --logtarget=/tmp/f2b.log --pidfile /tmp/f2b.pid --socket /tmp/f2b.sock >/dev/null 2>&1
sleep 3
ST=$(fail2ban-client -s /tmp/f2b.sock status caddy-abuse 2>&1)
chk "caddy-abuse jail running with file list" 'grep -q "access.log" <<<"$ST"'
chk "caddy-abuse has no journal matches (polling, not systemd)" '! grep -q "Journal matches" <<<"$ST"'
# drive a real ban cycle against the mock: write a real-shaped log line burst
python3 /h9/mock_bunny.py 18099 & MOCK=$!; sleep 1; : > /tmp/mock.log
NOW=$(date +%s)
for i in $(seq 1 12); do line $NOW.5 198.51.100.77 GET /foo 429 >> /mnt/data/caddy/access.log; done
for i in $(seq 1 12); do line $NOW.5 192.0.2.77 GET /foo 429 >> /mnt/data/caddy/access.log; done
for i in $(seq 1 12); do line $NOW.5 46.62.250.157 GET /foo 429 >> /mnt/data/caddy/access.log; done
sleep 8
chk "visitor banned via real fail2ban -> mock (add call)" 'grep -q "addBlockedIp.*198.51.100.77" /tmp/mock.log'
chk "Bunny edge in proxies file never reaches API" '! grep -q "192.0.2.77" /tmp/mock.log'
chk "gateway never reaches API" '! grep -q "46.62.250.157" /tmp/mock.log'
fail2ban-client -s /tmp/f2b.sock stop >/dev/null 2>&1
kill $MOCK 2>/dev/null

echo "$fails failure(s)"
[ "$fails" -eq 0 ]
