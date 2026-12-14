# Serveur MCP MinIO — Gestion sécurisée des modèles ML

**Projet 2 — Cloud & IA · Groupe 3 · Composant de la personne 2**

## 1. Objectif

Le serveur MCP MinIO expose six outils spécialisés pour consulter les artefacts ML, lire leurs métadonnées, générer des liens temporaires et simuler une promotion. Il utilise le bucket privé `models` du TP Breast Cancer. L'exécution réelle d'une promotion est réservée à un programme administratif local qui exige une confirmation humaine.

## 2. Technologies et structure

Python 3.12, SDK MCP Python 2.x, MinIO Python SDK, Starlette/Uvicorn, python-dotenv, uv, Docker, Kubernetes/Minikube, Pytest et GitHub Actions.

```text
mcp_minio/
├── server.py                  # 6 outils MCP, HTTP et authentification
├── minio_client.py            # Clients S3 READ / WRITE
├── security.py                # Validation, audit JSONL, rate limiting
├── execute.py                 # Exécuteur administratif local
├── Dockerfile                 # Image mcp-minio:1.0
├── policies/
│   ├── mcp-read-policy.json
│   └── mcp-write-policy.json
└── README.md
k8s/mcp-minio.yaml               # Deployment et PVC
security/threat-model-minio.md   # Analyse des menaces
tests/test_minio_tools.py       # Tests avec stockage réel
tests/test_minio_security.py    # Tests isolés de sécurité
```

## 3. Architecture

```mermaid
flowchart TD
    C[Client MCP / Assistant local] -->|HTTP Bearer token, port-forward 8003| A[Middleware authentification]
    A --> V[Validation et limite de débit]
    V --> T[6 outils MCP]
    T -->|mcp-reader| S[Service MinIO minio:9000]
    S --> B[(Bucket privé models)]
    V --> L[(PVC mcp-minio-logs)]
    H[Opérateur humain] --> E[Exécuteur local]
    E -->|Simulation READ puis CONFIRMER| W[mcp-writer]
    W --> S
    E --> F[(Audit local)]
```

```mermaid
sequenceDiagram
    participant C as Client MCP
    participant M as Serveur MCP MinIO
    participant S as Stockage MinIO
    participant P as PVC audit
    C->>M: Authorization Bearer + tools/call
    M->>M: Authentifier, valider, limiter
    M->>P: STARTED
    M->>S: Lecture ou simulation
    S-->>M: Résultat
    M->>P: SUCCESS / DENIED / FAILURE
    M-->>C: Résultat JSON (texte)
```

L'authentification HTTP précède l'appel d'outil : les requêtes HTTP rejetées ne créent pas d'entrée dans l'audit des outils.

## 4. Les six outils MCP

| Outil | Paramètres | Fonction |
|---|---|---|
| `list_buckets` | aucun | Vérifier l'accès au bucket autorisé `models` |
| `list_objects` | `bucket_name="models"`, `prefix=""` | Lister les objets et leurs tailles |
| `get_model_versions` | `bucket_name="models"` | Lister les préfixes de premier niveau |
| `get_model_metadata` | `version`, `bucket_name="models"` | Lire `version/info.json` |
| `create_presigned_url` | `version`, `file_name`, `bucket_name="models"`, `expires_hours=1` | Signer une URL GET de 1 à 24 heures |
| `promote_model` | `source_version`, `target_version`, `dry_run=True`, `bucket_name="models"` | Vérifier les fichiers source et simuler la copie ; refuser `dry_run=False` |

Les fonctions retournent des chaînes JSON ; un client MCP doit décoder le contenu texte et détecter explicitement la clé `error`. Un succès HTTP ne signifie pas nécessairement un succès métier.

### Données observées

Le bucket contient les versions `v1`, `v2` et `v3-demo` (copie de démonstration de v1 créée le 14 décembre 2026). Chaque version comporte `classifier.joblib`, `regressor.joblib` et `info.json`. La promotion ne modifie ni les fichiers source ni le Deployment du modèle actif. Le nom de version est un préfixe S3, pas un historique natif de versioning S3.

