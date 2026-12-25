# The test machine: Ubuntu 24.04 with systemd, Docker, ufw and sshd.
FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    systemd systemd-sysv dbus docker.io iptables ufw iproute2 python3 python3-apt python3-requests \
    openssh-server restic apache2-utils tzdata curl ca-certificates
# binfmt_misc belongs to the kernel that every container shares. Left on, the machine's
# systemd-binfmt would replace the host's entries, and with them Docker Desktop's amd64.
RUN systemctl enable docker ssh && systemctl mask getty@.service console-getty.service \
    systemd-binfmt.service proc-sys-fs-binfmt_misc.automount proc-sys-fs-binfmt_misc.mount
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
