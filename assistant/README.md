# Assistant IA — administration MLOps

## Objectif

Fournir une CLI et une interface Streamlit pour sélectionner des outils MCP en langage naturel, exécuter les lectures et les simulations, puis présenter des résultats fondés sur le cluster et le stockage. Les écritures réelles sont réservées aux exécuteurs opérateurs séparés.

## Structure

```text
app.py                     Interface Streamlit
assistant/
  config.py                Paramètres Ollama et environnement
  llm.py                   Client HTTP Ollama
  prompts.py               Instructions système
  mcp_client.py            Découverte, appels et normalisation MCP
  safety.py                Autorisation et validation JSON Schema
  orchestrator.py          Function Calling, secours ciblé et formatage
  operator_handoff.py      Demande d'approbation à usage unique
  web_session.py           Conversation, décisions et audit local
  cli.py                   Chat dans le terminal
  README.md                Ce guide
```

## Flux d'une question

```mermaid
sequenceDiagram
    actor U as Utilisateur
    participant A as Assistant
    participant L as Ollama
    participant V as Safety
    participant M as Serveur MCP
    U->>A: Question en français
    A->>M: Découverte des outils et schémas
    A->>L: Question + outils autorisés
    L-->>A: Tool call ou texte
    Note over A: Secours déterministe pour deux lectures MinIO explicites si aucun appel
    A->>V: Validation outil et arguments
    alt Appel autorisé
        V-->>A: Arguments validés
        A->>M: tools/call
        M-->>A: Résultat réel ou simulation
        A-->>U: Formatage local (ou synthèse LLM optionnelle)
    else Appel non autorisé
        A-->>U: Refus sans exécution
    end
```

## Catalogue des outils

| Serveur | Outil | Arguments (hors valeurs par défaut) | Mode |
|---|---|---|---|
| K8s READ | `list_pods` | `namespace` | Lecture |
| K8s READ | `describe_deployment` | `name`, `namespace` | Lecture |
| K8s READ | `get_logs` | `pod_name`, `namespace`, `tail_lines`, `container` | Lecture |
| K8s READ | `get_events` | `namespace` | Lecture |
| K8s WRITE | `scale_deployment` | `name`, `replicas`, `namespace` | Simulation |
| K8s WRITE | `restart_rollout` | `name`, `namespace` | Simulation |
| K8s WRITE | `rollback` | `name`, `revision`, `namespace` | Simulation |
| MinIO | `list_buckets` | aucun | Lecture |
| MinIO | `list_objects` | `bucket_name`, `prefix` | Lecture |
| MinIO | `get_model_versions` | `bucket_name` | Lecture |
| MinIO | `get_model_metadata` | `version`, `bucket_name` | Lecture |
| MinIO | `create_presigned_url` | `version`, `file_name`, `bucket_name`, `expires_hours` | Lecture |
| MinIO | `promote_model` | `source_version`, `target_version`, `bucket_name`, `dry_run` | Simulation |

Restrictions : namespace `default`, simulations Kubernetes limitées à `bc-api`, replicas de 0 à 10, logs de 1 à 200 lignes (limite de 16 000 octets côté serveur), bucket `models`, URL signée de 1 à 24 heures. Le client refuse les paramètres inconnus, les chemins invalides et une promotion avec `dry_run=false`. La révision de rollback doit exister. Les validations du client complètent, et ne remplacent pas, les politiques des serveurs.

## Installation et lancement

Suivre le [README principal](../README.md) pour les prérequis, le déploiement, les port-forwards et les trois jetons MCP. Les endpoints sont actuellement fixés à `127.0.0.1:8001`, `:8002`, `:8003` dans le client. Aucun identifiant root MinIO ou Kubernetes admin n'est requis par le chat.

Variables Ollama :

| Variable | Valeur de démonstration |
|---|---|
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` |
| `OLLAMA_MODEL` | `qwen3:1.7b` |
| `OLLAMA_TIMEOUT` | `180` |
| `OLLAMA_TEMPERATURE` | `0.1` |
| `OLLAMA_NUM_CTX` | `8192` (valeur utilisée en démo, défaut code 2048) |
| `OLLAMA_NUM_PREDICT` | `256` |
| `MCP_LLM_SUMMARY` | `0` (mode rapide), `1` (synthèse LLM optionnelle) |

```powershell
ollama list
uv sync --locked
uv run python -m assistant.cli
# Ou :
uv run streamlit run app.py --server.address 127.0.0.1
```

Le mode rapide laisse Ollama sélectionner les outils puis formate les résultats en Python. Pour les questions exactes de liste des versions et de fichiers d'une version MinIO, un routage de secours peut intervenir si le LLM ne produit aucun appel. Les appels de secours sont soumis aux mêmes autorisations. Le modèle ne choisit pas à lui seul les droits d'accès.

## Confirmation humaine

```mermaid
flowchart TD
    A[Demande] --> B[Simulation MCP]
    B --> C{Résultat dry-run cohérent}
    C -- Non --> D[Refus]
    C -- Oui --> E[Demande opérateur / 5 minutes]
    E --> F{Décision humaine}
    F -- Refus ou expiration --> D
    F -- Approbation --> G[HANDOFF_AUTHORIZED]
    G --> H[Afficher une commande opérateur]
    H --> I[Terminal séparé avec droits limités]
    I --> J[Nouvelle simulation]
    J --> K{CONFIRMER}
    K -- Non --> D
    K -- Oui --> L[Exécution réelle et audit opérateur]
