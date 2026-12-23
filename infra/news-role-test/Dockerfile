# The test machine: Ubuntu 24.04 with systemd, Docker, ufw and sshd.
FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    systemd systemd-sysv dbus docker.io iptables ufw iproute2 python3 python3-apt python3-requests \
    openssh-server restic apache2-utils tzdata curl ca-certificates
RUN systemctl enable docker ssh && systemctl mask getty@.service console-getty.service
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
