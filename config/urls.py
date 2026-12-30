from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("moderation/", include("store.moderation_urls")),
    path("api/v1/", include("store.api_urls")),
    path("", include("store.urls")),
]