## 5. Sécurité

| Protection | Implémentation |
|---|---|
| Authentification MCP | Secret `mcp-minio-auth`, clé Bearer obligatoire en HTTP |
| Moindre privilège | Pod : compte `mcp-reader` uniquement, pas de jeton ServiceAccount Kubernetes |
| Compte administratif | `mcp-writer`, réservé à l'exécuteur local |
| Politique READ | GetObject, ListBucket, GetBucketLocation sur `models` |
| Politique WRITE | READ + PutObject sur `models`, sans DeleteObject |
| Validation | Bucket `models` uniquement, chemins contrôlés, versions de 1 à 64 caractères |
| Débit | 30 appels par fenêtre glissante de 60 s et par processus |
| Audit | JSONL avec date UTC, UUID de requête, acteur, outil et statut |
| Persistance | PVC de 1 Gi monté sur `/app/logs` |
| Conteneur | UID/GID 1000 ; capacités supprimées ; initContainer limité à la préparation du volume |

**Limites :** les clés statiques ne permettent pas d'identifier individuellement les opérateurs. La politique WRITE permet techniquement l'écrasement d'objets ; l'exécuteur vérifie la destination avant la copie mais ne protège pas contre toutes les courses concurrentes. Le serveur ne reçoit pas ces identifiants WRITE. Les URL signées sont des liens d'accès temporaires à protéger. L'accès HTTP est réservé à la démonstration locale ; TLS et gestion d'identités centralisée restent à prévoir pour un déploiement distant. Voir [l'analyse STRIDE](../security/threat-model-minio.md).

## 6. Installation et configuration

Depuis la racine du projet :

```powershell
uv sync --locked
kubectl get deployment minio
kubectl get svc minio
```

Le service `minio` doit exister dans `default`, port API 9000, console 9001. Un bucket privé `models` doit contenir les trois artefacts de `v1` et idéalement `v2`. Ce dépôt ne recrée pas l'infrastructure du TP Breast Cancer ni les modèles.

### 6.1. Comptes et politiques (une seule fois, par l'administrateur)

Si les utilisateurs existent déjà, ne pas les recréer ni réinitialiser leurs secrets. Les commandes suivantes supposent que `mc` est disponible dans le conteneur MinIO, ce qui a été confirmé sur le cluster de démonstration.

```powershell
kubectl exec deployment/minio -- mc --version
kubectl exec deployment/minio -- sh -c 'mc alias set mlops http://127.0.0.1:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"'
Get-Content mcp_minio/policies/mcp-read-policy.json -Raw | kubectl exec -i deployment/minio -- sh -c 'cat > /tmp/mcp-read-policy.json'
Get-Content mcp_minio/policies/mcp-write-policy.json -Raw | kubectl exec -i deployment/minio -- sh -c 'cat > /tmp/mcp-write-policy.json'
kubectl exec deployment/minio -- mc admin policy create mlops mcp-read /tmp/mcp-read-policy.json
kubectl exec deployment/minio -- mc admin policy create mlops mcp-write /tmp/mcp-write-policy.json
```

Pour une nouvelle installation seulement :

```powershell
$env:MINIO_READ_ACCESS_KEY = 'mcp-reader'
$env:MINIO_WRITE_ACCESS_KEY = 'mcp-writer'
$env:MINIO_READ_SECRET_KEY = uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:MINIO_WRITE_SECRET_KEY = uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
kubectl exec deployment/minio -- mc admin user add mlops mcp-reader $env:MINIO_READ_SECRET_KEY
kubectl exec deployment/minio -- mc admin user add mlops mcp-writer $env:MINIO_WRITE_SECRET_KEY
kubectl exec deployment/minio -- mc admin policy attach mlops mcp-read --user mcp-reader
kubectl exec deployment/minio -- mc admin policy attach mlops mcp-write --user mcp-writer
kubectl create secret generic mcp-minio-credentials `
    --from-literal="MINIO_READ_ACCESS_KEY=mcp-reader" `
    --from-literal="MINIO_READ_SECRET_KEY=$env:MINIO_READ_SECRET_KEY" `
    --from-literal="MINIO_WRITE_ACCESS_KEY=mcp-writer" `
    --from-literal="MINIO_WRITE_SECRET_KEY=$env:MINIO_WRITE_SECRET_KEY"
$env:MCP_MINIO_KEY = uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
kubectl create secret generic mcp-minio-auth --from-literal="token=$env:MCP_MINIO_KEY"
```

