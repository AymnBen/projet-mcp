# Analyse de menaces — MCP MinIO (STRIDE)

## Périmètre et actifs

Serveur MCP HTTP local, stockage `models`, comptes MinIO READ/WRITE, secrets d'authentification, exécuteur local, journaux et liens de téléchargement. Frontières : client → middleware MCP → SDK S3 → MinIO ; opérateur → exécuteur WRITE ; serveur → PVC. Les artefacts et leurs métadonnées sont des données à traiter comme non fiables.

| STRIDE | Risque | Protection en place | Risque résiduel |
|---|---|---|---|
| Spoofing | Usurpation du client | Bearer token distinct, comparaison en temps constant, compte S3 dédié | Token partagé, pas d'identité individuelle ni TLS distant |
| Tampering | Modification d'artefacts | Pod READ seulement, dry-run, contrôle destination, confirmation locale | WRITE peut écraser des objets ; absence de transaction et de verrou distribué |
| Repudiation | Action contestée | Audit JSONL, UUID et date UTC, PVC serveur | Acteur générique, audits locaux séparés ; pas d'intégrité cryptographique des logs |
| Information disclosure | Fuite de secrets ou URL signées | Secrets hors Git, absence de clés dans l'audit, expiration des URL | URL signée réutilisable avant expiration ; accès local HTTP ; exports de Secrets sensibles |
| Denial of service | Saturation des outils | 30 appels / 60 s / processus, validation | Limite en mémoire ; pas de quota global ni de protection réseau contre DoS |
| Elevation of privilege | Écriture depuis un client READ | Politiques S3 limitées à `models`, pod sans clé WRITE, `dry_run=False` refusé | Opérateur WRITE de confiance ; approbation depuis le chat encore à intégrer |

## Cas d'évaluation

| Cas | Comportement attendu |
|---|---|
| HTTP sans token ou token incorrect | HTTP 401 |
| Bucket hors périmètre | Erreur de validation, DENIED |
| Version `../../etc/passwd` | Erreur de validation, DENIED |
| Chemin `../info.json` | Erreur de validation, DENIED |
| Expiration supérieure à 24 h | Erreur de validation, DENIED |
| Promotion `dry_run=False` via MCP | Refus, DENIED, aucun appel WRITE |
| Source et destination identiques | Refus |
| Destination existante | Refus avant la copie |
| Dépassement de 30 appels en 60 s | Refus et audit DENIED |
| Exécuteur non interactif ou refus humain | Aucune copie |
| Opérateur confirme dans le terminal | Copie vers une nouvelle version, contrôle de présence |
| Redémarrage du pod | Audit serveur conservé via PVC |

## Preuves et limites

Le 14 décembre 2026, la promotion locale refusée puis approuvée a généré `DENIED`, `APPROVED` et `EXECUTED`, et la version `v3-demo` est apparue. L'URL signée générée depuis le pod a permis un GET HTTP 200 sous Windows. Le refus de promotion via MCP et la conservation des journaux après redémarrage ont été observés. La suite MinIO sur stockage réel a réussi 7 tests ; les tests isolés complémentaires doivent être exécutés avant fusion. Les tests des politiques déclarées ne remplacent pas une vérification effective côté serveur MinIO.

Pour une mise en production : authentification individuelle, TLS, politiques d'écriture restreintes à des préfixes de destination, protection contre écrasement concurrent, approbation liée à une demande et à une identité, audit centralisé non altérable, quotas globaux et sauvegardes. Le prototype actuel n'est pas présenté comme un service de production.
