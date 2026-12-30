from django.urls import path

from . import moderation_views

urlpatterns = [
    path("", moderation_views.submission_list, name="moderation-submission-list"),
    path(
        "<uuid:submission_id>/",
        moderation_views.submission_detail,
        name="moderation-submission-detail",
    ),
    path(
        "<uuid:submission_id>/decision/",
        moderation_views.submission_decision,
        name="moderation-submission-decision",
    ),
]
