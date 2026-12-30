# Sailfish Store PoC

Proof of concept d’une boutique communautaire pour Sailfish OS, avec un backend Django, une API de soumission et un catalogue web.

## Objectifs

- laisser chaque développeur maîtriser sa chaîne de build ;
- accepter des RPM signés avec la clé GPG du développeur ;
- permettre à sa CI de publier une nouvelle version via une API authentifiée ;
- exécuter des analyses automatiques avant une modération humaine ;
- publier uniquement les versions approuvées dans un dépôt RPM unique signé par la plateforme ;
- exposer une API publique pour un futur client mobile.

## Workflow retenu

1. Le développeur enregistre sa clé publique et prouve qu’il en possède la clé privée.
2. Sa CI construit et signe le RPM, puis le soumet à l’API avec un jeton dédié.
3. La plateforme vérifie la signature, l’identité du signataire, la version et le paquet.
4. Des analyses automatiques produisent un rapport.
5. Un modérateur humain approuve ou rejette la soumission.
6. Seule une version approuvée est publiée dans le dépôt unique.

## État du projet

Ce dépôt contient un **PoC**, pas un service de production. Les vérifications cryptographiques et la génération du dépôt RPM doivent être confiées à des outils système durcis avant toute utilisation réelle.

Aucune clé privée, aucun jeton et aucune donnée sensible ne doivent être commités.

## Documentation

- [Architecture](docs/architecture.md)

## Licence

La licence du projet reste à définir.
