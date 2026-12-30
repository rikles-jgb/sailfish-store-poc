# Installation et développement

## Prérequis

- Python 3.12 ou supérieur ;
- GnuPG (`gpg`) ;
- RPM (`rpm`, `rpmkeys`, `rpmsign`) pour traiter de vrais paquets ;
- `createrepo_c` pour générer un dépôt ;
- une clé GPG dédiée à la signature du dépôt pour publier.

Sur Fedora ou dans un environnement Sailfish OS adapté :

```bash
sudo dnf install python3 gnupg rpm rpm-build createrepo_c
```

Les noms de paquets peuvent varier selon la distribution. Le PoC ne contient pas de runner RPM : les tests qui simulent cette frontière restent exécutables sans ces outils.

## Installation locale

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py create_developer --name "Alice" --slug alice
python manage.py runserver
```

Le fichier `.env.example` documente les variables disponibles. Django ne le charge pas automatiquement : exporter les variables dans le shell ou les fournir via le gestionnaire de processus.

Par défaut, les données locales sont écrites dans :

- `db.sqlite3` ;
- `var/media/` pour les soumissions privées ;
- `var/repository/` pour une publication configurée ;
- `var/static/` pour `collectstatic`.

Ces chemins sont exclus de Git.

## Comptes et accès

- Le superutilisateur créé par `createsuperuser` accède à `/admin/` et `/moderation/`.
- `create_developer` crée un compte développeur et affiche une fois un jeton brut.
- Les clés et applications sont ensuite enregistrées via l’API décrite dans [api.md](api.md).

## Tests

```bash
python manage.py test store.tests -v 2
python manage.py check
python manage.py makemigrations --check --dry-run
python -m compileall -q config store
```

La suite couvre :

- authentification et révocation des jetons ;
- isolation entre développeurs ;
- enregistrement et vérification des clés ;
- upload et empreinte des RPM ;
- signature invalide, métadonnées incohérentes et erreur d’outil ;
- comparaison EVR et anti-retour arrière par architecture ;
- modération, motif de rejet et audit ;
- publication et visibilité du catalogue ;
- refus des séparateurs de chemin dans les métadonnées et confinement du chemin de publication ;
- refus de publication sans clé de dépôt ;
- orchestration de `createrepo_c` et GPG avec des exécutables jetables ;
- aller-retour GPG réel avec une clé temporaire.

### Tests avec de vrais RPM

Les doubles de test ne prouvent pas la compatibilité des commandes avec une version donnée de RPM. Avant toute utilisation réelle :

1. construire un RPM de test avec le SDK Sailfish OS ;
2. le signer avec `rpmsign` ;
3. exporter uniquement la clé publique du développeur ;
4. soumettre le paquet via l’API avec les services réels ;
5. vérifier qu’une mauvaise clé, un paquet non signé et une altération sont bien refusés ;
6. tester les architectures et versions supportées.

Ne jamais désactiver `RpmSignatureVerifier` pour faire passer ces tests.

## Structure

```text
config/                  réglages et URLs Django
store/models.py          persistance et jetons
store/api_views.py       API développeur et catalogue JSON
store/moderation_views.py revues du personnel
store/services/          signature, RPM, analyses, modération, publication
store/management/        commandes d’administration
store/templates/         catalogue et modération
store/tests/             tests et doubles externes
docs/                    architecture, API et production
```

## Exemple de CI développeur

[ci-example.yml](ci-example.yml) suppose un runner self-hosted portant le label `sailfish-sdk`, avec `sfdk`, GPG et `rpmsign` installés. Adapter le build et le chemin des RPM à votre configuration.

Variables GitHub à définir :

- `STORE_URL` : origine HTTPS du store, sans slash final ;
- `SDK_RPM_DIR` : répertoire dans lequel le SDK dépose les RPM.

Secrets GitHub à définir : `STORE_TOKEN`, `STORE_KEY_ID`, `GPG_FINGERPRINT` et `GPG_PRIVATE_KEY`. Utiliser de préférence une sous-clé de signature dédiée et un runner éphémère. Ne jamais stocker ces secrets dans le repository.

## Commandes utiles

```bash
# Relancer une analyse en erreur
python manage.py analyze_submission <uuid>

# Publier toutes les soumissions approuvées
python manage.py publish_approved

# Vérifier les réglages de sécurité dans un contexte de production
DJANGO_DEBUG=0 \
DJANGO_SECRET_KEY='<secret-long-aleatoire>' \
DJANGO_ALLOWED_HOSTS='store.example.org' \
python manage.py check --deploy
```

`check --deploy` peut encore signaler HSTS `includeSubDomains` et `preload`. Ne les activer qu’après avoir validé leur impact sur tout le domaine.