```

L'interface affiche la commande exacte avant l'approbation. Le transfert ne lance jamais la commande et ne constitue pas une preuve d'exécution. L'identifiant est consommé une seule fois, et la demande expire après cinq minutes. Le bouton Refuser annule la demande. Une indisponibilité de l'audit web empêche le transfert.

### Terminal opérateur Kubernetes (séparé du chat)

Sous un contexte Kubernetes autorisé à créer les tokens des comptes de service :

```powershell
$config = kubectl config view --raw --minify --flatten -o json | ConvertFrom-Json
$env:K8S_SERVER = $config.clusters[0].cluster.server
$env:K8S_CA_DATA = $config.clusters[0].cluster.'certificate-authority-data'
$env:K8S_READ_TOKEN = kubectl create token mcp-k8s-read -n default --duration=1h
$env:K8S_WRITE_TOKEN = kubectl create token mcp-k8s-write -n default --duration=1h
# Exemple, seulement après décision explicite de l'opérateur :
uv run python -m mcp_kubernetes.execute scale bc-api --replicas 4
```

Le programme opérateur refait la simulation et demande `CONFIRMER`. Ne pas confirmer si la démonstration doit rester sans effet réel. Le HPA peut ajuster ensuite les replicas.

### Terminal opérateur MinIO (séparé du chat)

Le port-forward MinIO 9000 doit rester actif. Utiliser les comptes dédiés, jamais le compte root.

```powershell
$env:MINIO_ENDPOINT = '127.0.0.1:9000'
$env:MINIO_SECURE = 'false'
$env:MINIO_READ_ACCESS_KEY = 'mcp-reader'
$env:MINIO_WRITE_ACCESS_KEY = 'mcp-writer'
$env:MINIO_READ_SECRET_KEY = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl get secret mcp-minio-credentials -o jsonpath='{.data.MINIO_READ_SECRET_KEY}')))
$env:MINIO_WRITE_SECRET_KEY = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl get secret mcp-minio-credentials -o jsonpath='{.data.MINIO_WRITE_SECRET_KEY}')))
# Exemple, seulement si la cible n'existe pas et que la copie réelle est souhaitée :
uv run python -m mcp_minio.execute v1 v4-demo
```

L'exécution réelle doit être vérifiée dans l'audit opérateur et dans le stockage. Ne pas relancer une copie après un échec partiel sans inspection de la destination.

## Audit et historique

- Serveurs MCP : `logs/audit.jsonl` (Kubernetes), `logs/minio-audit.jsonl` (MinIO) dans les conteneurs, sur PVC.
- Exécuteurs opérateurs : fichiers locaux du même nom.
- Interface web : `logs/assistant-web-audit.jsonl` ; horodatage UTC, identifiant de session, serveur, outil et statut. Les messages de la conversation et liens signés ne sont pas enregistrés dans ce fichier.
- L'historique affiché dans Streamlit est celui de la session courante. Les anciennes métadonnées restent dans le fichier après une nouvelle conversation.
- CLI : les résultats et décisions sont affichés dans le terminal ; l'audit serveur couvre les appels exécutés. Le journal web n'est pas le journal CLI.

```powershell
Get-Content logs/assistant-web-audit.jsonl -Tail 15
```

Statuts : `SUCCESS`, `PREVIEW_OK`, `HANDOFF_AUTHORIZED`, `DENIED`, `EXPIRED`, `NO_TOOL`, `ERROR`. Une réponse sans appel n'est pas une preuve d'exécution. Les liens signés donnent accès à un fichier pendant leur période de validité et doivent rester privés.

## Tests automatisés et CI

```powershell
uv run python -m pytest tests/test_assistant_tools.py tests/test_orchestrator.py tests/test_operator_handoff.py tests/test_web_session.py -v
```

68 cas attendus : 26 client/validation, 20 orchestrateur, 14 transfert opérateur, 8 session web. Ils utilisent des réponses simulées et des fichiers d'audit temporaires ; aucun cluster ni Ollama réel n'est requis. Le pipeline `ci-assistant.yml` lance cette suite et vérifie la syntaxe de l'application. Les tests manuels de bout en bout restent nécessaires : voir [évaluation](../docs/evaluation.md).

## Limites

Le petit modèle n'assure pas un appel correct pour toutes les formulations. Le secours est limité à deux lectures explicites et non aux écritures. Les réponses et historiques de conversation ne sont pas persistés dans une base de données. Les tokens sont statiques et locaux ; l'interface n'est pas conçue comme un service multi-utilisateurs public. L'approbation web est un transfert vers un exécuteur indépendant, pas une autorisation cryptographique de l'action réelle.
