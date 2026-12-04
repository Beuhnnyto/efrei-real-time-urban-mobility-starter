// Pipeline Voltaire : commit -> tests -> SonarQube (Quality Gate bloquante) -> images
// Docker Hub taguées <version>-<commit> -> déploiement K3s sur le VPS -> vérification
// (retour arrière automatique si la vérification échoue).
//
// Credentials Jenkins attendus (aucune valeur dans ce dépôt) :
//   dockerhub-creds      Username/Password  compte Docker Hub + access token
//   vps-ssh              SSH Username + clé privée vers le VPS
//   vps-kubeconfig       Secret file        kubeconfig K3s (server: https://127.0.0.1:6443)
//   postgres-password    Secret text
//   grafana-admin-password Secret text
// Serveur SonarQube déclaré sous le nom "sonarqube" (Manage Jenkins > System).
// Variables globales : DOCKERHUB_USER, VPS_HOST (Manage Jenkins > System > Global properties).

def deployBranch() {
    def branch = env.BRANCH_NAME ?: (env.GIT_BRANCH ?: '').replaceFirst(/^origin\//, '')
    return branch in ['dev', 'main']
}

pipeline {
    agent any

    options {
        timestamps()
        timeout(time: 60, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '20'))
        disableConcurrentBuilds()
    }

    triggers {
        // Webhook GitHub si Jenkins est joignable, sinon scrutation toutes les 2 min
        githubPush()
        pollSCM('H/2 * * * *')
    }

    environment {
        UV_CACHE_DIR = "${WORKSPACE}/.uv-cache"
        npm_config_cache = "${WORKSPACE}/.npm-cache"
        API_IMAGE = "docker.io/${env.DOCKERHUB_USER}/voltaire-api"
        DASHBOARD_IMAGE = "docker.io/${env.DOCKERHUB_USER}/voltaire-dashboard"
        KUBE_TUNNEL_PORT = '16443'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    env.GIT_SHORT = sh(script: 'git rev-parse --short=7 HEAD', returnStdout: true).trim()
                    env.APP_VERSION = sh(
                        script: "sed -n 's/^version = \"\\(.*\\)\"/\\1/p' pyproject.toml | head -1",
                        returnStdout: true).trim()
                    env.IMAGE_TAG = "${env.APP_VERSION}-${env.GIT_SHORT}"
                    currentBuild.displayName = "#${env.BUILD_NUMBER} ${env.IMAGE_TAG}"
                }
                sh 'git log -1 --pretty="format:%h %an — %s"'
            }
        }

        stage('Préparation') {
            parallel {
                stage('Python') {
                    steps { sh 'uv sync --frozen' }
                }
                stage('Frontend') {
                    steps { dir('frontend') { sh 'npm ci --no-audit --no-fund' } }
                }
            }
        }

        stage('Lint') {
            steps { sh 'uv run ruff check src tests' }
        }

        stage('Tests') {
            parallel {
                stage('Tests Python') {
                    steps {
                        sh 'uv run pytest --cov --cov-report=xml:coverage.xml --cov-report=term --junitxml=junit-python.xml'
                    }
                }
                stage('Tests Frontend') {
                    steps {
                        dir('frontend') {
                            sh 'npx vitest run --coverage --reporter=default --reporter=junit --outputFile.junit=../junit-frontend.xml'
                        }
                        // Chemins LCOV relatifs à la racine du dépôt pour SonarQube
                        sh "sed -i 's#^SF:src/#SF:frontend/src/#' frontend/coverage/lcov.info"
                    }
                }
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'junit-*.xml'
                    archiveArtifacts allowEmptyArchive: true, artifacts: 'coverage.xml,frontend/coverage/lcov.info'
                }
            }
        }

        stage('Analyse SonarQube + Quality Gate') {
            steps {
                // Le scanner attend le verdict de la gate et échoue si elle n'est pas "Passed" :
                // l'étape (donc le pipeline) s'arrête avant tout build/publication/déploiement.
                // Pas de webhook SonarQube -> Jenkins nécessaire (refusé par défaut vers une IP privée).
                withSonarQubeEnv('sonarqube') {
                    sh """
                      sonar-scanner \
                        -Dsonar.projectVersion=${env.IMAGE_TAG} \
                        -Dsonar.qualitygate.wait=true \
                        -Dsonar.qualitygate.timeout=600
                    """
                }
            }
        }

        stage('Build Docker') {
            parallel {
                stage('Image API') {
                    steps {
                        sh """
                          docker build --pull \
                            --build-arg VERSION=${env.IMAGE_TAG} --build-arg VCS_REF=${env.GIT_COMMIT} \
                            -t ${env.API_IMAGE}:${env.IMAGE_TAG} .
                        """
                    }
                }
                stage('Image Dashboard') {
                    steps {
                        sh """
                          docker build --pull \
                            --build-arg VERSION=${env.IMAGE_TAG} --build-arg VCS_REF=${env.GIT_COMMIT} \
                            -t ${env.DASHBOARD_IMAGE}:${env.IMAGE_TAG} frontend
                        """
                    }
                }
            }
        }

        stage('Smoke test image') {
            steps {
                sh """
                  docker run --rm ${env.API_IMAGE}:${env.IMAGE_TAG} --help > /dev/null
                  docker run --rm --entrypoint nginx ${env.DASHBOARD_IMAGE}:${env.IMAGE_TAG} -v
                """
            }
        }

        stage('Publication Docker Hub') {
            when { expression { deployBranch() } }
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub-creds',
                                                  usernameVariable: 'DH_USER', passwordVariable: 'DH_TOKEN')]) {
                    sh '''
                      echo "$DH_TOKEN" | docker login -u "$DH_USER" --password-stdin
                      for image in "$API_IMAGE" "$DASHBOARD_IMAGE"; do
                        docker push "$image:$IMAGE_TAG"
                        docker tag "$image:$IMAGE_TAG" "$image:latest"
                        docker push "$image:latest"
                      done
                    '''
                }
            }
            post { always { sh 'docker logout || true' } }
        }

        stage('Déploiement Kubernetes') {
            when { expression { deployBranch() } }
            steps {
                withCredentials([
                    sshUserPrivateKey(credentialsId: 'vps-ssh', keyFileVariable: 'SSH_KEY', usernameVariable: 'SSH_USER'),
                    file(credentialsId: 'vps-kubeconfig', variable: 'KUBECONFIG_SRC'),
                    string(credentialsId: 'postgres-password', variable: 'POSTGRES_PASSWORD'),
                    string(credentialsId: 'grafana-admin-password', variable: 'GRAFANA_ADMIN_PASSWORD'),
                ]) {
                    sh '''
                      set -eu
                      # L'API Kubernetes n'est pas exposée : tunnel SSH vers 127.0.0.1:6443 du VPS
                      ssh -i "$SSH_KEY" -o StrictHostKeyChecking=accept-new -o ExitOnForwardFailure=yes \
                          -M -S .kube-tunnel -fN -L "$KUBE_TUNNEL_PORT:127.0.0.1:6443" "$SSH_USER@$VPS_HOST"
                      sed "s#https://127.0.0.1:6443#https://127.0.0.1:$KUBE_TUNNEL_PORT#" "$KUBECONFIG_SRC" > .kubeconfig
                      chmod 600 .kubeconfig
                      export KUBECONFIG="$PWD/.kubeconfig"
                      scripts/create-secrets.sh
                      IMAGE_REPO="docker.io/$DOCKERHUB_USER" TAG="$IMAGE_TAG" scripts/deploy.sh
                    '''
                }
            }
        }

        stage('Vérification') {
            when { expression { deployBranch() } }
            steps {
                script {
                    try {
                        // Aucun port public sur le VPS : on teste l'application au travers du
                        // tunnel SSH (port-forward du Service dashboard, qui relaie /api)
                        sh '''
                          export KUBECONFIG="$PWD/.kubeconfig"
                          kubectl -n voltaire port-forward svc/voltaire-dashboard 18080:80 > .port-forward.log 2>&1 &
                          echo $! > .port-forward.pid
                          sleep 3
                          APP_URL="http://127.0.0.1:18080" EXPECTED_BUILD="$IMAGE_TAG" scripts/verify.sh
                        '''
                    } catch (err) {
                        echo "Vérification en échec : retour à la révision précédente"
                        sh 'KUBECONFIG="$PWD/.kubeconfig" scripts/rollback.sh'
                        throw err
                    }
                }
            }
        }
    }

    post {
        always {
            sh '''
              [ -f .port-forward.pid ] && kill "$(cat .port-forward.pid)" 2>/dev/null || true
              [ -S .kube-tunnel ] && ssh -S .kube-tunnel -O exit "$VPS_HOST" || true
              rm -f .kubeconfig
              docker image rm "$API_IMAGE:$IMAGE_TAG" "$DASHBOARD_IMAGE:$IMAGE_TAG" 2>/dev/null || true
            '''
        }
        success {
            echo "Version ${env.IMAGE_TAG} validée${deployBranch() ? ' et déployée sur ' + env.VPS_HOST : ''}"
        }
    }
}
