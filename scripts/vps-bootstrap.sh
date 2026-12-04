#!/usr/bin/env bash
# Prépare un VPS Ubuntu/Debian vierge pour Voltaire (à exécuter EN ROOT sur le VPS).
#   curl -fsSLO https://raw.githubusercontent.com/<vous>/<fork>/dev/scripts/vps-bootstrap.sh
#   less vps-bootstrap.sh && sudo bash vps-bootstrap.sh <utilisateur_deploiement>
# - installe K3s SANS Traefik ni ServiceLB : aucun Service n'est publié sur l'IP
#   publique (ServiceLB/NodePort contourneraient ufw via iptables) ;
# - n'ouvre que SSH (22) : API Kubernetes, dashboard, Grafana et Prometheus ne sont
#   joignables qu'au travers d'un tunnel SSH (scripts/tunnel.sh, Jenkins) ;
# - copie un kubeconfig pour l'utilisateur de déploiement.
set -euo pipefail
DEPLOY_USER="${1:?usage: vps-bootstrap.sh <utilisateur_deploiement>}"
K3S_VERSION="${K3S_VERSION:-v1.36.7+k3s1}"

# Cassandra (3 JVM) + Prometheus : prévoir >= 8 Go de RAM et 4 vCPU
free -g | awk '/Mem:/ { if ($2 < 7) print "!! Moins de 8 Go de RAM : Cassandra x3 risque l OOM" }'

apt-get update -y && apt-get install -y curl ufw
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw --force enable

install -d -m 755 /etc/rancher/k3s
cat > /etc/rancher/k3s/config.yaml <<'YAML'
# Aucun service exposé publiquement : ni Ingress Traefik ni LoadBalancer (ServiceLB).
write-kubeconfig-mode: "0600"
disable:
  - traefik
  - servicelb
  - metrics-server
YAML
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION="$K3S_VERSION" sh -s -

until kubectl get nodes >/dev/null 2>&1; do sleep 3; done
kubectl wait --for=condition=Ready node --all --timeout=180s

id "$DEPLOY_USER" >/dev/null 2>&1 || useradd -m -s /bin/bash "$DEPLOY_USER"
install -d -m 700 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "/home/$DEPLOY_USER/.kube"
install -m 600 -o "$DEPLOY_USER" -g "$DEPLOY_USER" /etc/rancher/k3s/k3s.yaml "/home/$DEPLOY_USER/.kube/config"

kubectl get nodes -o wide
echo
echo "K3s prêt. Étapes suivantes :"
echo " 1. ajouter la clé publique Jenkins dans /home/$DEPLOY_USER/.ssh/authorized_keys"
echo " 2. enregistrer /home/$DEPLOY_USER/.kube/config comme credential Jenkins 'vps-kubeconfig'"
echo "    (server: https://127.0.0.1:6443 — c'est le tunnel SSH qui le rend joignable)"
