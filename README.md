# MCP MLOps — Assistant d'administration intelligent

**Université Mundiapolis · Module Cloud & IA · Projet 2 · Groupe 3**  
Encadrant : Pr. Mohammed AMEKSA

Application de démonstration qui permet d'administrer une plateforme MLOps en langage naturel, en reliant un assistant IA local à Kubernetes et au registre de modèles MinIO par le Model Context Protocol (MCP).

> **Sécurité par conception :** le chat consulte et simule. Les modifications réelles nécessitent un opérateur séparé, doté de permissions limitées, et une confirmation explicite supplémentaire.

## 1. Architecture générale

```mermaid
flowchart TD
    U[Administrateur MLOps] --> UI[Streamlit ou CLI]
    UI --> O[Orchestrateur Python]
    O <--> L[Ollama / Qwen3]
    O --> V[Liste blanche et JSON Schema]
    V --> C[Client MCP authentifié]
    C --> R["Kubernetes READ :8001"]
    C --> W["Kubernetes WRITE :8002 - dry-run"]
    C --> M["MinIO MCP :8003"]
    R --> K[API Kubernetes]
    W --> K
    M --> S["MinIO :9000 / models"]
    R --> AR[(PVC audit READ)]
    W --> AW[(PVC audit WRITE)]
    M --> AM[(PVC audit MinIO)]
    UI --> H[Historique et audit local]
    UI --> P[Approbation du transfert]
    P --> E[Exécuteur opérateur séparé]
    E --> K
    E --> S
```

## 2. Composants et contributions

