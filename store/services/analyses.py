from django.db import transaction

from store.models import AnalysisResult, Submission

from .process import ToolError, VerificationFailed, WorkflowError
from .utils import compare_evr, file_sha256, load_service


def evr_tuple(submission):
    return submission.epoch, submission.version, submission.release


def find_evr_conflict(submission, statuses):
    candidates = Submission.objects.filter(
        application=submission.application,
        architecture=submission.architecture,
        status__in=statuses,
    ).exclude(pk=submission.pk)
    for candidate in candidates:
        if compare_evr(evr_tuple(candidate), evr_tuple(submission)) >= 0:
            return candidate
    return None


def analyze_submission(submission_id):
    with transaction.atomic():
        submission = (
            Submission.objects.select_for_update()
            .select_related("application", "gpg_key")
            .get(pk=submission_id)
        )
        if submission.status not in [
            Submission.Status.PENDING_ANALYSIS,
            Submission.Status.ANALYSIS_ERROR,
        ]:
            raise WorkflowError("Cette soumission ne peut pas être analysée.")
        submission.analysis_results.all().delete()
        submission.status = Submission.Status.PENDING_ANALYSIS
        submission.save(update_fields=["status", "updated_at"])

        def record(name, status, detail=""):
            return AnalysisResult.objects.create(
                submission=submission, name=name, status=status, detail=detail
            )

        def finish(status):
            submission.status = status
            submission.save(update_fields=["status", "updated_at"])
            return submission

        actual_hash = file_sha256(submission.rpm_file.path)
        if actual_hash != submission.sha256:
            record(
                "Empreinte du fichier",
                AnalysisResult.Status.FAIL,
                "Le fichier a changé après son enregistrement.",
            )
            return finish(Submission.Status.REJECTED)
        record("Empreinte du fichier", AnalysisResult.Status.PASS, actual_hash)

        verifier = load_service("SIGNATURE_VERIFIER_CLASS")
        try:
            detail = verifier.verify(
                submission.rpm_file.path,
                submission.gpg_key.public_key,
                submission.gpg_key.fingerprint,
            )
        except VerificationFailed as error:
            record("Signature RPM", AnalysisResult.Status.FAIL, str(error))
            return finish(Submission.Status.REJECTED)
        except ToolError as error:
            record("Signature RPM", AnalysisResult.Status.FAIL, str(error))
            return finish(Submission.Status.ANALYSIS_ERROR)
        record("Signature RPM", AnalysisResult.Status.PASS, detail)

        inspector = load_service("RPM_INSPECTOR_CLASS")
        try:
            metadata = inspector.inspect(submission.rpm_file.path)
        except VerificationFailed as error:
            record("Métadonnées RPM", AnalysisResult.Status.FAIL, str(error))
            return finish(Submission.Status.REJECTED)
        except ToolError as error:
            record("Métadonnées RPM", AnalysisResult.Status.FAIL, str(error))
            return finish(Submission.Status.ANALYSIS_ERROR)

        expected = (
            submission.application.package_name,
            submission.epoch,
            submission.version,
            submission.release,
            submission.architecture,
        )
        actual = (
            metadata.name,
            metadata.epoch,
            metadata.version,
            metadata.release,
            metadata.architecture,
        )
        if actual != expected:
            record(
                "Métadonnées RPM",
                AnalysisResult.Status.FAIL,
                f"Métadonnées déclarées : {expected!r}; métadonnées du paquet : {actual!r}.",
            )
            return finish(Submission.Status.REJECTED)
        record("Métadonnées RPM", AnalysisResult.Status.PASS, submission.evr)

        conflict = find_evr_conflict(
            submission, [Submission.Status.APPROVED, Submission.Status.PUBLISHED]
        )
        if conflict:
            record(
                "Anti-retour arrière",
                AnalysisResult.Status.FAIL,
                f"La soumission {conflict.id} contient une version équivalente ou plus récente.",
            )
            return finish(Submission.Status.REJECTED)
        record("Anti-retour arrière", AnalysisResult.Status.PASS)
        return finish(Submission.Status.PENDING_MODERATION)
