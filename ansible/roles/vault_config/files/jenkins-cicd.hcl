# Jenkins may only read the CI/CD secrets, nothing else.
path "secret/data/cicd/*" {
  capabilities = ["read"]
}
