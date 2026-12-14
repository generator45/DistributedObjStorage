// CI/CD pipeline: every push to GitHub (webhook -> "GitHub hook trigger for
// GITScm polling") tests the code, builds the three images, pushes them to
// Docker Hub, and deploys the build with Ansible (to Kubernetes by default),
// which also smoke-tests it. See docs/ci-jenkins.md and docs/ansible.md.
pipeline {
    agent any

    triggers {
        githubPush()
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
        // Jenkins credential (Username with password: Docker Hub user + access token).
        DOCKERHUB_CREDENTIALS = 'dockerhub'
        // Same project name as a manual `docker compose up` in the repo root,
        // so the deploy reuses the existing volumes and containers.
        COMPOSE_PROJECT_NAME = 'distributedobjstorage'
        // Jenkins credential (Secret file): kubeconfig for the minikube cluster.
        KUBECONFIG_CREDENTIALS = 'minikube-kubeconfig'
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

        stage('Push to Docker Hub') {
            steps {
                withCredentials([usernamePassword(credentialsId: env.DOCKERHUB_CREDENTIALS,
                                                  usernameVariable: 'DH_USER',
                                                  passwordVariable: 'DH_TOKEN')]) {
                    sh '''
                        echo "$DH_TOKEN" | docker login -u "$DH_USER" --password-stdin
                        SKIP_BUILD=1 scripts/images.sh push
                    '''
                }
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
                withCredentials([file(credentialsId: env.KUBECONFIG_CREDENTIALS, variable: 'KUBECONFIG')]) {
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
            // The Go/npm caches live outside the workspace.
            cleanWs(deleteDirs: true, notFailBuild: true)
        }
    }
}
