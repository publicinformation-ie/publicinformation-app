output "server_ipv4" {
  value = hcloud_server.vps.ipv4_address
}

output "volume_device" {
  value = "/dev/disk/by-id/scsi-0HC_Volume_${hcloud_volume.data.id}"
}
