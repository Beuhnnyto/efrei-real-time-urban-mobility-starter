# Contrôleur Jenkins avec l'outillage du pipeline Voltaire : Docker CLI (socket de
# l'hôte), kubectl, uv (Python), Node.js, sonar-scanner et client SSH.
FROM ghcr.io/astral-sh/uv:0.9.11 AS uv

FROM jenkins/jenkins:2.580.3-lts-jdk21
USER root
ARG KUBECTL_VERSION=v1.36.7
ARG NODE_VERSION=v24.11.1
ARG SONAR_SCANNER_VERSION=8.5.0.16571

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl gnupg openssh-client unzip xz-utils git \
 && install -m 0755 -d /etc/apt/keyrings \
 && curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc \
 && echo "deb [signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
      > /etc/apt/sources.list.d/docker.list \
 && apt-get update && apt-get install -y --no-install-recommends docker-ce-cli docker-buildx-plugin \
 && rm -rf /var/lib/apt/lists/*

# kubectl (somme de contrôle vérifiée)
RUN curl -fsSLo /usr/local/bin/kubectl "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" \
 && echo "$(curl -fsSL https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl.sha256)  /usr/local/bin/kubectl" | sha256sum -c - \
 && chmod +x /usr/local/bin/kubectl

# Node.js (somme de contrôle vérifiée)
RUN cd /tmp && curl -fsSLO "https://nodejs.org/dist/${NODE_VERSION}/node-${NODE_VERSION}-linux-x64.tar.xz" \
 && curl -fsSL "https://nodejs.org/dist/${NODE_VERSION}/SHASUMS256.txt" | grep " node-${NODE_VERSION}-linux-x64.tar.xz\$" | sha256sum -c - \
 && tar -xJf "node-${NODE_VERSION}-linux-x64.tar.xz" -C /usr/local --strip-components=1 \
 && rm -f /tmp/node-*

# sonar-scanner CLI (JRE embarqué)
RUN cd /tmp && curl -fsSLO "https://binaries.sonarsource.com/Distribution/sonar-scanner-cli/sonar-scanner-cli-${SONAR_SCANNER_VERSION}-linux-x64.zip" \
 && unzip -q "sonar-scanner-cli-${SONAR_SCANNER_VERSION}-linux-x64.zip" -d /opt \
 && ln -s "/opt/sonar-scanner-${SONAR_SCANNER_VERSION}-linux-x64/bin/sonar-scanner" /usr/local/bin/sonar-scanner \
 && rm -f /tmp/sonar-scanner-cli-*.zip

COPY --from=uv /uv /uvx /usr/local/bin/

COPY plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
USER jenkins
