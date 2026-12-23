#!/bin/bash
# Runs on the test machine. `prepare`: registry, stand-in images, mock services,
# and the things the job must not reach. `testnet`: the addresses, at every boot.
set -euo pipefail
cd /opt/test

testnet() {
  # A "public" address of the server, and a netns for everything behind it: the
  # provider's metadata address, a private host and a public website.
  ip link add pub0 type dummy; ip addr add 5.6.7.8/32 dev pub0; ip link set pub0 up
  ip netns add world
  ip link add vworld type veth peer name eth0 netns world
  ip addr add 198.51.99.1/24 dev vworld; ip link set vworld up
  ip -n world addr add 198.51.99.2/24 dev eth0; ip -n world link set eth0 up; ip -n world link set lo up
  ip -n world route add default via 198.51.99.1
  local a
  for a in 169.254.169.254 10.9.9.9 9.9.9.9; do
    ip -n world addr add "$a/32" dev lo; ip route add "$a/32" via 198.51.99.2
  done
}

prepare() {
  ufw default deny incoming >/dev/null; ufw allow 22 >/dev/null; ufw --force enable >/dev/null

  printf '#!/bin/sh\ncat >> /srv/mock/mail\n' > /usr/local/bin/msmtp; chmod 755 /usr/local/bin/msmtp
  mkdir -p /srv/mock/storage

  cat > /etc/systemd/system/mock.service <<UNIT
[Service]
ExecStart=/usr/bin/python3 /opt/test/mock.py
[Install]
WantedBy=multi-user.target
UNIT
  cat > /etc/systemd/system/listen.service <<UNIT
[Unit]
Requires=testnet.service
After=testnet.service
[Service]
ExecStart=/usr/sbin/ip netns exec world /usr/bin/python3 -m http.server 80 --directory /srv/mock/storage
[Install]
WantedBy=multi-user.target
UNIT
  cat > /etc/systemd/system/testnet.service <<UNIT
[Unit]
Before=news-firewall.service docker.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/opt/test/machine.sh testnet
[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
  systemctl enable --now testnet mock listen >/dev/null 2>&1

  # A registry that needs a login.
  docker load -q -i images.tar >/dev/null
  mkdir -p auth; htpasswd -Bbn tester test-password > auth/htpasswd
  docker run -d --name registry --restart always -p 127.0.0.1:5000:5000 -v /opt/test/auth:/auth \
    -e REGISTRY_AUTH=htpasswd -e REGISTRY_AUTH_HTPASSWD_REALM=test \
    -e REGISTRY_AUTH_HTPASSWD_PATH=/auth/htpasswd registry:2 >/dev/null
  sleep 2
  echo test-password | docker login -u tester --password-stdin localhost:5000 >/dev/null 2>&1
  local v ref
  for v in A B C; do
    ref=localhost:5000/news:$v
    printf 'FROM python:3.12-alpine\nCOPY job.py /job.py\nENV VERSION=%s\nENTRYPOINT ["python","/job.py"]\n' "$v" |
      docker build -q -t "$ref" -f - . >/dev/null
    docker push -q "$ref" >/dev/null
    docker image inspect -f '{{index .RepoDigests 0}}' "$ref" > "image-$v"
    docker rmi "$ref" >/dev/null
  done
  docker logout localhost:5000 >/dev/null

  # Stand-ins for the FOI database, Redis and search: published on loopback as
  # in production, and on every address as well, which is worse than production.
  docker network create foi >/dev/null
  local name port
  for name in db:5432 redis:6379 search:8095; do
    port=${name#*:}; name=${name%:*}
    docker run -d --name "$name" --network foi --restart always \
      -p "127.0.0.1:$port:$port" -p "1$port:$port" python:3.12-alpine \
      python -m http.server "$port" >/dev/null
  done
}

# Everything the job must not reach, as HOST;PORT.
targets() {
  local a p out="169.254.169.254;80 10.9.9.9;80"
  for a in $(ip -4 -o addr show | awk '{split($4,x,"/"); print x[1]}' | grep -v '^198\.51\.99' | sort -u); do
    for p in 22 15432 16379 18095; do out="$out $a;$p"; done
  done
  for p in 5432 6379 8095; do out="$out 127.0.0.1;$p"; done
  for name in db:5432 redis:6379 search:8095; do
    a=$(docker inspect -f '{{(index .NetworkSettings.Networks "foi").IPAddress}}' "${name%:*}")
    out="$out $a;${name#*:}"
  done
  # The server's IPv6 addresses (link-local on each bridge).
  for a in $(ip -6 -o addr show scope link | awk '/docker0|pinews0/ {split($4,x,"/"); print x[1]}'); do
    out="$out $a%eth0;22"
  done
  echo "$out"
}

"$@"
