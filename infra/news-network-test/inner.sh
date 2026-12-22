#!/usr/bin/env bash
# Runs inside a privileged Ubuntu container: real kernel, real ufw, real
# packets. "job" hangs off bridge pinews0; "world" plays every remote host.
set -euo pipefail
FW=/work/news-firewall
ok()  { echo "  ok: $1"; }
bad() { echo "FAIL: $1"; iptables -S; ip6tables -S; exit 1; }

ip netns add job; ip netns add world
# No duplicate address detection: link-local addresses are usable at once.
sysctl -qw net.ipv6.conf.default.accept_dad=0
for n in job world; do ip netns exec "$n" sysctl -qw net.ipv6.conf.default.accept_dad=0; done
ip link add pinews0 type bridge; ip addr add 172.31.250.1/24 dev pinews0; ip link set pinews0 up
ip -6 addr add fd00:250::1/64 dev pinews0 nodad
ip link add vjob type veth peer name eth0 netns job
ip link set vjob master pinews0 up
ip -n job addr add 172.31.250.2/24 dev eth0; ip -n job link set eth0 up; ip -n job link set lo up
ip -n job -6 addr add fd00:250::2/64 dev eth0 nodad
ip -n job route add default via 172.31.250.1
ip -n job -6 route add default via fd00:250::1

ip link add vworld type veth peer name eth0 netns world
ip addr add 198.51.99.1/24 dev vworld; ip link set vworld up
ip -6 addr add fd00:99::1/64 dev vworld nodad
ip -n world addr add 198.51.99.2/24 dev eth0; ip -n world link set eth0 up; ip -n world link set lo up
ip -n world -6 addr add fd00:99::2/64 dev eth0 nodad
ip -n world route add default via 198.51.99.1
ip -n world -6 route add default via fd00:99::1
REMOTE="10.9.9.9 172.20.0.9 192.168.50.9 169.254.169.254 100.64.0.9"
for a in $REMOTE 9.9.9.9 9.9.9.10; do ip -n world addr add "$a/32" dev lo; ip route add "$a/32" via 198.51.99.2; done
# The server's own addresses: a "public" one, a private one, another bridge.
ip link add pub0 type dummy; ip addr add 5.6.7.8/32 dev pub0; ip addr add 10.1.1.1/32 dev pub0; ip link set pub0 up
sysctl -qw net.ipv4.ip_forward=1 net.ipv6.conf.all.forwarding=1

cat > /tmp/listen.py <<'PY'
import socket, sys, threading
def serve(family, port):
    s = socket.socket(family)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if family == socket.AF_INET6:
        s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
    s.bind(("", port)); s.listen(128)
    while True:
        s.accept()[0].close()
for f in (socket.AF_INET, socket.AF_INET6):
    for p in (22, 80):
        threading.Thread(target=serve, args=(f, p)).start()
PY
python3 -I /tmp/listen.py &
ip netns exec world python3 -I /tmp/listen.py &
sleep 1

# Production-like ufw: deny incoming, SSH allowed from anywhere.
sed -i 's/^DEFAULT_FORWARD_POLICY=.*/DEFAULT_FORWARD_POLICY="ACCEPT"/' /etc/default/ufw
ufw default deny incoming >/dev/null; ufw allow 22 >/dev/null; ufw --force enable >/dev/null

can() { # <addr> <port>
  ip netns exec job timeout 3 python3 -I -c \
    'import socket,sys; socket.create_connection((sys.argv[1], int(sys.argv[2])), 1).close()' "$1" "$2" 2>/dev/null
}
sleep 1
LL=$(ip -6 -o addr show dev pinews0 scope link | awk '{split($4,a,"/"); print a[1]; exit}')
HOST="172.31.250.1:22 5.6.7.8:22 10.1.1.1:22 198.51.99.1:22"
FWD=""; for a in $REMOTE; do FWD="$FWD $a:80"; done
V6="$LL%eth0;22 fd00:250::1;22 fd00:99::2;80"
# A port on a "public" address redirected elsewhere, as Docker publishes ports.
iptables -t nat -A PREROUTING -d 5.6.7.8 -p tcp --dport 8080 -j DNAT --to 9.9.9.10:80

