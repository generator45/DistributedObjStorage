# HashiCorp Vault server config for this machine (installed from HashiCorp's
# apt repo, runs as the systemd service "vault"). Copy to /etc/vault.d/vault.hcl.
#
# Listens on localhost only; Jenkins and Ansible run on this machine. TLS is
# off for that reason (single host, loopback only).
ui            = true
api_addr      = "http://127.0.0.1:8200"
disable_mlock = false

storage "file" {
  path = "/opt/vault/data"
}

listener "tcp" {
  address     = "127.0.0.1:8200"
  tls_disable = true
}
