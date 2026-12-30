import json
from pathlib import Path

from django.db import transaction
from django.utils import timezone

from store.models import Submission
from store.services.process import ToolError, VerificationFailed, WorkflowError
from store.services.rpm import RpmMetadata


def rpm_content(metadata, signature_valid=True):
    payload = dict(metadata)
    payload["signature_valid"] = signature_valid
    return b"\xed\xab\xee\xdb" + json.dumps(payload).encode()


class FakeSignatureVerifier:
    def verify(self, rpm_path, public_key, fingerprint):
        payload = json.loads(Path(rpm_path).read_bytes()[4:].decode())
        if not payload.get("signature_valid", False):
            raise VerificationFailed("Signature de test invalide.")
        return f"Signature de test valide pour {fingerprint}"


class BrokenSignatureVerifier:
    def verify(self, rpm_path, public_key, fingerprint):
        raise ToolError("Vérificateur de test indisponible.")


class FakeRpmInspector:
    def inspect(self, rpm_path):
        payload = json.loads(Path(rpm_path).read_bytes()[4:].decode())
        return RpmMetadata(
            name=payload["name"],
            epoch=payload["epoch"],
            version=payload["version"],
            release=payload["release"],
            architecture=payload["architecture"],
        )


class FakeRepositoryPublisher:
    def publish(self, submission_id):
        with transaction.atomic():
            submission = Submission.objects.select_for_update().get(pk=submission_id)
            if submission.status != Submission.Status.APPROVED:
                raise WorkflowError("Soumission non approuvée.")
            submission.status = Submission.Status.PUBLISHED
            submission.published_at = timezone.now()
            submission.publication_receipt = {
                "path": f"Packages/{submission.application.package_name}.rpm",
                "sha256": submission.sha256,
                "repomd_signature": "repodata/repomd.xml.asc",
            }
            submission.save(
                update_fields=["status", "published_at", "publication_receipt", "updated_at"]
            )
            return submission