expect() { # <blocked|open> <label>
  local t a p
  # Neighbour entries that failed while IPv6 was blocked would skew the result.
  ip -n job neigh flush all; ip neigh flush dev pinews0; sleep 1
  for t in $HOST $FWD 5.6.7.8:8080; do
    a=${t%:*}; p=${t##*:}
    if [ "$1" = open ]; then can "$a" "$p" || bad "$2: $t should be reachable"
    else ! can "$a" "$p" || bad "$2: $t should be blocked"; fi
  done
  for t in $V6; do
    a=${t%;*}; p=${t##*;}
    if [ "$1" = open ]; then can "$a" "$p" || bad "$2: [$a]:$p should be reachable"
    else ! can "$a" "$p" || bad "$2: [$a]:$p should be blocked"; fi
  done
  can 9.9.9.9 80 || bad "$2: public destination should be reachable"
  ok "$2: all non-public targets $1, public destination reachable"
}

echo "== 1. without the rules: everything is reachable (the test can fail) =="
# ufw already hides port 80 on the host, but SSH is open.
expect open "no rules"
! $FW check >/dev/null 2>&1 || bad "check passed with no rules"; ok "check fails with no rules"

echo "== 2. apply =="
$FW apply; $FW check >/dev/null || bad "check after apply"
expect blocked "applied"
# Connections from the server to the job still work (replies are allowed).
ip netns exec job python3 -I /tmp/listen.py & sleep 1
timeout 3 python3 -I -c 'import socket; socket.create_connection(("172.31.250.2",80),1).close()' || bad "host->job"
ok "host can still connect to the job"
for r in "0.0.0.0/8" "127.0.0.0/8" "224.0.0.0/4" "240.0.0.0/4" "5.6.7.8/32"; do
  iptables -C NEWS-FORWARD -i pinews0 -d "$r" -j DROP || bad "no rule for $r"
done; ok "loopback/multicast/reserved and own public address listed"

echo "== 3. idempotent =="
snap() { iptables -S; ip6tables -S; }
snap > /tmp/a; $FW apply; $FW apply; snap > /tmp/b
diff /tmp/a /tmp/b || bad "apply not idempotent"; ok "repeated apply changes nothing"

echo "== 4. check fails when any single rule is removed =="
n=0
for bin in iptables ip6tables; do
  { $bin -S | grep -E '^-A (NEWS|DOCKER-USER -j NEWS|INPUT -j NEWS|FORWARD -j DOCKER-USER)'; } > /tmp/rules
  while read -r rule; do
    # shellcheck disable=SC2086
    $bin -D ${rule#-A }
    out=$($FW check 2>&1) && bad "check passed without: $bin $rule"
    grep -q MISSING <<<"$out" || bad "check did not say what is missing: $out"
    $FW apply; n=$((n+1))
  done < /tmp/rules
done
[ "$n" -ge 22 ] || bad "only $n rules exercised"; ok "each of $n rules/jumps detected"
for pair in "INPUT -p tcp --dport 22" "DOCKER-USER -i pinews0" "NEWS-FORWARD -i pinews0"; do
  # shellcheck disable=SC2086
  set -- $pair; c=$1; shift
  iptables -I "$c" 1 "$@" -j ACCEPT
  ! $FW check >/dev/null 2>&1 || bad "check missed ACCEPT ahead in $c"
  iptables -D "$c" "$@" -j ACCEPT
done; ok "ACCEPT rules that bypass the drops are detected"
iptables -I INPUT 1 -p tcp --dport 22 -j ACCEPT; $FW apply; $FW check >/dev/null || bad "apply did not move jump first"
[ "$(iptables -S INPUT | grep -c NEWS-INPUT)" = 1 ] || bad "duplicate jump"
iptables -D INPUT -p tcp --dport 22 -j ACCEPT; ok "apply moves its jump back ahead, without duplicates"

echo "== 5. ufw reload / rule churn / disable+enable =="
ufw reload >/dev/null; $FW check >/dev/null || bad "after ufw reload"; expect blocked "after ufw reload"
ufw allow proto tcp from 1.2.3.4 to any port 443 >/dev/null
ufw --force delete allow proto tcp from 1.2.3.4 to any port 443 >/dev/null
ufw --force disable >/dev/null; expect blocked "ufw disabled"
ufw --force enable >/dev/null; $FW check >/dev/null || bad "after ufw enable"; expect blocked "after ufw enable"

echo "== 6. flush everything (reboot), re-apply =="
ufw --force disable >/dev/null
for bin in iptables ip6tables; do $bin -F; $bin -X; done
! $FW check >/dev/null 2>&1 || bad "check passed after flush"
$FW apply          # boot order: our unit can run before Docker exists
ufw --force enable >/dev/null
$FW check >/dev/null || bad "after flush + apply"; expect blocked "restored"

echo "== 7. removal commands from APPLY.md =="
iptables -D INPUT -j NEWS-INPUT; iptables -D DOCKER-USER -j NEWS-FORWARD
ip6tables -D INPUT -j NEWS6; ip6tables -D DOCKER-USER -j NEWS6
for c in NEWS-INPUT NEWS-FORWARD; do iptables -F "$c"; iptables -X "$c"; done
ip6tables -F NEWS6; ip6tables -X NEWS6
! grep -q NEWS <<<"$(iptables -S; ip6tables -S)" || bad "leftovers"
expect open "removed"

echo "== 8. unit file =="
install -m 0755 $FW /usr/local/sbin/news-firewall
printf '[Unit]\n[Service]\nExecStart=/bin/true\n' > /etc/systemd/system/docker.service
cp /work/news-firewall.service /etc/systemd/system/
out=$(systemd-analyze verify /etc/systemd/system/news-firewall.service 2>&1 || true)
! grep -Ei 'news-firewall|cycle' <<<"$out" || bad "systemd-analyze"; ok "systemd-analyze verify is clean"
echo PASS
