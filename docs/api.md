# Référence de l’API v1

Base locale : `http://127.0.0.1:8000/api/v1/`.

Les endpoints de développement exigent :

```text
Authorization: Token <jeton-brut>
```

Le jeton brut n’est affiché qu’à sa création. Seule son empreinte SHA-256 est stockée en base. Les endpoints publics du catalogue ne demandent aucune authentification.

Les erreurs ont la forme :

```json
{
  "error": {
    "code": "authentication_required",
    "message": "Description lisible"
  }
}
```

## 1. Créer un développeur et son jeton

Opération d’administration locale :

```bash
python manage.py create_developer --name "Alice" --slug alice --token-name "github-actions"
```

Conserver le jeton affiché dans un secret CI. Pour le révoquer, utiliser l’administration Django.

## 2. Enregistrer une application

`POST /api/v1/apps/`

```bash
curl -X POST http://127.0.0.1:8000/api/v1/apps/ \
  -H "Authorization: Token $STORE_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "package_name": "harbour-demo",
    "name": "Démo",
    "summary": "Application de démonstration",
    "description": "Description publique"
  }'
```

`package_name` doit être unique et correspondre au champ RPM `Name`. Seuls les caractères alphanumériques, `+`, `_`, `.` et `-` sont acceptés, sans espace.

`GET /api/v1/apps/` et `GET /api/v1/catalog/` retournent uniquement les applications ayant au moins une version publiée.

## 3. Enregistrer une clé GPG

`POST /api/v1/keys/`

```bash
curl -X POST http://127.0.0.1:8000/api/v1/keys/ \
  -H "Authorization: Token $STORE_TOKEN" \
  -H "Content-Type: application/json" \
  --data-binary @key-payload.json
```

Contenu de `key-payload.json`, construit sans commiter de clé privée :

```json
{
  "public_key": "-----BEGIN PGP PUBLIC KEY BLOCK-----\n...\n-----END PGP PUBLIC KEY BLOCK-----"
}
```

La réponse `201` contient :

```json
{
  "id": "uuid-de-la-cle",
  "fingerprint": "EMPREINTE_COMPLETE",
  "challenge": "valeur-aleatoire-a-signer",
  "is_verified": false
}
```

## 4. Prouver la possession de la clé

Signer exactement les octets du challenge, sans ajouter de newline :

```bash
printf %s 'valeur-aleatoire-a-signer' > challenge.txt
gpg --detach-sign --armor --output challenge.txt.asc challenge.txt
jq -Rs '{signature: .}' < challenge.txt.asc > signature-payload.json

curl -X POST http://127.0.0.1:8000/api/v1/keys/uuid-de-la-cle/verify/ \
  -H "Authorization: Token $STORE_TOKEN" \
  -H "Content-Type: application/json" \
  --data-binary @signature-payload.json
```

La vérification utilise un trousseau GPG temporaire et contrôle que la signature valide correspond à la clé primaire enregistrée. Une clé révoquée ou non vérifiée ne peut pas soumettre de RPM.

## 5. Soumettre un RPM signé

`POST /api/v1/submissions/`, en `multipart/form-data`.

Exemple de signature locale :

```bash
rpmsign --addsign -D "_gpg_name EMPREINTE_COMPLETE" out/harbour-demo.rpm
```

Exemple de soumission :

```bash
curl -X POST http://127.0.0.1:8000/api/v1/submissions/ \
  -H "Authorization: Token $STORE_TOKEN" \
  -F "package_name=harbour-demo" \
  -F "key_id=uuid-de-la-cle" \
  -F "epoch=0" \
  -F "version=1.0" \
  -F "release=1" \
  -F "architecture=aarch64" \
  -F "changelog=Première version" \
  -F "rpm=@out/harbour-demo.rpm"
```

Champs :

| Champ | Obligatoire | Description |
|---|---:|---|
| `rpm` | oui | Fichier RPM signé, 100 Mio maximum par défaut |
| `package_name` | oui | Application appartenant au développeur authentifié |
| `key_id` | oui | UUID d’une clé vérifiée appartenant au même développeur |
| `epoch` | non | Entier positif, `0` par défaut |
| `version` | oui | Champ RPM `Version`, 128 caractères maximum |
| `release` | oui | Champ RPM `Release`, 128 caractères maximum |
| `architecture` | oui | Champ RPM `Arch`, 64 caractères maximum |
| `changelog` | non | Notes publiques de version, 100 000 caractères maximum |

Par mesure de confinement, `version`, `release` et `architecture` commencent par une lettre ou un chiffre, puis acceptent uniquement les lettres, chiffres, `.`, `+`, `_`, `~`, `^` et `-`. Les espaces, slashs et autres séparateurs sont refusés. Cette liste conservative peut être étendue après validation des besoins RPM réels.

La réponse `201` signifie que la soumission a été enregistrée, pas qu’elle est approuvée. Consulter `status` et `analysis`.

## 6. Suivre une soumission

`GET /api/v1/submissions/<uuid>/`

Le développeur authentifié ne peut lire que ses propres soumissions. La réponse contient notamment :

- `status` ;
- `evr`, au format `epoch:version-release` ;
- `sha256` ;
- `gpg_fingerprint` ;
- `analysis`, liste des contrôles et de leurs détails ;
- `moderation_reason` ;
- `published_at`.

Statuts :

| Statut | Signification |
|---|---|
| `pending_analysis` | Analyse enregistrée mais pas terminée |
| `analysis_error` | Outil ou infrastructure en erreur, nouvelle tentative possible |
| `pending_moderation` | Contrôles automatiques terminés, décision humaine requise |
| `approved` | Approuvée, en attente de publication |
| `rejected` | Refusée automatiquement ou par un modérateur |
| `published` | Présente dans le catalogue et le dépôt |

Dans le PoC, l’analyse est synchrone : la réponse de création contient déjà l’état final de cette étape.

## 7. Consulter le catalogue public

`GET /api/v1/catalog/`

```json
{
  "applications": [
    {
      "name": "Démo",
      "slug": "demo",
      "package_name": "harbour-demo",
      "summary": "Application de démonstration",
      "description": "Description publique",
      "developer": "Alice",
      "latest_version": "0:1.0-1",
      "architecture": "aarch64",
      "updated_at": "2026-01-01T12:00:00+00:00"
    }
  ]
}
```

Seules les soumissions `published` apparaissent. Les RPM en quarantaine, en analyse, rejetés ou seulement approuvés ne sont pas exposés.

## 8. Modération et publication

Ces opérations ne sont pas des endpoints publics :

- modération web : `/moderation/`, réservée aux utilisateurs `is_staff` ;
- publication : `python manage.py publish_approved`.

La publication réelle exige `createrepo_c`, `REPO_GPG_HOMEDIR` et `REPO_KEY_FINGERPRINT`. Sans configuration de signature, le publisher refuse l’opération et laisse la soumission à l’état `approved`.
