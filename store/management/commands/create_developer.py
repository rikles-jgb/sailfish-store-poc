from django.core.management.base import BaseCommand, CommandError

from store.models import APIToken, Developer


class Command(BaseCommand):
    help = "Crée un développeur et affiche une fois le jeton API de sa CI."

    def add_arguments(self, parser):
        parser.add_argument("--name", required=True)
        parser.add_argument("--slug", required=True)
        parser.add_argument("--token-name", default="ci")

    def handle(self, *args, **options):
        if Developer.objects.filter(slug=options["slug"]).exists():
            raise CommandError("Ce slug développeur existe déjà.")
        developer = Developer.objects.create(
            name=options["name"],
            slug=options["slug"],
        )
        token, raw_token = APIToken.issue(developer, options["token_name"])
        self.stdout.write(self.style.SUCCESS(f"Développeur créé : {developer.name}"))
        self.stdout.write(f"Identifiant du jeton : {token.pk}")
        self.stdout.write(self.style.WARNING(f"Jeton API à conserver secrètement : {raw_token}"))
