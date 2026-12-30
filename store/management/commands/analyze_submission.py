from django.core.management.base import BaseCommand, CommandError

from store.models import Submission
from store.services.analyses import analyze_submission
from store.services.process import WorkflowError


class Command(BaseCommand):
    help = "Relance les analyses d’une soumission en attente ou en erreur."

    def add_arguments(self, parser):
        parser.add_argument("submission_id")

    def handle(self, *args, **options):
        try:
            submission = analyze_submission(options["submission_id"])
        except (Submission.DoesNotExist, ValueError):
            raise CommandError("Soumission introuvable.")
        except WorkflowError as error:
            raise CommandError(str(error))
        self.stdout.write(f"{submission.id}: {submission.status}")
