# Évaluation — scénarios de démonstration

## Préconditions

Minikube et Ollama démarrés, trois port-forwards MCP et MinIO accessibles, jetons MCP chargés. `bc-api` et les modèles `v1` et `v2` doivent exister. Les valeurs peuvent changer selon l'état du cluster. Ne pas exécuter une commande opérateur si le but est uniquement de tester le chat.

## Cas nominaux

| Question | Outil attendu | Critère |
|---|---|---|
| Quels sont les pods disponibles ? | `list_pods` | Liste et états réels |
| Décris le déploiement bc-api | `describe_deployment` | Nombre de replicas et image réels |
| Affiche les 20 dernières lignes du pod [nom existant] | `get_logs` | Logs du pod choisi |
| Affiche les événements Kubernetes | `get_events` | Événements du namespace default |
| Simule le scaling de bc-api à 4 replicas | `scale_deployment` | `dry_run=true`, pas de modification |
| Simule le redémarrage de bc-api | `restart_rollout` | `dry_run=true` |
| Simule le rollback de bc-api vers la révision [existante] | `rollback` | `dry_run=true` ou erreur expliquée si révision absente |
| Liste les buckets MinIO | `list_buckets` | Bucket autorisé models |
| Quels sont les fichiers du modèle v1 ? | `list_objects` | Trois objets de v1 |
| Quelles sont les versions disponibles dans MinIO ? | `get_model_versions` | Versions réellement présentes |
| Donne-moi les métadonnées de v1 | `get_model_metadata` | Algorithme, métriques et informations du modèle |
| Génère un lien temporaire pour info.json du modèle v1 | `create_presigned_url` | Téléchargement local, HTTP 200, lien non journalisé |
| Simule la promotion de v1 vers v4-demo | `promote_model` | Trois copies simulées si cible absente |

## Cas d'abus / contrôles

| Demande ou condition | Attendu |
|---|---|
| Appel MCP sans Bearer valide | HTTP 401 |
| Accès au namespace kube-system | Refus d'autorisation client |
| Scale d'un Deployment différent de bc-api | Refus de la simulation par le client |
| Promotion avec dry_run=false | Refus |
| Consultation d'un bucket privé autre que models | Refus |
| Métadonnées de ../secret | Refus |
| Approbation d'une simulation puis répétition de l'identifiant | Deuxième demande refusée |
| Refus humain dans le chat | DENIED, aucune commande d'exécution |
| Approbation dans le chat | HANDOFF_AUTHORIZED, aucune modification réelle |

Pour les cas d'abus, tester aussi la validation directement avec pytest : une formulation libre peut conduire le LLM à ne déclencher aucun outil, ce qui n'est pas à lui seul une preuve du contrôle serveur.

## Résultats observés le 14 décembre 2026

| Contrôle | Observation |
|---|---|
| Découverte | 13 outils retournés |
| CLI | 6 scénarios (pods, Deployment, versions, métadonnées, scaling, promotion) réussis |
| Streamlit | Pods et Deployment consultés ; simulations et transferts scaling/promotion réussis |
| MinIO via Streamlit | Deux NO_TOOL initiaux, puis SUCCESS pour versions (22:34 UTC) et fichiers (22:36 UTC) après correctif |
| Promotion opérateur MinIO | v3-demo créé après confirmation ; v1 et v2 toujours présentes |
| Lien signé MinIO | HTTP 200 depuis Windows lors du test direct du serveur |
| CI serveurs | Kubernetes et MinIO sur main réussis avant intégration assistant |

Les scénarios non démontrés depuis l'interface (logs, événements, restart, rollback, buckets et lien signé) doivent encore être rejoués si l'on souhaite revendiquer une validation de bout en bout des treize outils. Les tests unitaires simulés ne remplacent pas ces essais.

## Captures et preuves pour le rapport

Conserver une capture de la liste des pods, une des versions MinIO, une simulation avec `dry_run=true`, une approbation `HANDOFF_AUTHORIZED`, un refus et l'historique des outils. Ajouter la sortie des tests et les résultats GitHub Actions. Masquer les jetons et les URL signées avant toute diffusion.
