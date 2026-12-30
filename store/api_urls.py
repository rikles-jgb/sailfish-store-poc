from django.urls import path

from . import api_views

urlpatterns = [
    path("apps/", api_views.application_collection, name="api-applications"),
    path("catalog/", api_views.catalog, name="api-catalog"),
    path("keys/", api_views.key_collection, name="api-keys"),
    path("keys/<uuid:key_id>/verify/", api_views.key_verify, name="api-key-verify"),
    path("submissions/", api_views.submission_collection, name="api-submissions"),
    path(
        "submissions/<uuid:submission_id>/",
        api_views.submission_detail,
        name="api-submission-detail",
    ),
]
