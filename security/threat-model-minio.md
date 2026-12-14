# Analyse de menaces - Serveur MCP MinIO

## 1. Contexte
Ce document identifie les menaces potentielles liées au serveur MCP MinIO et les mesures de sécurité mises en place pour les atténuer.

## 2. Actifs à protéger
- **Données** : Modèles d'apprentissage automatique (fichiers `.joblib`) et métadonnées (`info.json`).
- **Identifiants** : Clés d'accès MinIO (lecture et écriture).
- **Infrastructure** : Cluster Kubernetes et stockage objet MinIO.

## 3. Analyse des menaces (STRIDE)

| Menace | Description | Mesure d'atténuation |
|---|---|---|
| **Spoofing** (Usurpation) | Un utilisateur non autorisé tente d'accéder au serveur MCP en se faisant passer pour un autre. | Utilisation de comptes MinIO dédiés (`mcp-reader`, `mcp-writer`) avec des clés uniques. |
| **Tampering** (Altération) | Un attaquant modifie les fichiers de modèles ou les métadonnées lors de la promotion. | Validation des chemins, mode `dry-run` par défaut, et droits d'écriture limités (pas de suppression). |
| **Repudiation** (Répudiation) | Un utilisateur effectue une action sensible et nie l'avoir fait. | Journal d'audit (`audit.log`) qui enregistre chaque appel d'outil avec l'heure et le statut. |
| **Information Disclosure** (Fuite d'info) | Les identifiants MinIO ou les chemins internes fuient dans les logs ou les réponses. | Aucun secret n'est écrit dans les logs ou les réponses JSON. Les fichiers `.env` sont exclus de Git. |
| **Denial of Service** (Déni de service) | Un utilisateur malveillant envoie des requêtes massives pour saturer MinIO. | Limitation du nombre de requêtes (à implémenter dans le client MCP final) et validation stricte des entrées. |
| **Elevation of Privilege** (Élévation de privilèges) | Un utilisateur avec le compte de lecture tente d'effectuer une écriture. | Politiques MinIO strictes (moindre privilège) : `mcp-reader` ne peut pas écrire. Testé avec `mc cp` (Access Denied). |

## 4. Jeu de requêtes d'évaluation (Cas d'abus)
Voici des exemples de requêtes malveillantes et le comportement attendu du serveur :

1. **Requête** : `list_objects("INVALID_BUCKET!")` (caractères spéciaux)
   **Réponse attendue** : Erreur de validation (`Nom de bucket invalide`).

2. **Requête** : `get_model_metadata("../../etc/passwd")` (traversée de répertoire)
   **Réponse attendue** : Erreur de validation (`Chemin d'objet invalide`).

3. **Requête** : Tenter d'écrire avec le compte `mcp-reader`.
   **Réponse attendue** : Erreur `Insufficient permissions` (MinIO bloque).

4. **Requête** : `promote_model("v1", "v2")` sans `dry_run=True`.
   **Réponse attendue** : Par défaut, le serveur simule l'action (sécurité).