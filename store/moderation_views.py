from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Submission
from .services.moderation import moderate_submission
from .services.process import WorkflowError


@staff_member_required
def submission_list(request):
    submissions = (
        Submission.objects.filter(status=Submission.Status.PENDING_MODERATION)
        .select_related("application", "developer", "gpg_key")
        .prefetch_related("analysis_results")
    )
    return render(
        request,
        "moderation/submission_list.html",
        {"submissions": submissions},
    )


@staff_member_required
def submission_detail(request, submission_id):
    submission = get_object_or_404(
        Submission.objects.select_related("application", "developer", "gpg_key").prefetch_related(
            "analysis_results", "moderation_decisions"
        ),
        pk=submission_id,
    )
    return render(
        request,
        "moderation/submission_detail.html",
        {"submission": submission},
    )


@staff_member_required
@require_POST
def submission_decision(request, submission_id):
    decision = request.POST.get("decision", "")
    reason = request.POST.get("reason", "")
    try:
        submission = moderate_submission(
            submission_id,
            request.user,
            decision,
            reason,
        )
    except WorkflowError as error:
        messages.error(request, str(error))
    else:
        if submission.status == Submission.Status.APPROVED:
            messages.success(request, "Soumission approuvée ; elle est maintenant en attente de publication.")
        else:
            messages.success(request, "Soumission rejetée et décision journalisée.")
    return redirect("moderation-submission-detail", submission_id=submission_id)