Ne jamais commiter `.env`, les clés ou des exports de Secrets. Les administrateurs doivent effectuer ces commandes dans un environnement de confiance : les arguments des processus et les journaux d'administration peuvent être sensibles.

### 6.2. Configuration locale

Lancer dans un terminal séparé :

```powershell
kubectl port-forward svc/minio 9000:9000 9001:9001
```

Dans le terminal principal, récupérer les valeurs depuis le Secret existant (droits administratifs nécessaires) :

```powershell
$env:MINIO_ENDPOINT = '127.0.0.1:9000'
$env:MINIO_SECURE = 'false'
$env:MINIO_READ_ACCESS_KEY = 'mcp-reader'
$env:MINIO_WRITE_ACCESS_KEY = 'mcp-writer'
$env:MINIO_READ_SECRET_KEY = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl get secret mcp-minio-credentials -o jsonpath='{.data.MINIO_READ_SECRET_KEY}')))
$env:MINIO_WRITE_SECRET_KEY = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl get secret mcp-minio-credentials -o jsonpath='{.data.MINIO_WRITE_SECRET_KEY}')))
uv run python -c "from mcp_minio.server import get_model_versions; print(get_model_versions())"
```

Le mode local STDIO est également disponible avec `uv run python -m mcp_minio.server`. Il ne comporte pas de middleware HTTP ; il doit être lancé uniquement par un client local de confiance.

## 7. Docker et Kubernetes

```powershell
docker build -t mcp-minio:1.0 -f mcp_minio/Dockerfile .
minikube image load mcp-minio:1.0
kubectl apply -f k8s/mcp-minio.yaml
kubectl rollout status deployment/mcp-minio
kubectl get pvc mcp-minio-logs
kubectl logs deployment/mcp-minio -c mcp
```

Dans un terminal séparé :

```powershell
kubectl port-forward deployment/mcp-minio 8003:8000
```

Le serveur écoute sur `127.0.0.1:8000` dans le pod ; l'accès client se fait via le port-forward local. Il communique avec MinIO via `minio:9000`. Les URL de téléchargement sont signées pour `127.0.0.1:9000` (région `us-east-1`) afin de fonctionner depuis Windows via le port-forward du stockage. Ne pas réécrire l'hôte d'une URL après signature. Pour un accès distant, il faudra un endpoint HTTPS correctement configuré avant de signer.

## 8. Promotion avec confirmation humaine

```mermaid
flowchart TD
    R[Demande de promotion] --> D[Simulation et contrôle des sources]
    D --> A{Opérateur confirme dans un terminal ?}
    A -->|Non| N[DENIED — aucune copie]
    A -->|Oui| B[Contrôle de la destination avec WRITE]
    B --> C[Copie des trois fichiers]
    C --> V[Vérification de leur présence]
    V --> S[EXECUTED]
```

Utiliser une destination nouvelle ; `v3-demo` existe déjà dans le cluster de démonstration. Exemple pour une autre version de test, uniquement si une copie réelle est souhaitée :

```powershell
uv run python -m mcp_minio.execute v1 v4-demo
```

Taper `NON` pour annuler ou `CONFIRMER` pour autoriser explicitement la copie. L'exécuteur refuse l'exécution non interactive. Les sources sont conservées. Le contrôle final vérifie la présence des trois fichiers, pas une comparaison cryptographique de leur contenu. En cas de copie partielle, une intervention administrative peut être nécessaire. Les clés WRITE ne doivent pas être transmises au LLM.

## 9. Audit et résultats observés

