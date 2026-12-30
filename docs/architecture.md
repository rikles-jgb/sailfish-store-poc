# Architecture et modèle de confiance

## 1. Modèle retenu

La plateforme accepte des **RPM binaires signés par les développeurs**. Elle ne recompile pas les sources et ne prétend donc pas établir une correspondance entre le binaire et un commit donné.

Les garanties sont séparées :

1. **Origine déclarée** : le RPM est signé avec une clé associée à un développeur authentifié.
2. **Intégrité à l’ingestion** : la signature est vérifiée dans un trousseau isolé contenant uniquement la clé attendue, puis le SHA-256 du fichier est enregistré.
3. **Conformité** : les métadonnées extraites par `rpm` doivent correspondre aux champs soumis.
4. **Anti-retour arrière** : une version équivalente ou plus ancienne ne peut pas remplacer une version approuvée ou publiée pour la même application et la même architecture.
5. **Revue humaine** : seul un membre du personnel peut approuver ou rejeter après analyse.
6. **Distribution** : le dépôt est régénéré avec `createrepo_c` et `repomd.xml` est signé avec une clé distincte détenue par la plateforme.

La signature développeur est vérifiée par la plateforme à l’ingestion. La signature du dépôt protège ensuite les métadonnées pendant la distribution. Ce sont deux contrôles complémentaires, pas deux preuves équivalentes.

## 2. Composants

| Composant | PoC actuel | Cible de production |
|---|---|---|
| Backend | Django 5.2 | Django derrière HTTPS et reverse proxy |
| Base | SQLite | PostgreSQL sauvegardé |
| API | vues Django JSON | même contrat, avec limitation de débit |
| Analyses | synchrones | workers Celery isolés et jetables |
| Fichiers | `MEDIA_ROOT` local, non exposé | bucket privé S3 compatible |
| Signature | `gpg`, `rpmkeys`, `rpm` | outils épinglés, trousseaux jetables, surveillance |
| Publication | `createrepo_c` + GPG | service dédié, clé plateforme en HSM ou hors ligne |
| Catalogue | templates Django + JSON | API publique versionnée et client mobile |

## 3. Modèle de données

- `Developer` : identité et état du compte développeur.
- `APIToken` : jeton nommé, révocable ; seul son hash et son préfixe sont stockés.
- `GPGKey` : clé publique, empreinte, challenge, état de vérification et révocation.
- `Application` : paquet RPM unique, propriétaire et métadonnées du catalogue.
- `Submission` : version, architecture, fichier privé, empreinte, état et reçu de publication.
- `AnalysisResult` : résultat nommé et détaillé de chaque contrôle.
- `ModerationDecision` : décision, modérateur, motif et horodatage.

Les soumissions et décisions ne sont pas modifiables depuis l’administration. Une correction passe par une nouvelle soumission.

## 4. Machine à états

```text
pending_analysis
  ├── analysis_error       (outil indisponible ou erreur d’infrastructure)
  ├── rejected             (contrôle de sécurité non satisfait)
  └── pending_moderation
          ├── rejected     (motif humain obligatoire)
          └── approved
                  └── published
```

Transitions implémentées dans :

- `store/services/analyses.py` ;
- `store/services/moderation.py` ;
- `store/services/publisher.py`.

Une erreur d’infrastructure ne doit pas être présentée comme un rejet lié à la qualité du paquet : elle produit `analysis_error` et peut être relancée avec `manage.py analyze_submission <uuid>`.

## 5. Frontières de confiance

### CI développeur

La CI possède un jeton limité à son compte et la clé privée de signature. Elle peut soumettre ses propres applications, pas celles des autres.

### API Django

L’API authentifie le jeton, vérifie la propriété de l’application et de la clé, limite la taille du fichier et enregistre le hash avant analyse. Les fichiers restent dans un stockage privé ; aucune route ne sert directement `MEDIA_ROOT`.

### Workers d’analyse

Les outils externes traitent des fichiers non fiables. En production, ils doivent tourner sans privilèges, sans accès au réseau sauf liste explicite, avec limites de temps, de mémoire et d’espace disque.

### Modération

Le personnel consulte les résultats et décide via des vues protégées par `staff_member_required` et CSRF. L’identité du modérateur et le motif sont persistés.

### Publication

Le publisher refuse de publier sans `REPO_GPG_HOMEDIR` et `REPO_KEY_FINGERPRINT`. Il recopie le RPM, vérifie son hash, régénère les métadonnées et signe `repomd.xml` avant de marquer la soumission comme publiée.

## 6. Interfaces remplaçables

Les classes sont configurées par variables d’environnement :

- `SIGNATURE_VERIFIER_CLASS` ;
- `RPM_INSPECTOR_CLASS` ;
- `REPOSITORY_PUBLISHER_CLASS`.

Cette injection permet de tester le workflow sans outils RPM. Elle ne doit pas être utilisée pour désactiver les contrôles en production.

## 7. Contrôles non encore implémentés

Le PoC ne remplace pas les analyses suivantes :

- antivirus et détection de comportements suspects ;
- validation Harbour/rpmlint ;
- extraction et comparaison des permissions Sailjail ;
- analyse des licences et dépendances ;
- installation et observation réseau/fichiers dans une VM Sailfish OS ;
- vérification différentielle de l’algorithme EVR avec `rpm.labelCompare` ;
- tests d’intégration de `RpmSignatureVerifier` sur les versions RPM/GPG cibles.

## 8. Révocation

Les jetons et clés peuvent être révoqués dans l’administration. La révocation d’une clé empêche de nouvelles soumissions avec cette clé.

Le retrait d’une version déjà publiée nécessite en production une procédure dédiée : marquage dans la base, régénération complète du dépôt sans le RPM, nouvelle signature des métadonnées et communication aux utilisateurs. Cette procédure n’est pas encore automatisée dans le PoC.
