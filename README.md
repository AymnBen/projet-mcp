# Projet MCP — Administration MLOps

**Université Mundiapolis · Cloud & IA · Projet 2 · Groupe 3**

Ce projet relie un assistant IA à des outils spécialisés pour administrer un cluster Kubernetes et consulter ou promouvoir les modèles ML stockés dans MinIO. L'objectif est de privilégier des opérations structurées, contrôlées et auditées plutôt qu'un accès libre aux commandes système.

## Architecture

```mermaid
flowchart TD
    U[Administrateur MLOps] --> A[Assistant IA — à intégrer]
    A --> R["MCP Kubernetes READ :8001"]
    A --> W["MCP Kubernetes WRITE :8002"]
    A --> M["MCP MinIO :8003"]
    R --> K[API Kubernetes]
    W --> K
    M --> S["MinIO :9000 / models"]
    R --> PR[(PVC READ)]
    W --> PW[(PVC WRITE)]
    M --> PM[(PVC MinIO)]
    U --> E[Exécuteurs locaux avec confirmation]
    E --> K
    E --> S
```

## Documentation et répartition

| Composant | Responsable | Documentation | État |
|---|---|---|---|
| Kubernetes | Personne 1 | [README Kubernetes](mcp_kubernetes/README.md) | Prototype déployé et testé |
| MinIO | Personne 2 | [README MinIO](mcp_minio/README.md) | Prototype déployé et testé |
| Assistant IA | Personne 3 | [README Assistant](assistant/README.md) | Intégration à réaliser |
| Sécurité MinIO | Équipe | [Analyse de menaces](security/threat-model-minio.md) | Mesures et limites documentées |

Les 13 outils sont répartis entre trois instances. Les actions d'écriture exposées via MCP sont des simulations ; l'exécution réelle passe par un exécuteur local séparé et une confirmation humaine.

## Démarrage rapide

Prérequis : Python 3.12, uv, Docker, kubectl, Minikube ; un service MinIO et le bucket privé `models` initialisés avec les modèles attendus. Suivre les README spécialisés pour préparer les comptes, les Secrets Kubernetes, les images et les PVC.

```powershell
uv sync --locked
kubectl get deployments
kubectl get pvc
```

Après déploiement, ouvrir un terminal distinct pour chaque redirection :

```powershell
kubectl port-forward deployment/mcp-kubernetes-read 8001:8000
# Dans un autre terminal :
kubectl port-forward deployment/mcp-kubernetes-write 8002:8000
# Dans un autre terminal :
kubectl port-forward deployment/mcp-minio 8003:8000
# Dans un autre terminal :
kubectl port-forward svc/minio 9000:9000 9001:9001
```

| Endpoint local | Secret d'authentification | Outils |
|---|---|---:|
| `http://127.0.0.1:8001/mcp` | `mcp-read-auth` | 4 |
| `http://127.0.0.1:8002/mcp` | `mcp-write-auth` | 3 |
| `http://127.0.0.1:8003/mcp` | `mcp-minio-auth` | 6 |

Transport : Streamable HTTP, en-tête `Authorization: Bearer <token>`. Les Secrets ne doivent jamais être publiés dans Git. Ces adresses loopback nécessitent les redirections sur la machine du client ; elles ne sont pas des services réseau accessibles à distance.

## Tests

```powershell
# Tests sans cluster ni identifiants réels
uv run python -m pytest tests/test_kubernetes.py tests/test_minio_security.py -v
# Tests avec MinIO local, données et identifiants configurés (voir README MinIO)
uv run python -m pytest tests/test_minio_tools.py -v
```

Résultats observés le 14 décembre 2026 avant l'ajout de la suite de sécurité complémentaire : **14 tests réussis en 5,09 s** (7 Kubernetes, 7 MinIO). Les nouveaux tests doivent être exécutés avant fusion. La CI Kubernetes existante teste le code et construit son image ; la CI MinIO complémentaire vérifie les cas de sécurité sans dépendre du cluster local et construit son image. Les tests d'intégration réels restent locaux.

## Limites et prochaines étapes

- Assistant IA, Function Calling, chat, historique et approbation depuis l'interface à intégrer par la personne 3.
- Authentification par clés statiques, accès local HTTP : pas d'OAuth, de TLS distant ni d'identification individuelle.
- Les audits des serveurs utilisent des PVC ; les audits des exécuteurs restent locaux.
- La promotion MinIO ne constitue pas une transaction atomique. Ne pas lancer des promotions concurrentes vers la même destination.
- Les tests de bout en bout du projet, le rapport et la soutenance restent collectifs.
