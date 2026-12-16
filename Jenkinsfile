// CI/CD pipeline: every push to GitHub (webhook -> "GitHub hook trigger for
// GITScm polling") tests the code, builds the three images, pushes them to
// Docker Hub, and deploys the build with Ansible (to Kubernetes by default),
// which also smoke-tests it. See docs/ci-jenkins.md and docs/ansible.md.
pipeline {
    agent any

    triggers {
        // Primary: GitHub webhook ("GitHub hook trigger for GITScm polling").
        githubPush()
        // Fallback: if the webhook can't reach Jenkins (the free tunnel is
        // down), Jenkins checks GitHub for new commits every minute. When the
        // webhook already built a commit, the poll finds nothing new.
        pollSCM('* * * * *')
    }

    parameters {
        // Webhook-triggered builds use the default (first) choice.
        choice(name: 'DEPLOY_TARGET', choices: ['k8s', 'compose'],
               description: 'Where the Ansible deploy puts the build')
    }

    options {
        timestamps()
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '20'))
        timeout(time: 30, unit: 'MINUTES')
    }

    environment {
        DOCKERHUB_USER = 'jayeshpandit'
        // Secrets live in HashiCorp Vault (docs/vault.md). Jenkins only holds
        // the AppRole login for it: credential "vault-approle" (Username with
        // password: role_id / secret_id). Each build gets a 20-minute,
        // read-only token for secret/cicd/* and revokes it at the end.
        VAULT_ADDR = 'http://127.0.0.1:8200'
        VAULT_APPROLE_CREDENTIALS = 'vault-approle'
        VAULT_SECRETS_DIR = "${WORKSPACE}/.vault"
        // Same project name as a manual `docker compose up` in the repo root,
        // so the deploy reuses the existing volumes and containers.
        COMPOSE_PROJECT_NAME = 'distributedobjstorage'
        ANSIBLE_FORCE_COLOR = 'false'
        // A Docker client config private to this build: pulls are anonymous
        // (a stale login in ~/.docker of the jenkins user can't break them),
        // and the Docker Hub token never outlives the build.
        DOCKER_CONFIG = "${WORKSPACE}/.docker"
        // Tests run in throwaway toolchain containers, so the Jenkins host
        // only needs Docker (no Go or Node install). Caches persist here.
        GO_IMAGE = 'golang:1.26-bookworm'
        NODE_IMAGE = 'node:22-bookworm-slim'
        CACHE_DIR = "${JENKINS_HOME}/.cache/dos"
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    env.IMAGE_TAG = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                    currentBuild.displayName = "#${env.BUILD_NUMBER} ${env.IMAGE_TAG}"
                }
            }
        }

        stage('Test') {
            parallel {
                stage('controller') {
                    steps { sh 'ci/in-go.sh controller' }
                }
                stage('worker') {
                    steps { sh 'ci/in-go.sh worker' }
                }
                stage('client') {
                    steps { sh 'ci/in-node.sh' }
                }
            }
        }

        stage('Build images') {
            steps {
                sh 'scripts/images.sh build'
            }
        }

        stage('Secrets from Vault') {
            steps {
                withCredentials([usernamePassword(credentialsId: env.VAULT_APPROLE_CREDENTIALS,
                                                  usernameVariable: 'VAULT_ROLE_ID',
                                                  passwordVariable: 'VAULT_SECRET_ID')]) {
                    sh 'ci/vault.sh login'
                }
                sh 'ci/vault.sh kubeconfig "$VAULT_SECRETS_DIR/kubeconfig"'
            }
        }

        stage('Push to Docker Hub') {
            steps {
                // Docker Hub username and token come from Vault (secret/cicd/dockerhub).
                sh '''
                    ci/vault.sh docker-login
                    SKIP_BUILD=1 scripts/images.sh push
                '''
            }
            post {
                always {
                    sh 'docker logout || true'
                }
            }
        }

        // Ansible roles (ansible/): preflight -> k8s_app or compose_app ->
        // smoke_test (health, GUI, upload/download/delete through the GUI).
        stage('Deploy (Ansible)') {
            steps {
                // kubectl is a snap on this machine: add /snap/bin to PATH.
                // The kubeconfig came from Vault (secret/cicd/minikube).
                withEnv(["KUBECONFIG=${env.VAULT_SECRETS_DIR}/kubeconfig"]) {
                    withEnv(['PATH+SNAP=/snap/bin']) {
                        dir('ansible') {
                            // The parameter is unset on the very first build after it was added.
                            sh "ansible-playbook deploy.yml -e image_tag=${env.IMAGE_TAG} -e deploy_target=${params.DEPLOY_TARGET ?: 'k8s'}"
                        }
                    }
                }
            }
        }
    }

    post {
        always {
            // Revoke this build's Vault token and delete the fetched secrets.
            sh 'ci/vault.sh revoke || true'
            // The Go/npm caches live outside the workspace.
            cleanWs(deleteDirs: true, notFailBuild: true)
        }
    }
}
