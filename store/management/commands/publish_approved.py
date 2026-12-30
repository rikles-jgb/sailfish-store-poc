from django.core.management.base import BaseCommand, CommandError

from store.models import Submission
from store.services.process import ToolError, WorkflowError
from store.services.publisher import publish_submission


class Command(BaseCommand):
    help = "Publie les soumissions approuvées dans le dépôt RPM signé."

    def handle(self, *args, **options):
        submission_ids = list(
            Submission.objects.filter(status=Submission.Status.APPROVED).values_list("id", flat=True)
        )
        errors = 0
        for submission_id in submission_ids:
            try:
                submission = publish_submission(submission_id)
            except (ToolError, WorkflowError) as error:
                errors += 1
                self.stderr.write(f"{submission_id}: {error}")
            else:
                self.stdout.write(self.style.SUCCESS(f"{submission.id}: publié"))
        self.stdout.write(f"{len(submission_ids) - errors} publiée(s), {errors} erreur(s).")
        if errors:
            raise CommandError("Certaines soumissions n’ont pas pu être publiées.")
