# Architecture

## Principe

La plateforme ne recompile pas les applications. Le développeur reste responsable de son build et signe le RPM avec sa clé GPG. La plateforme vérifie cette signature, analyse le paquet, fait modérer la soumission, puis publie le binaire approuvé dans un dépôt unique.

Ce modèle ne prouve pas que le binaire correspond à un code source donné. La sécurité repose donc sur la signature développeur, les contrôles automatisés, les tests dynamiques et la revue humaine.

## Composants cibles

- **Django** : portail développeur, modération, catalogue web et API ;
- **PostgreSQL** : métadonnées, clés, soumissions et journal d’audit ;
- **stockage privé S3 compatible** : RPM et rapports d’analyse ;
- **workers Celery** : vérifications et analyses asynchrones ;
- **outils RPM/GPG isolés** : vérification des signatures et inspection des paquets ;
- **générateur de dépôt** : métadonnées RPM signées avec une clé détenue par la plateforme ;
- **API publique en lecture** : catalogue pour le web et un futur client mobile.

SQLite et l’exécution synchrone sont acceptables pour le PoC local.

## États d’une soumission

```text
pending_analysis
  ├── rejected             (contrôle automatique bloquant)
  └── pending_moderation   (contrôles automatiques terminés)
          ├── rejected     (décision humaine)
          └── approved     (décision humaine)
                  └── published
```

Une soumission rejetée ou publiée est immuable. Toute nouvelle version crée une nouvelle soumission.

## Contrôles à l’ingestion

- authentification par jeton révocable, limité aux paquets du développeur ;
- clé GPG enregistrée et vérifiée ;
- signature RPM valide et signataire correspondant au développeur ;
- paquet autorisé pour ce développeur ;
- version RPM strictement supérieure à la dernière version publiée ;
- empreinte SHA-256 enregistrée avant analyse ;
- taille et type de fichier limités.

## Analyses automatiques

Le PoC définit une interface de contrôles remplaçable. La version de production devra notamment inclure :

- validation de la signature avec un trousseau GPG isolé ;
- inspection des métadonnées avec les outils RPM, sans faire confiance aux seul champs du formulaire ;
- analyse antivirus ;
- contrôle des dépendances et des permissions Sailjail ;
- comparaison des permissions avec la version précédente ;
- installation et test comportemental dans une VM Sailfish OS jetable ;
- détection de contenu suspect et scan des licences.

## Modération et publication

Un modérateur consulte le rapport, l’historique du développeur et le diff de permissions. Sa décision est journalisée avec son identité, son motif et l’empreinte exacte du binaire.

Le dépôt de production doit être régénéré depuis les versions approuvées, puis ses métadonnées doivent être signées avec une clé plateforme conservée hors des workers. La clé privée ne figure jamais dans ce dépôt Git.

## API cible

- `POST /api/v1/keys/` : enregistrer une clé publique ;
- `POST /api/v1/keys/<id>/verify/` : vérifier la possession de la clé ;
- `POST /api/v1/submissions/` : soumettre un RPM signé ;
- `GET /api/v1/submissions/<uuid>/` : suivre une soumission ;
- `GET /api/v1/apps/` : consulter le catalogue public ;
- webhooks de changement de statut pour les CI.

## Limites assumées du PoC

- pas de construction de paquets par la plateforme ;
- pas de preuve de reproductibilité du build ;
- pas de sandbox de production ni de stockage S3 ;
- pas de signature réelle du dépôt sans outils système et clé dédiée ;
- pas d’application mobile dans ce premier jalon.
