# Durcissement avant production

Ce document liste les chantiers bloquants avant d’ouvrir le service à des développeurs ou à des utilisateurs externes.

## 1. Déploiement Django

- servir uniquement en HTTPS avec un reverse proxy maintenu à jour ;
- définir `DJANGO_DEBUG=0`, un `DJANGO_SECRET_KEY` long et aléatoire, et `DJANGO_ALLOWED_HOSTS` ;
- ne configurer `DJANGO_TRUST_PROXY_HEADERS=1` que si le proxy nettoie et définit lui-même `X-Forwarded-Proto` ;
- utiliser PostgreSQL avec sauvegardes chiffrées et tests de restauration ;
- stocker les RPM dans un bucket privé, pas dans un répertoire servi par le proxy ;
- activer les logs d’audit, leur protection en ajout seul et une alerte sur les décisions sensibles ;
- exécuter `python manage.py check --deploy` dans l’environnement cible.

HSTS `includeSubDomains` et `preload` ont un impact sur tout le domaine : ne mettre `DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS=1` et `DJANGO_SECURE_HSTS_PRELOAD=1` qu’après validation explicite.

## 2. Menaces à traiter

| Menace | Contrôle requis |
|---|---|
| Usurpation d’un développeur | vérification d’identité, MFA pour le portail, jetons révocables et clés avec preuve de possession |
| Vol d’un jeton CI | secrets à durée limitée, rotation, restriction par paquet et par adresse si possible |
| Vol d’une clé de signature | sous-clé dédiée, révocation, HSM ou module matériel pour les éditeurs sensibles |
| RPM malveillant correctement signé | antivirus, analyse statique, revue du code lorsque disponible et test comportemental en VM |
| Retour à une version vulnérable | comparaison EVR avec les bibliothèques RPM cibles et vérification à chaque transition |
| Compromission du worker | exécution sans privilèges, sandbox, réseau sortant filtré, ressources limitées et workers jetables |
| Compromission du dépôt ou miroir | signature de `repomd.xml`, clé plateforme séparée et distribution de sa clé publique |
| Moderation compromise | MFA, comptes nominatifs, journal immuable et revue à quatre yeux pour les éditeurs sensibles |
| Déni de service par upload | limites de débit, de taille, de durée et d’espace, files bornées et quotas par développeur |

## 3. Analyses bloquantes à ajouter

Le workflow actuel vérifie la signature, le hash, les métadonnées et l’EVR. Il faut encore :

1. **antivirus** avec signatures à jour et résultat horodaté ;
2. **rpmlint/validateur Harbour** avec une politique explicite sur les avertissements ;
3. **audit Sailjail** : extraction des permissions du desktop file et diff avec la version précédente ;
4. **analyse des licences** et des dépendances ;
5. **test dynamique** dans une VM Sailfish OS jetable : installation, lancement, capture réseau et accès fichiers ;
6. **revue du code source** lorsque le développeur souhaite un badge de provenance supplémentaire.

Une permission sensible nouvellement demandée doit attirer l’attention du modérateur. Un scan antivirus seul ne suffit pas à déclarer un paquet sûr.

## 4. Validation des outils RPM/GPG

Le code appelle `gpg`, `rpmkeys`, `rpm` et `createrepo_c` sans shell. Cette précaution ne valide pas leur configuration système.

Sur chaque image cible :

- épingler les versions et leurs hash ;
- vérifier que `--dbpath` isole réellement le trousseau RPM ;
- tester clé correcte, mauvaise clé, clé révoquée, RPM non signé et RPM altéré ;
- tester les signatures avec sous-clé de signature ;
- comparer l’algorithme EVR Python à `rpm.labelCompare` sur un corpus de versions ;
- tester la génération puis la signature de `repomd.xml` ;
- vérifier qu’un échec outil produit `analysis_error`, pas un faux succès.

## 5. Clés et publication

- utiliser une clé de dépôt distincte des clés développeurs ;
- conserver sa clé privée hors des workers et du dépôt Git, idéalement dans un HSM ;
- ne jamais passer de phrase secrète dans une variable d’environnement ou une commande ;
- publier la clé publique et son empreinte par un canal authentifié ;
- journaliser l’empreinte du binaire, du signataire et du reçu de publication ;
- tester la révocation : retrait du RPM, régénération complète du dépôt, nouvelle signature et invalidation des caches.

Le publisher actuel s’arrête avant toute copie si la configuration de signature est absente. Il refuse aussi les métadonnées contenant des séparateurs de chemin et vérifie que le fichier reste confiné dans `Packages/`. Conserver ces contrôles.

## 6. Exploitation

- files Celery bornées et workers sans accès à la clé du dépôt ;
- limitation de débit sur les endpoints d’upload et d’authentification ;
- quotas par développeur et détection d’abus ;
- supervision des échecs d’analyse et des publications partielles ;
- sauvegardes de la base et des métadonnées, pas conservation indéfinie des RPM rejetés ;
- procédure de réponse à incident et rotation des jetons/clés ;
- revue périodique des comptes staff et des permissions.

## 7. Fonctionnalités encore absentes

Webhooks, notifications email, Celery, S3, PostgreSQL prêt à l’emploi, limitation de débit, application mobile, reviews, signalements, retrait automatisé d’une version et procédure SSU ne sont pas implémentés dans ce PoC.

Tant que ces chantiers ne sont pas traités, le service doit rester local ou réservé à un groupe de test explicitement informé des limites.
