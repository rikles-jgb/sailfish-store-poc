# Contribuer

Merci de votre intérêt pour ce PoC. Le projet est en français dans sa documentation et son interface ; le code et les identifiants sont en anglais.

## Préparation

1. Créer une branche à partir de `main`.
2. Installer les dépendances décrites dans [docs/development.md](docs/development.md).
3. Ne jamais commiter `.env`, `var/`, `db.sqlite3`, des clés privées, des jetons ou des RPM contenant des données personnelles.

## Vérifications avant une pull request

```bash
python manage.py test store.tests -v 2
python manage.py check
python manage.py makemigrations --check --dry-run
python -m compileall -q config store
```

Pour toute modification du workflow de soumission ou de publication, ajouter ou adapter les tests correspondants. Pour toute modification des modèles, inclure la migration générée par Django.

## Règles de revue

- conserver les contrôles de sécurité activés par défaut ;
- ne pas introduire de mode de démonstration capable de contourner une signature en production ;
- documenter les nouvelles variables d’environnement dans `.env.example` et la documentation ;
- documenter toute limite qui empêche encore une utilisation en production ;
- remplir tous les champs du modèle de pull request.

Les commits suivent de préférence la forme `type: description`, par exemple `feat:`, `fix:`, `docs:`, `test:` ou `refactor:`.
