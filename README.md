# Library CRM

Application microservices de gestion de bibliothèque déployée sur **k3s** avec **Dapr**, **Redis**, **Prometheus**, **Grafana** et un pipeline CI/CD **GitHub Actions**.

## Architecture

- **Frontend** : interface web servie par **Nginx** (`frontend`) exposée via Ingress (`http://localhost`).
- **Microservices Python (FastAPI)** : `member-service`, `loan-service` et `notification-service`, chacun déployé avec son sidecar **Dapr** (`daprd`).
- **Données & Messagerie** : **Redis** utilisé par Dapr comme **State Store** et broker **Pub/Sub** (topic `item.overdue`).
- **Observabilité** : **kube-prometheus-stack** (Prometheus + Grafana) configuré via `k8s/monitoring/values.yaml`.
- **CI/CD** : **GitHub Actions** (tests unitaires, build/scan/push des 4 images vers GHCR, mise à jour automatique des manifestes).

## Installation (WSL2 / Linux)

### 1. Cloner le dépôt

```bash
git clone https://github.com/medamine-2003/library-crm.git
cd library-crm
```

### 2. Installer k3s et configurer `kubeconfig`

```bash
curl -sfL https://get.k3s.io | sh -
mkdir -p ~/.kube
sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
sudo chown "$(id -u):$(id -g)" ~/.kube/config
export KUBECONFIG=~/.kube/config
```

### 3. Installer Helm, Dapr CLI et initialiser Dapr

```bash
curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
wget -q https://raw.githubusercontent.com/dapr/cli/master/install/install.sh -O - | /bin/bash
dapr init -k
```

### 4. Déployer l'application

```bash
kubectl apply -f k8s/base/
kubectl apply -f k8s/base/dapr-components.yaml
kubectl apply -f k8s/apps/
```

### 5. Installer le monitoring (optionnel)

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install monitoring prometheus-community/kube-prometheus-stack \
  -n monitoring --create-namespace \
  -f k8s/monitoring/values.yaml \
  --set grafana.livenessProbe.initialDelaySeconds=180
```

## Vérification & Accès

```bash
# État des pods et de Dapr
kubectl get pods -n library-crm
dapr status -k

# Test fonctionnel de bout en bout
chmod +x test-crm.sh
./test-crm.sh

# Logs Pub/Sub du service de notifications
kubectl logs -n library-crm -l app=notification-service -c notification-service -f
```

- **Frontend** : [http://localhost](http://localhost)
- **Grafana** (utilisateur `admin`, port `3000`) :

```bash
kubectl get secret -n monitoring monitoring-grafana -o jsonpath="{.data.admin-password}" | base64 --decode; echo
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
```

### UI / Frontend

![Tableau de bord KPI, formulaires Add Member et Borrow Book](docs/images/CRM-add-member-add-loan.png)
*Tableau de bord KPI, formulaires d'ajout de membre et d'emprunt de livre.*

![Annuaire des membres et table des emprunts](docs/images/CRM-members.png)
*Annuaire des membres et table des emprunts.*

### Vérification (Cluster & Dapr)

![État des pods library-crm et du plan de contrôle Dapr](docs/images/k3s-dapr.png)
*`kubectl get pods -n library-crm` et `dapr status -k`.*

![Alerte OVERDUE ALERT dans notification-service](docs/images/overdue-alert.png)
*Log `OVERDUE ALERT` reçu via Dapr Pub/Sub dans `notification-service`.*

### CI/CD (GitHub Actions)

![Pipeline GitHub Actions au vert](docs/images/actions.png)
*Pipeline GitHub Actions au vert : tests unitaires, 4 jobs parallèles build/scan/push et mise à jour des manifestes.*

### Observabilité (Prometheus & Grafana)

![Utilisation et quota CPU Grafana](docs/images/dashboard-cpu_2.png)
*Utilisation et quota CPU (`library-crm`).*

![Utilisation et quota mémoire Grafana](docs/images/dashboard-memory_2.png)
*Utilisation et quota mémoire (`library-crm`).*

![Bande passante et paquets réseau Grafana](docs/images/dashboard-network_2.png)
*Bande passante et paquets réseau (`library-crm`).*

## Résultats observés

- **Cluster** : `frontend` et `redis` en `1/1 Running` ; les 3 services FastAPI en `2/2 Running` avec le sidecar `daprd`.
- **CI/CD** : exécution GitHub Actions au vert (tests unitaires, 4 jobs parallèles build/scan/push, mise à jour des manifestes) en **~1m 58s**.
- **Ressources (`library-crm`)** : **~74–79 MiB** RAM par pod FastAPI+Dapr, **~16 MiB** pour Nginx, **~4 MiB** pour Redis ; CPU à **8,64 %** des requests (**1,81 %** des limits) ; **0 p/s** de paquets perdus.
- **Événements** : alertes `OVERDUE ALERT` consommées de manière asynchrone via Dapr Pub/Sub.

---

# Library CRM

Microservices-based library management application running on **k3s** with **Dapr**, **Redis**, **Prometheus**, **Grafana**, and **GitHub Actions** CI/CD.

## Architecture

- **Frontend**: single-page dashboard served by **Nginx** (`frontend`) exposed via Ingress (`http://localhost`).
- **Python Microservices (FastAPI)**: `member-service`, `loan-service`, and `notification-service`, each running with a **Dapr** sidecar (`daprd`).
- **State & Messaging**: **Redis** backing Dapr **State Store** and **Pub/Sub** (`item.overdue` topic).
- **Observability**: **kube-prometheus-stack** (Prometheus + Grafana) configured via `k8s/monitoring/values.yaml`.
- **CI/CD**: **GitHub Actions** (unit tests, 4 parallel build/scan/push jobs to GHCR, automated manifest updates).

