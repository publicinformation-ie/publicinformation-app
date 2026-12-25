#!/usr/bin/env bash
# News crawler network isolation proof. Needs local Docker (privileged
# containers) and internet access. Nothing touches the host's firewall.
set -euo pipefail
cd "$(dirname "$0")/../.."
HERE="$PWD/infra/news-network-test"
ROLE="$PWD/infra/ansible/roles/news"
MOUNTS=(-v "$ROLE/files/news-firewall:/work/news-firewall:ro"
  -v "$ROLE/templates/news-firewall.service.j2:/work/news-firewall.service:ro")
IMAGE=news-network-test
NAME="news-dind-$$"
trap 'docker rm -fv "$NAME" >/dev/null 2>&1 || true' EXIT

docker build -q -t "$IMAGE" - >/dev/null <<'D'
FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends iptables ufw iproute2 python3 systemd procps
D

echo "=== packet behaviour (ufw + network namespaces) ==="
docker run --rm --privileged "${MOUNTS[@]}" -v "$HERE/inner.sh:/work/inner.sh:ro" \
  "$IMAGE" bash /work/inner.sh

echo "=== real Docker network and DNS ==="
docker run -d --privileged --name "$NAME" "${MOUNTS[@]}" \
  -v "$HERE/docker-inner.sh:/work/docker-inner.sh:ro" --entrypoint sleep docker:dind 900 >/dev/null
docker pull -q alpine:3 >/dev/null
docker save alpine:3 | docker exec -i "$NAME" sh -c 'cat > /tmp/alpine.tar'
docker exec "$NAME" sh /work/docker-inner.sh
