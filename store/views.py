from django.http import Http404
from django.shortcuts import get_object_or_404, render

from .api_views import published_applications
from .models import Application, Submission


def catalog_list(request):
    return render(
        request,
        "store/catalog_list.html",
        {"applications": published_applications()},
    )


def catalog_detail(request, slug):
    application = get_object_or_404(Application, slug=slug, is_active=True)
    versions = application.submissions.filter(
        status=Submission.Status.PUBLISHED
    ).order_by("-published_at")
    if not versions.exists():
        raise Http404("Application non publiée")
    return render(
        request,
        "store/catalog_detail.html",
        {"application": application, "versions": versions},
    )