## Setup (WSL2 / Linux)

### 1. Clone the repository

```bash
git clone https://github.com/medamine-2003/library-crm.git
cd library-crm
```

### 2. Install k3s and configure `kubeconfig`

```bash
curl -sfL https://get.k3s.io | sh -
mkdir -p ~/.kube
sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
sudo chown "$(id -u):$(id -g)" ~/.kube/config
export KUBECONFIG=~/.kube/config
```

### 3. Install Helm, Dapr CLI, and initialize Dapr

```bash
curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
wget -q https://raw.githubusercontent.com/dapr/cli/master/install/install.sh -O - | /bin/bash
dapr init -k
```

### 4. Deploy the application

```bash
kubectl apply -f k8s/base/
kubectl apply -f k8s/base/dapr-components.yaml
kubectl apply -f k8s/apps/
```

### 5. Install monitoring (optional)

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install monitoring prometheus-community/kube-prometheus-stack \
  -n monitoring --create-namespace \
  -f k8s/monitoring/values.yaml \
  --set grafana.livenessProbe.initialDelaySeconds=180
```

## Verification & Access

```bash
# Check pod and Dapr health
kubectl get pods -n library-crm
dapr status -k

# Run end-to-end verification script
chmod +x test-crm.sh
./test-crm.sh

# Stream Pub/Sub logs from notification-service
kubectl logs -n library-crm -l app=notification-service -c notification-service -f
```

- **Frontend**: [http://localhost](http://localhost)
- **Grafana** (username `admin`, port `3000`):

```bash
kubectl get secret -n monitoring monitoring-grafana -o jsonpath="{.data.admin-password}" | base64 --decode; echo
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
```

### UI / Frontend

![Dashboard KPIs, Add Member and Borrow Book forms](docs/images/CRM-add-member-add-loan.png)
*Dashboard KPIs, Add Member & Borrow Book forms.*

![Members directory and Loans table](docs/images/CRM-members.png)
*Members directory & Loans table.*

### Verification (Cluster & Dapr)

![k3s library-crm pods and Dapr control plane status](docs/images/k3s-dapr.png)
*`kubectl get pods -n library-crm` and `dapr status -k`.*

![Dapr Pub/Sub OVERDUE ALERT log in notification-service](docs/images/overdue-alert.png)
*Dapr Pub/Sub `OVERDUE ALERT` log in `notification-service`.*

### CI/CD (GitHub Actions)

![GitHub Actions green pipeline](docs/images/actions.png)
*GitHub Actions green pipeline: unit tests, 4 parallel build/scan/push jobs, manifest update.*

### Observability (Prometheus & Grafana)

![Grafana CPU Usage and Quota](docs/images/dashboard-cpu_2.png)
*CPU Usage & Quota (`library-crm`).*

![Grafana Memory Usage and Quota](docs/images/dashboard-memory_2.png)
*Memory Usage & Quota (`library-crm`).*

![Grafana Network Bandwidth and Packets](docs/images/dashboard-network_2.png)
*Network Bandwidth & Packets (`library-crm`).*

## Observed Results

- **Cluster**: `frontend` and `redis` (`1/1 Running`), 3 FastAPI services (`2/2 Running` with `daprd` sidecar).
- **CI/CD**: Green GitHub Actions run (unit tests, 4 parallel build/scan/push jobs, manifest update) in **~1m 58s**.
- **Resources (`library-crm`)**: **~74–79 MiB** RAM per FastAPI+Dapr pod, **~16 MiB** Nginx, **~4 MiB** Redis; CPU at **8.64%** of requests (**1.81%** of limits); **0 p/s** dropped packets.
- **Events**: `OVERDUE ALERT` consumed asynchronously via Dapr Pub/Sub.
