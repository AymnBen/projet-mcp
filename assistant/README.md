
# Assistant IA - Projet MCP

## 1. Contexte

- Projet 2 : Concevoir les serveurs MCP
- Module : Cloud & IA
- Encadrant : Pr. Mohammed Ameksa

## 2. Objectifs

Développer un assistant IA permettant d'administrer
une plateforme MLOps en langage naturel.

Les principales fonctionnalités sont :

- Connexion au serveur MCP Kubernetes.
- Connexion au serveur MCP MinIO.
- Sélection automatique des outils MCP.
- Utilisation d'un modèle IA local avec Ollama.
- Interface graphique avec Streamlit.
- Historique des appels aux outils MCP.
- Mode dry-run et confirmation humaine.
- Journalisation des actions.
- Tests automatisés.

## 3. Technologies

| Technologie | Rôle                           |
| ----------- | ------------------------------- |
| Python      | Développement de l'assistant   |
| UV          | Gestion des dépendances        |
| MCP SDK     | Communication avec les serveurs |
| Ollama      | Modèle IA local                |
| HTTPX       | Communication HTTP              |
| Streamlit   | Interface graphique             |
| Pytest      | Tests automatisés              |
| Docker      | Conteneurisation                |
| GitHub      | Gestion collaborative           |

## 4. Branche de développement

`feature/assistant`

## 5. Installation

Depuis la racine du projet :

```powershell
uv sync --locked
```

## 6. État d'avancement

- [X] Préparation de l'environnement
- [X] Clonage du dépôt GitHub
- [X] Installation des dépendances
- [X] Initialisation du package assistant
- [ ] Configuration d'Ollama
- [ ] Développement du client MCP
- [ ] Développement de l'assistant IA
- [ ] Interface graphique Streamlit
- [ ] Intégration Kubernetes
- [ ] Intégration MinIO
- [ ] Sécurité et audit
- [ ] Tests automatisés
- [ ] Conteneurisation
- [ ] Intégration continue
