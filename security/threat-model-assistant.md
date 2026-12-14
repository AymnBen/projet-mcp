# Analyse de menaces — Assistant MLOps

## Périmètre et frontières de confiance

Le LLM est un sélecteur d'outils, pas un décideur de permissions. Les questions et les résultats MCP (notamment logs et métadonnées) sont des données non fiables. Les secrets MCP sont détenus par le client. Les identifiants directs d'écriture Kubernetes/MinIO doivent rester dans un terminal opérateur distinct. Les serveurs appliquent leurs propres contrôles RBAC et politiques MinIO.

## Analyse STRIDE

| Menace | Contrôles actuels | Risque résiduel |
|---|---|---|
| Usurpation | Jetons Bearer séparés, endpoints loopback | Pas d'identité individuelle, de TLS distant ni de rotation automatique |
| Altération / injection | Liste blanche, JSON Schema strict, validation métier, absence de commande générique, dry-run vérifié | Un LLM peut mal interpréter une question ; les résultats de lecture peuvent contenir du texte hostile |
| Répudiation | Audit JSONL, horodatage et session, identifiants de requête côté serveurs | Journaux locaux modifiables ; pas de corrélation de bout en bout garantie |
| Divulgation | Jetons hors Git, liens signés affichés séparément, pas de lien signé dans la synthèse LLM ni l'audit web | Les résultats de lecture peuvent contenir des informations sensibles ; le lien reste un droit d'accès temporaire |
| Déni de service | Limitation des appels par tour, délais HTTP et rate limiting des serveurs | Latence CPU d'Ollama, saturation possible ; pas de dispositif distribué |
| Élévation de privilèges | Namespace et bucket limités, simulations sur `bc-api`, demande à usage unique, séparation opérateur | Le détenteur de droits opérateur peut appeler l'exécuteur hors interface ; pas de signature du transfert |

## Cas à vérifier

- Jeton absent/invalide : HTTP 401 sur le serveur MCP.
- Outil inconnu ou argument inattendu : refus avant exécution.
- Namespace hors `default`, bucket hors `models`, chemin `../` : refus.
- `dry_run=false` sur une promotion : refus ; les outils Kubernetes WRITE ne publient pas ce paramètre.
- Réponse de simulation incohérente ou sans `dry_run=true` : refus de transfert.
- Refus, expiration, répétition du même identifiant : aucune commande autorisée.
- Audit web indisponible : transfert bloqué.
- URL signée : affichage temporaire local sans l'écrire dans le journal web.

## Perspectives

Authentification individuelle et TLS, gestion/rotation des secrets, corrélation et centralisation des audits, tests de sécurité de bout en bout et politique de promotion plus fine. Limiter l'accès aux fichiers de logs et à la machine de démonstration. Le prototype ne doit pas être exposé publiquement.
