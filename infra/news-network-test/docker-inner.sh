#!/bin/sh
# Runs inside docker:dind: a real dockerd, the real pinews network and Docker's
# embedded DNS, with /etc/resolv.conf arranged like Ubuntu + systemd-resolved.
set -eu
apk add -q bash iproute2 >/dev/null
ok()  { echo "  ok: $1"; }
bad() { echo "FAIL: $1"; tail -20 /tmp/dockerd.log; iptables -S; exit 1; }
start() {
  dockerd >/tmp/dockerd.log 2>&1 &
  i=0; until docker info >/dev/null 2>&1; do i=$((i+1)); [ $i -lt 60 ] || bad "dockerd"; sleep 1; done
}
stop() { kill "$(cat /var/run/docker.pid)"; while [ -e /var/run/docker.pid ]; do sleep 1; done; }

cp /etc/resolv.conf /tmp/orig.resolv
orig=$(awk '/^nameserver/ {print $2; exit}' /tmp/orig.resolv)
resolver() { echo "nameserver $1" > /etc/resolv.conf; }
# Stand-in for systemd-resolved: a stub on 127.0.0.53 with the outer upstream.
apk add -q dnsmasq >/dev/null
dnsmasq --listen-address=127.0.0.53 --bind-interfaces --no-resolv --server="$orig"

/work/news-firewall apply          # before Docker has ever started
resolver 127.0.0.53
start
docker load -q -i /tmp/alpine.tar >/dev/null   # loaded, so resolv.conf never changes
docker network create --driver bridge --ipv6=false -o com.docker.network.bridge.name=pinews0 pinews >/dev/null
/work/news-firewall check >/dev/null || bad "check with real docker"; ok "check passes with a real dockerd"
job() { docker run --rm --network pinews alpine:3 "$@"; }

resolves() { job timeout 15 nslookup -type=a example.com >/dev/null 2>&1; }
echo "== DNS through a loopback stub (Ubuntu + systemd-resolved) =="
job cat /etc/resolv.conf | grep -qF 'ExtServers: [host(127.0.0.53)]' || bad "stub not queried from the host"
resolves || bad "stub should resolve"
ok "resolves; Docker asks 127.0.0.53 from the host, whatever its upstream ($orig)"
job wget -q -T 10 -O /dev/null http://example.com || bad "public HTTP"; ok "public HTTP works"

echo "== Docker restart =="
stop; start
/work/news-firewall check >/dev/null || bad "check after docker restart"; ok "rules intact after restart"

echo "== published port of another container =="
docker run -d --name web -p 8080:80 alpine:3 sh -c 'while true; do echo -e "HTTP/1.0 200 OK\r\n\r\nx" | nc -l -p 80; done' >/dev/null
sleep 2
host=$(ip -4 -o addr show dev eth0 | awk '{split($4,a,"/"); print a[1]}')
docker run --rm alpine:3 wget -q -T 3 -O /dev/null "http://$host:8080" || bad "control: port not reachable"
! job wget -q -T 3 -O /dev/null "http://$host:8080" 2>/dev/null || bad "job reached a published port"
ok "published port blocked from pinews, open from the default bridge"

echo "== DNS, resolv.conf naming a resolver directly (even a private one) =="
stop; resolver "$orig"; start
job cat /etc/resolv.conf | grep -qF "ExtServers: [host($orig)]" || bad "not queried from the host"
resolves || bad "host resolver should work"; ok "$orig is asked from the host, so it works"

echo "== DNS overrides (--dns) are asked from the container =="
over() { docker run --rm --network pinews --dns "$1" alpine:3 timeout 15 nslookup -type=a example.com >/dev/null 2>&1; }
over 1.1.1.1 || bad "public --dns should resolve"; ok "public --dns works"
case $orig in
  10.*|192.168.*|172.1[6-9].*|172.2[0-9].*|172.3[01].*)
    ! over "$orig" || bad "private --dns answered"; ok "private --dns is blocked";;
  *) echo "  skip: outer resolver $orig is not private";;
esac
echo PASS
