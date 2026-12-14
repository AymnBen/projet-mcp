# Serveur MCP Kubernetes — Projet Cloud & IA

![Python](https://img.shields.io/badge/Python-3.12-blue) ![Kubernetes](https://img.shields.io/badge/Kubernetes-Minikube-326ce5) ![MCP](https://img.shields.io/badge/MCP-Streamable%20HTTP-purple) ![Docker](https://img.shields.io/badge/Docker-1.3-blue)

**Université Mundiapolis — Projet 2 : Concevoir les serveurs MCP**  
**Groupe 3 — Encadrant : Pr. Mohammed AMEKSA**  
**Composant : Kubernetes | Branche : `feature/kubernetes`**

## 1. Objectif

Ce composant permet à un assistant d'intelligence artificielle de consulter l'état d'un cluster Kubernetes et de simuler des opérations d'administration MLOps via le Model Context Protocol (MCP). Il expose sept outils spécialisés, sans donner à l'assistant un accès générique à un terminal ou à `kubectl`.

Le prototype repose sur le principe du moindre privilège, la séparation des lectures et des modifications, la simulation préalable, la confirmation humaine locale et la traçabilité des opérations.

## 2. Architecture

```mermaid
flowchart TD
    U[Administrateur] --> A[Assistant IA / client MCP]
    A -->|HTTP + Bearer READ| R[Serveur MCP READ]
    A -->|HTTP + Bearer WRITE| W[Serveur MCP WRITE]
    subgraph K[Cluster Minikube - namespace default]
        R -->|ServiceAccount mcp-k8s-read| API[API Kubernetes / RBAC]
        W -->|ServiceAccount mcp-k8s-write / dry-run| API
        R --> P1[(PVC mcp-read-logs)]
        W --> P2[(PVC mcp-write-logs)]
        API --> BC[Deployment bc-api]
        API --> O[Autres pods et événements]
    end
    U -->|Confirmation explicite| CLI[Exécuteur local execute.py]
    CLI -->|Jeton Kubernetes WRITE| API
    CLI --> L[(Audit local)]
```

L'assistant IA est un composant distinct à intégrer avec les autres membres du groupe. Les deux serveurs utilisent la même image Docker, mais possèdent des identités Kubernetes et des clés HTTP distinctes. Le serveur WRITE expose uniquement des simulations ; l'exécution réelle se fait actuellement via un programme local séparé.

## 3. Technologies utilisées

| Technologie | Fonction |
|---|---|
| Python 3.12+ | Développement des outils |
| SDK Python MCP 2.x | Déclaration et exposition des outils MCP |
| Kubernetes Python Client | Accès structuré à l'API Kubernetes |
| Starlette / Uvicorn | Middleware d'authentification et serveur HTTP |
| Docker | Construction de l'image reproductible |
| Minikube / kubectl | Cluster de développement et déploiement |
| Kubernetes RBAC / Secrets | Autorisations et stockage des clés HTTP |
| PVC | Persistance des journaux JSONL |
| uv / uv.lock | Gestion des dépendances |
| Pytest | Tests automatisés |
| GitHub Actions | Intégration continue |
| MCP Inspector | Découverte et test interactif des outils |

## 4. Organisation des fichiers

```text
projet-mcp/
├── mcp_kubernetes/
│   ├── server.py              # Outils MCP et authentification HTTP
│   ├── k8s_client.py          # Appels à l'API Kubernetes
│   ├── approval.py            # Demande de confirmation humaine
│   ├── execute.py             # Exécution réelle locale après validation
│   ├── audit.py               # Journal d'audit JSONL
│   ├── rate_limit.py          # Limitation de fréquence
│   ├── Dockerfile             # Image du serveur
│   └── README.md
├── k8s/
│   ├── rbac.yaml              # ServiceAccounts, Roles et RoleBindings
│   ├── mcp-kubernetes.yaml    # Deployments READ et WRITE
│   └── mcp-audit-pvc.yaml     # Volumes persistants
├── tests/test_kubernetes.py
├── .github/workflows/ci-kubernetes.yml
├── pyproject.toml
└── uv.lock
```

## 5. Catalogue des outils MCP

Tous les paramètres `namespace` valent `default` par défaut. Les droits RBAC sont limités à ce namespace.

| Outil | Serveur | Paramètres | Fonction |
|---|---|---|---|
| `list_pods` | READ | `namespace` | Liste les pods, phases, état Ready, redémarrages et erreurs d'attente |
| `describe_deployment` | READ | `name`, `namespace` | Retourne les réplicas désirés, prêts, disponibles et les images |
| `get_logs` | READ | `pod_name`, `namespace`, `tail_lines`, `container` | Consulte les logs ; 1 à 200 lignes, limite de 16 000 octets |
| `get_events` | READ | `namespace` | Retourne les événements Kubernetes et leurs raisons |
| `scale_deployment` | WRITE | `name`, `replicas`, `namespace` | Simule le changement du nombre de réplicas (0 à 10) |
| `restart_rollout` | WRITE | `name`, `namespace` | Simule un redémarrage du Deployment |
| `rollback` | WRITE | `name`, `revision`, `namespace` | Simule le retour à une révision existante (entier positif) |

Les outils WRITE ne proposent pas de paramètre permettant au client MCP de désactiver le dry-run. Les modifications sont limitées par RBAC au Deployment `bc-api`.

## 6. Flux de traitement d'une requête

```mermaid
sequenceDiagram
    participant U as Utilisateur
    participant C as Client MCP
    participant S as Serveur READ/WRITE
    participant K as API Kubernetes
    participant J as Audit JSONL
    U->>C: Lister les pods en erreur
    C->>S: tools/call + Bearer token
    alt Clé absente ou invalide
        S-->>C: HTTP 401 Unauthorized
    else Clé valide
        S->>J: STARTED + request_id
        S->>S: Vérification de fréquence
        S->>K: Appel API autorisé par RBAC
        K-->>S: Résultat ou erreur
        S->>J: SUCCESS / FAILED / RATE_LIMITED
        S-->>C: Réponse MCP
        C-->>U: Résultat ou synthèse
    end
```

Pour une opération d'écriture, le serveur utilise `dry_run="All"`. Le chemin d'exécution réelle est séparé : l'opérateur local lance `execute.py`, consulte la simulation, saisit `CONFIRMER` dans un terminal interactif, puis l'exécuteur demande la modification effective. En cas de refus, aucune mutation n'est effectuée par cet exécuteur.

## 7. Installation et déploiement (Windows PowerShell)

### 7.1. Prérequis

Git, Python 3.12, uv, Docker, Minikube et kubectl. Pour tester les opérations WRITE, disposer d'un Deployment `bc-api` dans le namespace `default` (application de démonstration MLOps). Les manifestes de cette application ne font pas partie de ce composant.

Depuis la racine du dépôt :

```powershell
git clone -b feature/kubernetes https://github.com/AymnBen/projet-mcp.git
cd projet-mcp
uv sync --locked
minikube start
kubectl get nodes
```

Après fusion, utiliser la branche `main` si elle contient le composant.

### 7.2. Tests unitaires et construction Docker

```powershell
uv run python -m pytest tests/test_kubernetes.py -v
docker build -t mcp-kubernetes:1.3 -f mcp_kubernetes/Dockerfile .
minikube image load mcp-kubernetes:1.3
```

La version locale doit correspondre à celle du manifeste. `imagePullPolicy: Never` suppose que l'image existe déjà dans Minikube.

### 7.3. RBAC, secrets et volumes

```powershell
kubectl apply -f k8s/rbac.yaml
kubectl apply -f k8s/mcp-audit-pvc.yaml
kubectl get pvc
```

Sur une installation neuve, générer deux clés aléatoires distinctes et créer les Secrets. Si les Secrets existent déjà, ne pas les recréer inutilement ; utiliser la récupération décrite à la section 8.

```powershell
$env:MCP_READ_KEY = uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:MCP_WRITE_KEY = uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
kubectl create secret generic mcp-read-auth --from-literal="token=$env:MCP_READ_KEY" -n default
kubectl create secret generic mcp-write-auth --from-literal="token=$env:MCP_WRITE_KEY" -n default
```

Ne jamais afficher, versionner ou partager publiquement les valeurs des clés.

### 7.4. Lancement des serveurs

```powershell
kubectl apply -f k8s/mcp-kubernetes.yaml
kubectl rollout status deployment/mcp-kubernetes-read
kubectl rollout status deployment/mcp-kubernetes-write
kubectl get pods -l app=mcp-kubernetes-read
kubectl get pods -l app=mcp-kubernetes-write
```

Chaque Deployment doit atteindre `1/1 Running`. Les conteneurs MCP s'exécutent avec l'UID 1000 ; un initContainer prépare les permissions de son volume.

### 7.5. Accès HTTP local

Ouvrir deux terminaux séparés et les laisser actifs :

```powershell
# Terminal 1
kubectl port-forward deployment/mcp-kubernetes-read 8001:8000
```

```powershell
# Terminal 2
kubectl port-forward deployment/mcp-kubernetes-write 8002:8000
```

| Serveur | Endpoint | Authentification |
|---|---|---|
| READ | `http://127.0.0.1:8001/mcp` | `Authorization: Bearer <clé READ>` |
| WRITE | `http://127.0.0.1:8002/mcp` | `Authorization: Bearer <clé WRITE>` |

Les serveurs écoutent sur `127.0.0.1` à l'intérieur du pod. Les URL sont accessibles depuis la machine qui lance les port-forwards, et non directement depuis les autres pods ou ordinateurs. Relancer les port-forwards après le remplacement des pods.

## 8. Intégration avec l'assistant IA

Configurer deux connexions MCP distinctes, en mode Streamable HTTP, avec les URL et en-têtes précédents. Récupérer les clés dans le terminal autorisé si nécessaire :

```powershell
$env:MCP_READ_KEY = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl get secret mcp-read-auth -o jsonpath='{.data.token}')))
$env:MCP_WRITE_KEY = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl get secret mcp-write-auth -o jsonpath='{.data.token}')))
```

Le client doit initialiser la connexion, découvrir les outils avec `tools/list`, puis invoquer l'outil approprié via `tools/call`. Ne pas transmettre les clés dans les prompts du LLM. L'assistant doit distinguer explicitement une simulation d'une modification réellement exécutée.

Exemples de questions pour la démonstration :

| Demande | Outil attendu |
|---|---|
| Quels sont les pods en erreur ? | `list_pods` |
| Combien de réplicas de bc-api sont prêts ? | `describe_deployment` |
| Quels événements expliquent l'échec des pods ? | `get_events` |
| Affiche les 30 dernières lignes du pod sélectionné. | `get_logs` |
| Simule le passage de bc-api à cinq réplicas. | `scale_deployment` |
| Simule un redémarrage de bc-api. | `restart_rollout` |
| Simule un retour de bc-api à une révision existante. | `rollback` |

Exemple de test direct sur un serveur stateless déployé, après initialisation MCP par le client :

```powershell
$body = @{
    jsonrpc = "2.0"
    id = 1
    method = "tools/call"
    params = @{
        name = "list_pods"
        arguments = @{ namespace = "default" }
    }
} | ConvertTo-Json -Depth 10

Invoke-RestMethod -Uri "http://127.0.0.1:8001/mcp" `
    -Method Post `
    -Headers @{
        Authorization = "Bearer $env:MCP_READ_KEY"
        Accept = "application/json, text/event-stream"
        "MCP-Protocol-Version" = "2025-11-25"
    } `
    -ContentType "application/json" -Body $body
```

Pour le serveur WRITE, un appel `scale_deployment` avec `name=bc-api`, `replicas=5`, `namespace=default` renvoie, si le Deployment existe et l'appel est autorisé :

```json
{
  "deployment": "bc-api",
  "replicas": 5,
  "dry_run": true,
  "message": "Scaling simule"
}
```

Le nombre affiché est celui de la simulation, pas une preuve de modification du cluster.

## 9. Sécurité

### 9.1. RBAC et séparation des privilèges

| Permission | READ | WRITE |
|---|---|---|
| Lire pods, événements, logs, Deployments, ReplicaSets | Oui | Oui (nécessaire notamment au rollback) |
| Modifier le Deployment `bc-api` | Non | Oui, via son ServiceAccount ; outil MCP limité au dry-run |
| Modifier un autre Deployment | Non | Non |
| Supprimer un Deployment | Non | Non |
| Lire les Secrets via ces rôles | Non | Non |

```powershell
kubectl auth can-i list pods --as=system:serviceaccount:default:mcp-k8s-read -n default
kubectl auth can-i patch deployment/bc-api --as=system:serviceaccount:default:mcp-k8s-read -n default
kubectl auth can-i patch deployment/bc-api --as=system:serviceaccount:default:mcp-k8s-write -n default
kubectl auth can-i delete deployment/bc-api --as=system:serviceaccount:default:mcp-k8s-write -n default
```

Résultats attendus : `yes`, `no`, `yes`, `no`.

### 9.2. Authentification HTTP

Les clés Bearer sont distinctes des jetons des ServiceAccounts Kubernetes. Le middleware utilise une comparaison `secrets.compare_digest` et rejette les clés manquantes ou incorrectes avec HTTP 401. Les clés sont injectées dans le pod par `secretKeyRef`.

```powershell
curl.exe -i -X POST http://127.0.0.1:8001/mcp
curl.exe -i -X POST http://127.0.0.1:8001/mcp -H "Authorization: Bearer incorrect"
curl.exe -i -X POST http://127.0.0.1:8002/mcp -H "Authorization: Bearer $env:MCP_READ_KEY"
```

### 9.3. Confirmation humaine locale

Pour un opérateur habilité, en dehors du serveur HTTP :

```powershell
$env:K8S_READ_TOKEN = kubectl create token mcp-k8s-read --duration=8h
$env:K8S_WRITE_TOKEN = kubectl create token mcp-k8s-write --duration=8h
$env:K8S_SERVER = kubectl config view --context=minikube --minify -o "jsonpath={.clusters[0].cluster.server}"
$env:K8S_CA_DATA = kubectl config view --context=minikube --minify --flatten --raw -o "jsonpath={.clusters[0].cluster.certificate-authority-data}"
uv run python -m mcp_kubernetes.execute scale bc-api --replicas 5
```

Saisir `NON` pour démontrer le refus. Saisir `CONFIRMER` uniquement si la modification réelle est souhaitée et autorisée. Le HPA de `bc-api`, s'il est actif, peut ensuite ajuster le nombre de réplicas. Ne jamais donner ces jetons Kubernetes ou un accès shell à l'assistant.

### 9.4. Limitation de fréquence et audit

Le rate limiter autorise 30 appels d'outils par fenêtre de 60 secondes, par processus. Les entrées d'audit comportent un horodatage UTC, un identifiant de requête, un acteur, l'outil, le statut et les paramètres. Les sorties des outils et les clés d'authentification ne sont pas enregistrées par `audit_call`.

Les deux fichiers `/app/logs/audit.jsonl` sont conservés séparément dans des PVC de 1 Gi. L'audit de l'exécuteur local est dans `logs/audit.jsonl` sur la machine de l'opérateur, et non dans les PVC.

```powershell
kubectl exec deployment/mcp-kubernetes-read -c mcp -- cat /app/logs/audit.jsonl
kubectl exec deployment/mcp-kubernetes-write -c mcp -- cat /app/logs/audit.jsonl
```

## 10. Tests et résultats

### 10.1. Tests automatisés

| Cas Pytest | Nombre de cas |
|---|---:|
| Scaling avec et sans dry-run (API simulée) | 2 |
| Nombre de réplicas invalide (-1 et 11) | 2 |
| Confirmation et refus humains | 2 |
| Limitation de fréquence | 1 |
| **Total** | **7** |

```mermaid
pie showData
    title Tests unitaires initiaux exécutés
    "Réussis" : 7
```

Les sept tests initiaux ont réussi ; ces tests ne constituent pas une couverture exhaustive des sept outils. Le test d'exécution réelle utilise une API mockée.

### 10.2. Validation manuelle sur Minikube (13 décembre 2026)

| Test | Observation |
|---|---|
| Découverte READ / WRITE | 4 + 3 outils visibles dans Inspector |
| Appel `list_pods` via HTTP | 20 pods retournés lors d'un essai avant ajout des PVC |
| Appel `scale_deployment` via HTTP | `replicas=5`, `dry_run=true` |
| Requête sans clé ou clé invalide | HTTP 401 |
| Clé READ sur endpoint WRITE | HTTP 401, avec clé READ non vide |
| Initialisation MCP avec clés valides | Réponses JSON-RPC 2.0 pour les deux serveurs |
| Appels READ et WRITE après montage PVC | Entrées STARTED et SUCCESS |
| Volumes | 2 PVC `Bound` de 1 Gi, écriture autorisée dans les deux pods |
| Persistance | Les mêmes entrées et identifiants ont été retrouvés lors de la vérification suivante ; confirmer le remplacement des pods avec `kubectl rollout status` si nécessaire |

Les anciens pods `api` en erreur de configuration ou de téléchargement d'image appartiennent à des workloads de test distincts. Ils fournissent des exemples de diagnostic et ne signifient pas que les serveurs MCP sont en échec.

### 10.3. Intégration continue

```mermaid
flowchart LR
    G[Push / Pull request] --> U[Installation uv et Python]
    U --> D[uv sync --locked]
    D --> T[7 cas Pytest]
    T --> B[Docker build]
    B --> I[Import du serveur dans le conteneur]
```

Le pipeline `MCP Kubernetes CI` exécute les tests, construit une image de validation et vérifie l'import du serveur dans le conteneur. Le tag utilisé par la CI est `1.0` ; le manifeste local référence `1.3`. Le déploiement Minikube reste manuel (CI, pas de CD automatique).

[Dernier pipeline vérifié — succès](https://github.com/AymnBen/projet-mcp/actions/runs/49163104681)

## 11. Limites et améliorations

- Authentification HTTP par clés statiques partagées par rôle ; pas d'identification individuelle, d'OAuth ni de TLS côté application. Garder l'accès local via port-forward.
- L'identité WRITE Kubernetes possède des permissions de modification effectives : la simulation est imposée par le code MCP, non par une politique d'admission Kubernetes. En cas de compromission du serveur, cette séparation n'est pas une barrière absolue.
- La confirmation humaine est disponible dans le CLI local, mais n'est pas encore intégrée au parcours de l'assistant IA. Ne pas présenter une simulation comme une action exécutée.
- Le rate limiter est en mémoire, par processus ; il est réinitialisé au redémarrage. Les requêtes rejetées par le middleware HTTP ne sont pas journalisées par `audit_call`.
- Les journaux ne sont ni immuables ni sauvegardés hors du cluster ; leur conservation dépend des PVC. L'audit utilise des acteurs génériques (`mcp`, `local-operator`).
- Les logs Kubernetes retournés peuvent contenir des informations sensibles : prévoir filtrage et contrôle d'accès avant une utilisation réelle.
- Étendre les tests automatisés aux autres outils, aux abus d'authentification et au contrôle des accès ; valider l'intégration complète avec MinIO et l'assistant IA.

## 12. Conclusion

Le composant Kubernetes fournit une base opérationnelle pour l'administration MLOps assistée par MCP : lecture contrôlée, simulation des modifications, séparation des identités, audit persistant et déploiement reproductible. Il est adapté à une démonstration universitaire locale. L'intégration des composants du groupe et le durcissement des protections restent nécessaires avant une utilisation en production.