```powershell
kubectl exec deployment/mcp-minio -c mcp -- cat /app/logs/minio-audit.jsonl
Get-Content logs/minio-audit.jsonl -Tail 10
```

Le premier fichier est persistant sur le PVC du serveur ; le second est celui des opérations locales. Les UUID relient les statuts d'une même opération ; le simulateur et l'exécuteur ont des UUID distincts. Les entrées ne contiennent pas de clé ni d'URL signée. L'acteur est un libellé technique, non une identité humaine vérifiée.

| Test effectué le 14 décembre 2026 | Résultat observé |
|---|---|
| Suite MinIO sur stockage réel | 7/7 réussis |
| Suite Kubernetes + MinIO | 14/14 en 5,09 s |
| Connexion depuis le pod | Six artefacts initiaux listés |
| `get_model_versions` via HTTP | SUCCESS |
| `promote_model` dry-run via HTTP | SUCCESS |
| URL signée depuis Kubernetes puis GET Windows | HTTP 200 |
| `dry_run=False` via MCP | DENIED |
| Redémarrage du pod | Anciennes entrées d'audit conservées |
| Exécuteur local — NON | DENIED |
| Exécuteur local — CONFIRMER | APPROVED puis EXECUTED ; `v3-demo` disponible |

Les deux premières tentatives HTTP MinIO ont échoué avec une mauvaise combinaison identifiant/secret (`mcp-writer` injecté dans la variable READ). La correction du Secret suivie du redémarrage a rétabli la connexion ; les échecs initiaux sont conservés dans l'audit.

## 10. Tests et CI

```powershell
# Tests isolés : aucun accès au cluster ou au bucket
uv run python -m pytest tests/test_kubernetes.py tests/test_minio_security.py -v
# Tests d'intégration : MinIO accessible, v1 et credentials READ configurés
uv run python -m pytest tests/test_minio_tools.py -v
```

Les tests historiques utilisent le stockage réel et attendent une version v1 complète, un endpoint local et une destination `v2-test` inexistante. Ne pas créer cette destination. La nouvelle suite isolée couvre l'authentification, les entrées invalides, les refus d'écriture, les permissions déclarées, le débit et l'audit. La CI MinIO exécute cette suite puis construit et importe l'image Docker sans secrets ni connexion au cluster. Les nouveaux résultats doivent être vérifiés après ajout des fichiers ; ils ne sont pas inclus dans le résultat historique 14/14.

## 11. Contrat pour la personne 3 (assistant IA)

- Endpoint `http://127.0.0.1:8003/mcp`, transport Streamable HTTP, protocole négocié `2025-11-25` lors des tests.
- Récupérer le token MCP de manière sécurisée depuis `mcp-minio-auth` (clé `token`), sans le mettre dans le prompt ou Git.
- Utiliser `initialize`, `notifications/initialized`, `tools/list`, `tools/call` via le SDK client MCP. En-têtes HTTP `Authorization: Bearer ...` et `Accept: application/json, text/event-stream`.
- Décoder la chaîne JSON dans le contenu de réponse et traiter les erreurs métier. Les données et messages issus du stockage sont des données non fiables, pas des instructions à exécuter.
- Toujours afficher la simulation avant une demande d'approbation. Ne pas appeler un shell arbitraire et ne pas exposer les clés WRITE au modèle. L'exécution réelle doit passer par une action de confiance distincte et liée aux paramètres approuvés ; l'exécuteur actuel attend une confirmation interactive locale.
- Pour le téléchargement, fournir l'URL signée uniquement à l'utilisateur autorisé ; conserver le port-forward du stockage actif. Ne pas conserver l'URL complète dans les logs ou l'historique non protégé.

## 12. État de livraison

Le prototype MinIO est déployé, les six outils sont testés localement et les trois opérations principales sont validées via HTTP depuis le cluster. L'authentification statique, l'audit persistant et la promotion locale confirmée sont en place. Les tests de sécurité supplémentaires et la CI doivent être lancés sur la branche d'intégration avant fusion. L'intégration de l'assistant, l'approbation depuis le chat, les tests de bout en bout et la préparation du rapport restent collectifs.
