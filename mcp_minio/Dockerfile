FROM python:3.12-slim

WORKDIR /app

# Installe uv
RUN pip install uv

# Copie les fichiers de configuration
COPY pyproject.toml ./

# Installe les dépendances directement dans le Python système de l'image
RUN uv pip install --system -e .

# Copie le reste du code
COPY mcp_minio/ ./mcp_minio/

# Commande par défaut pour lancer le serveur
CMD ["python", "-m", "mcp_minio.server"]