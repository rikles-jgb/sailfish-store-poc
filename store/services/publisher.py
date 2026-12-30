import shutil
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from store.models import Submission

from .analyses import find_evr_conflict
from .process import ToolError, VerificationFailed, WorkflowError, run_command
from .utils import file_sha256, is_safe_rpm_part, load_service


class RepositoryPublisher:
    def publish(self, submission_id):
        if not settings.REPO_GPG_HOMEDIR or not settings.REPO_KEY_FINGERPRINT:
            raise ToolError(
                "La signature du dépôt n’est pas configurée ; aucune publication effectuée."
            )
        with transaction.atomic():
            submission = Submission.objects.select_for_update().get(pk=submission_id)
            if submission.status != Submission.Status.APPROVED:
                raise WorkflowError("Seule une soumission approuvée peut être publiée.")
            conflict = find_evr_conflict(submission, [Submission.Status.PUBLISHED])
            if conflict:
                raise WorkflowError(
                    f"Une version équivalente ou plus récente est déjà publiée ({conflict.id})."
                )
            metadata_parts = [
                (submission.application.package_name, 128),
                (submission.version, 128),
                (submission.release, 128),
                (submission.architecture, 64),
            ]
            if any(
                not is_safe_rpm_part(value, max_length)
                for value, max_length in metadata_parts
            ):
                raise WorkflowError("Métadonnées incompatibles avec un nom de fichier sûr.")
            root = Path(settings.REPOSITORY_ROOT)
            packages = root / "Packages"
            packages.mkdir(parents=True, exist_ok=True)
            filename = (
                f"{submission.application.package_name}-{submission.version}-"
                f"{submission.release}.{submission.architecture}.rpm"
            )
            destination = packages / filename
            if destination.resolve().parent != packages.resolve():
                raise WorkflowError("Chemin de publication non confiné au dépôt.")
            shutil.copyfile(submission.rpm_file.path, destination)
            if file_sha256(destination) != submission.sha256:
                raise ToolError("L’empreinte du RPM publié ne correspond pas à la soumission.")
            command = [settings.CREATEREPO_C_BIN]
            if (root / "repodata" / "repomd.xml").exists():
                command.append("--update")
            command.append(str(root))
            try:
                run_command(command, timeout=300)
                repomd = root / "repodata" / "repomd.xml"
                signature = root / "repodata" / "repomd.xml.asc"
                run_command(
                    [
                        settings.GPG_BIN,
                        "--homedir",
                        settings.REPO_GPG_HOMEDIR,
                        "--batch",
                        "--yes",
                        "--armor",
                        "--detach-sign",
                        "--local-user",
                        settings.REPO_KEY_FINGERPRINT,
                        "--output",
                        str(signature),
                        str(repomd),
                    ],
                    timeout=120,
                )
            except VerificationFailed as error:
                raise ToolError(f"Échec de génération ou de signature du dépôt : {error}") from error
            submission.status = Submission.Status.PUBLISHED
            submission.published_at = timezone.now()
            submission.publication_receipt = {
                "path": str(destination.relative_to(root)),
                "sha256": submission.sha256,
                "repomd_signature": "repodata/repomd.xml.asc",
                "repository_key_fingerprint": settings.REPO_KEY_FINGERPRINT,
            }
            submission.save(
                update_fields=[
                    "status",
                    "published_at",
                    "publication_receipt",
                    "updated_at",
                ]
            )
            return submission


def publish_submission(submission_id):
    publisher = load_service("REPOSITORY_PUBLISHER_CLASS")
    return publisher.publish(submission_id)