| Partie | Composant | Documentation |
|---|---|---|
| 1 | Serveur MCP Kubernetes — 4 lectures, 3 simulations | [Guide Kubernetes](mcp_kubernetes/README.md) |
| 2 | Serveur MCP MinIO — 5 lectures, 1 simulation | [Guide MinIO](mcp_minio/README.md) |
| 3 | Assistant IA, CLI, Streamlit et validation humaine | [Guide assistant](assistant/README.md) |
| Collectif | Sécurité et évaluation | [Menaces MinIO](security/threat-model-minio.md), [menaces assistant](security/threat-model-assistant.md), [scénarios d'évaluation](docs/evaluation.md) |

Les contributions sont retracées dans l'historique Git ; le numéro de partie ne remplace pas l'attribution individuelle des commits.

## 3. Technologies

| Technologie | Rôle |
|---|---|
| Python 3.12, uv | Exécution et dépendances verrouillées |
| MCP SDK 2.x, HTTPX/HTTPX2 | Découverte et appels d'outils, transport Streamable HTTP |
| Kubernetes, Minikube, RBAC | Orchestration, comptes de service et autorisations |
| MinIO, SDK Python | Stockage objet et registre de modèles |
| Ollama, Qwen3 1.7B | Sélection d'outils en langage naturel |
| Streamlit | Interface de démonstration |
| Docker, GitHub Actions, pytest | Conteneurisation des serveurs, CI et tests |

## 4. Démarrage rapide (PowerShell)

Prérequis : Git, uv, Python 3.12, Docker, Minikube, kubectl, Ollama. Préparer les ressources, comptes, Secrets, images et PVC conformément aux guides Kubernetes et MinIO. Le cluster de démonstration doit contenir `bc-api` et le bucket `models` (avec `v1/info.json` et les artefacts de modèle). Le dépôt ne contient pas les données ni les identifiants privés.

```powershell
git clone https://github.com/AymnBen/projet-mcp.git
cd projet-mcp
uv sync --locked
kubectl get deployments
kubectl get pvc
ollama pull qwen3:1.7b
```

Si Ollama n'est pas démarré, utiliser `ollama serve` dans un terminal séparé. Ouvrir aussi un terminal distinct par port-forward :

```powershell
kubectl port-forward deployment/mcp-kubernetes-read 8001:8000
# Terminal 2
kubectl port-forward deployment/mcp-kubernetes-write 8002:8000
# Terminal 3
kubectl port-forward deployment/mcp-minio 8003:8000
# Terminal 4
kubectl port-forward svc/minio 9000:9000 9001:9001
```

| Endpoint | Secret Kubernetes | Variable client |
|---|---|---|
| `http://127.0.0.1:8001/mcp` | `mcp-read-auth` | `MCP_READ_KEY` |
| `http://127.0.0.1:8002/mcp` | `mcp-write-auth` | `MCP_WRITE_KEY` |
| `http://127.0.0.1:8003/mcp` | `mcp-minio-auth` | `MCP_MINIO_KEY` |

Dans le terminal de l'assistant :

```powershell
$env:MCP_READ_KEY = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl get secret mcp-read-auth -o jsonpath='{.data.token}')))
$env:MCP_WRITE_KEY = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl get secret mcp-write-auth -o jsonpath='{.data.token}')))
$env:MCP_MINIO_KEY = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl get secret mcp-minio-auth -o jsonpath='{.data.token}')))
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:OLLAMA_MODEL = 'qwen3:1.7b'
$env:OLLAMA_NUM_CTX = '8192'
$env:OLLAMA_NUM_PREDICT = '256'
$env:MCP_LLM_SUMMARY = '0'
uv run streamlit run app.py --server.address 127.0.0.1
```

Ouvrir <http://127.0.0.1:8501>. Alternative : `uv run python -m assistant.cli`.

Ne pas fournir les identifiants d'écriture directs Kubernetes ou MinIO au terminal de l'assistant. Configurer un terminal opérateur séparé si nécessaire (voir [guide assistant](assistant/README.md)). Ne jamais commiter les secrets, `.env`, journaux ou URL signées.

## 5. Tests et démonstration

```powershell
# Tests isolés, sans services locaux : objectif 94 tests
uv run python -m pytest tests/test_kubernetes.py tests/test_minio_security.py tests/test_assistant_tools.py tests/test_orchestrator.py tests/test_operator_handoff.py tests/test_web_session.py -v
# 7 tests d'intégration MinIO nécessitant les identifiants et le stockage local
uv run python -m pytest tests/test_minio_tools.py -v
```

Objectif de la suite complète : 101 tests (7 Kubernetes + 19 sécurité MinIO + 7 intégration MinIO + 68 assistant). Les résultats de cette suite complète doivent être confirmés après exécution. Les CI Kubernetes et MinIO sur `main` ont réussi avant l'intégration de l'assistant. La CI assistant vérifie les appels simulés, la validation, les décisions et l'historique ; elle ne constitue pas un test réel d'Ollama ou du cluster.

### Résultats de démonstration observés le 14/12/2026

- Découverte MCP : 13 outils ; liste réelle de 21 pods (18 Running, 1 Pending, 2 Succeeded).
- `bc-api` : 2 replicas prêts sur 2 au moment du test.
- MinIO : `v1`, `v2`, `v3-demo` ; métadonnées de `v1` et URL signée testée avec HTTP 200.
- Simulations scaling et promotion : `PREVIEW_OK` ; approbations : `HANDOFF_AUTHORIZED`, sans exécution depuis le chat.
- Après correction du routage MinIO : `get_model_versions` et `list_objects` réussis via Streamlit à 22:34 et 22:36 UTC.

Ces résultats décrivent un environnement de démonstration, pas un état garanti du cluster à chaque démarrage. Voir les [scénarios d'évaluation](docs/evaluation.md) pour les vérifications restantes.

## 6. Limites et perspectives

- Les URL et jetons MCP sont locaux et statiques ; pas de TLS distant, d'OAuth ni d'identité individuelle. Ne pas exposer l'application au réseau public.
- Le modèle local peut mal choisir un outil. Deux intentions MinIO explicites disposent d'un secours déterministe limité aux lectures ; il ne s'agit pas d'une garantie générale.
- Les opérations sensibles ne sont jamais exécutées automatiquement depuis le chat. Le transfert affiche une commande ; un opérateur indépendant refait la simulation et confirme dans son terminal.
- Les conversations et l'historique affiché sont en mémoire de session. Les audits serveurs sont sur PVC ; les audits web/opérateurs sont des fichiers locaux JSONL. Pas de journal inviolable ni centralisé.
- La promotion copie trois fichiers vers un nouveau préfixe : elle n'est pas atomique, ne bascule pas un alias de production et ne bloque pas toutes les courses d'écriture. Le HPA peut réajuster les replicas après scaling.
- Rapport, soutenance, démonstration et validation de la CI finale restent des livrables collectifs.
