// CI/CD pipeline: every push to GitHub (webhook -> "GitHub hook trigger for
// GITScm polling") tests the code, builds the three images, pushes them to
// Docker Hub and redeploys the stack. See docs/ci-jenkins.md for the setup.
pipeline {
    agent any

    triggers {
        githubPush()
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

        // Interim deploy target: Docker Compose on this host, using the images
        // just pushed. Replaced by Ansible + Kubernetes in the next steps.
        stage('Deploy') {
            steps {
                sh '''
                    docker compose pull
                    docker compose up -d --no-build --remove-orphans
                '''
            }
        }

        stage('Smoke test') {
            steps {
                // Through nginx in the client container to the controller.
                sh '''
                    for i in $(seq 1 30); do
                        if docker compose exec -T client wget -q -O - http://127.0.0.1/healthz; then
                            echo; echo "deployment healthy: $IMAGE_TAG"; exit 0
                        fi
                        sleep 3
                    done
                    echo "deployment did not become healthy" >&2
                    docker compose ps
                    exit 1
                '''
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
