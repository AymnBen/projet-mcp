# Serveur MCP MinIO - Gestion de modèles ML

Ce serveur MCP (Model Context Protocol) permet à un assistant IA d'interagir de manière sécurisée avec un stockage objet MinIO. Il est conçu pour gérer le cycle de vie des modèles d'apprentissage automatique (consultation, métadonnées, liens de téléchargement et promotion).

## 🛠️ Outils exposés (Tools)

Le serveur expose 6 outils, conformes aux exigences du projet :

1. **`list_buckets`** : Liste tous les buckets accessibles par l'utilisateur.
2. **`list_objects`** : Liste les objets d'un bucket spécifique, avec la possibilité de filtrer par préfixe (ex: `v1/`).
3. **`get_model_versions`** : Détecte et liste les versions de modèles disponibles (basé sur les dossiers de premier niveau).
4. **`get_model_metadata`** : Lit et retourne le fichier `info.json` d'une version spécifique (métriques, algorithmes, etc.).
5. **`create_presigned_url`** : Génère une URL temporaire (1 heure par défaut) pour télécharger un fichier de modèle sans exposer les identifiants.
6. **`promote_model`** : Copie un modèle d'une version source vers une version cible. **Sécurité** : mode `dry_run=True` par défaut pour simuler l'action avant toute écriture réelle.

## 🔒 Sécurité et Architecture

Le serveur applique le principe du moindre privilège :
- **Comptes dédiés** : L'application n'utilise jamais le compte root de MinIO.
  - `mcp-reader` : Droits de lecture et listage uniquement (`s3:GetObject`, `s3:ListBucket`).
  - `mcp-writer` : Droits de lecture et de copie (`s3:PutObject`), sans droit de suppression.
- **Validation des entrées** : Les noms de buckets et les chemins d'objets sont validés (protection contre les traversées de répertoire `../` et les noms invalides).
- **Audit Log** : Chaque appel d'outil (succès ou échec) est journalisé dans un fichier local `audit.log`.
- **Gestion des secrets** : Les identifiants sont stockés dans un fichier `.env` local, qui est exclu de Git.

## 📋 Prérequis

- Python 3.12+
- [uv](https://github.com/astral-sh/uv) (gestionnaire de paquets)
- Un cluster Kubernetes (Minikube) avec MinIO déployé (via `kubectl port-forward svc/minio 9000:9000 9001:9001`).
- Les comptes `mcp-reader` et `mcp-writer` créés dans MinIO avec les politiques appropriées.

## 🚀 Installation

1. **Cloner le dépôt et se placer sur la branche** :
   ```bash
   git clone https://github.com/AymnBen/projet-mcp.git
   cd projet-mcp
   git checkout feature/minio

2. **Installer les dépendances** :
    ```bash
    uv sync

3. **Configurer l'environnement** :
Copier le fichier d'exemple et remplir les valeurs :

cp .env.example .env
Note : Ne jamais commiter le fichier .env.

4. Lancer le serveur (mode stdio) :

bash
uv run python -m mcp_minio.server
🐳 Conteneurisation (Docker)
Le serveur est prêt à être déployé dans un conteneur :

bash
docker build -t mcp-minio-server:latest -f mcp_minio/Dockerfile .
docker run --rm --env-file .env mcp-minio-server:latest
🧪 Tests automatisés
Le projet inclut des tests unitaires pour valider les cas nominaux et les cas d'abus (validation des entrées) :

bash
uv run pytest tests/ -v
📂 Structure du projet (partie MinIO)
text
mcp_minio/
├── minio_client.py      # Création du client MinIO (lecture/écriture)
├── server.py            # Définition du serveur MCP et des 6 outils
├── security.py          # Validation des entrées et journal d'audit
├── policies/            # Politiques JSON MinIO (lecture/écriture)
├── Dockerfile           # Image Docker pour le déploiement
└── README.md            # Ce fichier
🤝 Intégration avec l'assistant IA (Personne 3)
Pour intégrer ce serveur dans l'assistant IA, il suffit de configurer le client MCP (ex: Claude Desktop) pour exécuter la commande suivante :

json
{
  "mcpServers": {
    "minio-mcp": {
      "command": "uv",
      "args": ["run", "python", "-m", "mcp_minio.server"]
    }
  }
}
