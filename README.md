# Sailfish Store PoC

Proof of concept d’une boutique communautaire pour Sailfish OS : backend Django, API de soumission de RPM signés, analyses automatiques, modération humaine et catalogue public.

> **Important — ce dépôt est un PoC, pas un store de production.** Les contrôles RPM/GPG doivent être validés sur les versions exactes des outils Sailfish OS, et les analyses antivirus, Sailjail et dynamiques restent à brancher avant toute ouverture publique.

## Principe retenu

Les développeurs gardent la maîtrise de leur build. Leur CI signe le RPM avec leur clé GPG puis l’envoie à la plateforme via une API authentifiée. La plateforme ne recompile pas le paquet.

```text
CI développeur → API Django → analyses automatiques → modération humaine
                                                   ↓
                              dépôt RPM unique signé → catalogue web/API
```

Ce modèle ne prouve pas qu’un binaire correspond à un code source. La confiance repose sur la signature développeur, les contrôles automatisés, la revue humaine et la signature du dépôt par la plateforme.

## Fonctionnalités implémentées

- jetons API révocables, stockés sous forme d’empreintes SHA-256 ;
- enregistrement de clés publiques GPG et preuve de possession par signature d’un challenge ;
- création d’applications liée à un développeur ;
- upload multipart de RPM avec limite de taille, contrôle du magic RPM et empreinte SHA-256 ;
- vérificateur de signature RPM et inspecteur de métadonnées remplaçables, utilisant `gpg`, `rpmkeys` et `rpm` ;
- refus des retours arrière de version, indépendamment pour chaque architecture ;
- rapport d’analyse persisté et états `pending_analysis`, `analysis_error`, `pending_moderation`, `approved`, `rejected`, `published` ;
- interface de modération réservée au personnel, motif obligatoire en cas de rejet et journal des décisions ;
- publication conditionnée à une approbation et à la configuration d’une clé de signature du dépôt ;
- catalogue HTML et API JSON limités aux versions publiées ;
- administration Django pour les développeurs, jetons, clés et applications.

## Démarrage rapide

Prérequis : Python 3.12+, GPG et, pour traiter de vrais RPM, `rpm`/`rpmkeys`. La publication réelle requiert aussi `createrepo_c` et une clé GPG de dépôt.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py create_developer --name "Alice" --slug alice
python manage.py runserver
```

La commande `create_developer` affiche le jeton API **une seule fois**. Le conserver dans le gestionnaire de secrets de la CI.

Urls locales :

- catalogue : <http://127.0.0.1:8000/> ;
- modération : <http://127.0.0.1:8000/moderation/> ;
- administration : <http://127.0.0.1:8000/admin/> ;
- catalogue JSON : <http://127.0.0.1:8000/api/v1/catalog/>.

Voir [le guide de développement](docs/development.md) pour les dépendances système et les tests.

## Documentation

- [Architecture et modèle de confiance](docs/architecture.md)
- [Référence de l’API](docs/api.md)
- [Installation et développement](docs/development.md)
- [Exemple de CI développeur](docs/ci-example.yml)
- [Durcissement avant production](docs/production.md)
- [Contribution](CONTRIBUTING.md)

## Vérifications

```bash
python manage.py test store.tests -v 2
python manage.py check
python manage.py makemigrations --check --dry-run
```

Les tests unitaires simulent les outils RPM absents du runner. Le test de preuve de possession GPG utilise un vrai trousseau jetable. Des tests d’intégration avec de vrais RPM signés restent nécessaires sur une machine Sailfish OS ou dans le SDK.

## Limites explicites du PoC

- analyses synchrones, SQLite et stockage local ;
- pas encore d’antivirus, d’audit Sailjail, de scan de licences ou de test en VM ;
- pas de file Celery, de limitation de débit, de notifications ou de webhooks ;
- pas de preuve de build reproductible ;
- pas de client mobile ;
- la publication refuse de fonctionner tant que la signature du dépôt n’est pas configurée.

Aucune clé privée, aucun jeton réel et aucun fichier de `.env` ne doivent être commités.

## Licence

La licence du projet reste à définir.
