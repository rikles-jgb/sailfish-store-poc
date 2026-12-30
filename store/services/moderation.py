from django.db import transaction
from django.utils import timezone

from store.models import ModerationDecision, Submission

from .analyses import find_evr_conflict
from .process import WorkflowError


def moderate_submission(submission_id, moderator, decision, reason=""):
    with transaction.atomic():
        submission = Submission.objects.select_for_update().get(pk=submission_id)
        if submission.status != Submission.Status.PENDING_MODERATION:
            raise WorkflowError("Seule une soumission en attente de modération peut être décidée.")
        reason = reason.strip()
        if decision == ModerationDecision.Decision.REJECT and not reason:
            raise WorkflowError("Un motif est obligatoire pour rejeter une soumission.")
        if decision == ModerationDecision.Decision.APPROVE:
            conflict = find_evr_conflict(
                submission, [Submission.Status.APPROVED, Submission.Status.PUBLISHED]
            )
            if conflict:
                raise WorkflowError(
                    f"Une version équivalente ou plus récente existe déjà ({conflict.id})."
                )
            submission.status = Submission.Status.APPROVED
        elif decision == ModerationDecision.Decision.REJECT:
            submission.status = Submission.Status.REJECTED
        else:
            raise WorkflowError("Décision inconnue.")
        submission.moderated_by = moderator
        submission.moderated_at = timezone.now()
        submission.moderation_reason = reason
        submission.save(
            update_fields=[
                "status",
                "moderated_by",
                "moderated_at",
                "moderation_reason",
                "updated_at",
            ]
        )
        ModerationDecision.objects.create(
            submission=submission,
            moderator=moderator,
            decision=decision,
            reason=reason,
        )
        return submission
