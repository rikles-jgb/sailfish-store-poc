import hashlib
import json
from functools import wraps
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import Prefetch
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import APIToken, Application, GPGKey, Submission
from .services.analyses import analyze_submission
from .services.process import ToolError, VerificationFailed
from .services.signing import GPGKeyService
from .services.utils import is_safe_rpm_part


def error_response(status, code, message):
    return JsonResponse({"error": {"code": code, "message": message}}, status=status)


def json_body(request):
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError("Corps JSON invalide.")
    if not isinstance(payload, dict):
        raise ValueError("Le corps JSON doit être un objet.")
    return payload


def authenticate(request):
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "token" or not token:
        return None
    return APIToken.authenticate(token.strip())


def developer_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        developer = authenticate(request)
        if developer is None:
            response = error_response(401, "authentication_required", "Jeton développeur invalide ou révoqué.")
            response["WWW-Authenticate"] = "Token"
            return response
        request.developer = developer
        return view(request, *args, **kwargs)

    return wrapped


def published_applications():
    published = Submission.objects.filter(status=Submission.Status.PUBLISHED).order_by(
        "-published_at"
    )
    return (
        Application.objects.filter(
            is_active=True,
            submissions__status=Submission.Status.PUBLISHED,
        )
        .distinct()
        .prefetch_related(Prefetch("submissions", queryset=published, to_attr="published_versions"))
    )


def serialize_application(application):
    versions = getattr(application, "published_versions", None)
    latest = versions[0] if versions else application.latest_published()
    return {
        "name": application.name,
        "slug": application.slug,
        "package_name": application.package_name,
        "summary": application.summary,
        "description": application.description,
        "developer": application.developer.name,
        "latest_version": latest.evr if latest else None,
        "architecture": latest.architecture if latest else None,
        "updated_at": latest.published_at.isoformat() if latest else None,
    }


def serialize_submission(submission):
    return {
        "id": str(submission.id),
        "application": submission.application.package_name,
        "version": submission.version,
        "release": submission.release,
        "epoch": submission.epoch,
        "evr": submission.evr,
        "architecture": submission.architecture,
        "status": submission.status,
        "sha256": submission.sha256,
        "file_size": submission.file_size,
        "gpg_fingerprint": submission.gpg_key.fingerprint,
        "changelog": submission.changelog,
        "moderation_reason": submission.moderation_reason,
        "analysis": [
            {
                "name": result.name,
                "status": result.status,
                "detail": result.detail,
            }
            for result in submission.analysis_results.all()
        ],
        "created_at": submission.created_at.isoformat(),
        "updated_at": submission.updated_at.isoformat(),
        "published_at": submission.published_at.isoformat() if submission.published_at else None,
    }


@csrf_exempt
@require_http_methods(["GET", "POST"])
def application_collection(request):
    if request.method == "GET":
        return JsonResponse(
            {"applications": [serialize_application(app) for app in published_applications()]}
        )
    developer = authenticate(request)
    if developer is None:
        return error_response(401, "authentication_required", "Authentification requise.")
    try:
        payload = json_body(request)
    except ValueError as error:
        return error_response(400, "invalid_json", str(error))
    application = Application(
        developer=developer,
        package_name=payload.get("package_name", "").strip(),
        name=payload.get("name", "").strip(),
        summary=payload.get("summary", "").strip(),
        description=payload.get("description", "").strip(),
    )
    try:
        application.full_clean()
        application.save()
    except ValidationError as error:
        return JsonResponse({"error": {"code": "invalid_application", "fields": error.message_dict}}, status=400)
    return JsonResponse(serialize_application(application), status=201)


@csrf_exempt
@require_http_methods(["POST"])
@developer_required
def key_collection(request):
    try:
        payload = json_body(request)
    except ValueError as error:
        return error_response(400, "invalid_json", str(error))
    public_key = payload.get("public_key", "")
    if not isinstance(public_key, str) or "BEGIN PGP PUBLIC KEY BLOCK" not in public_key:
        return error_response(400, "invalid_public_key", "Clé publique GPG armorée requise.")
    service = GPGKeyService()
    try:
        fingerprint = service.inspect_public_key(public_key)
        key = GPGKey.objects.create(
            developer=request.developer,
            public_key=public_key,
            fingerprint=fingerprint,
        )
    except VerificationFailed as error:
        return error_response(400, "invalid_public_key", str(error))
    except ToolError as error:
        return error_response(503, "tool_unavailable", str(error))
    except IntegrityError:
        return error_response(409, "key_exists", "Cette clé est déjà enregistrée.")
    return JsonResponse(
        {
            "id": str(key.id),
            "fingerprint": key.fingerprint,
            "challenge": key.challenge,
            "is_verified": key.is_verified,
        },
        status=201,
    )


@csrf_exempt
@require_http_methods(["POST"])
@developer_required
def key_verify(request, key_id):
    try:
        key = GPGKey.objects.get(pk=key_id, developer=request.developer, revoked_at__isnull=True)
    except (GPGKey.DoesNotExist, ValueError):
        return error_response(404, "key_not_found", "Clé introuvable.")
    try:
        payload = json_body(request)
    except ValueError as error:
        return error_response(400, "invalid_json", str(error))
    signature = payload.get("signature", "")
    if not isinstance(signature, str) or not signature.strip():
        return error_response(400, "invalid_signature", "Signature détachée armorée requise.")
    try:
        GPGKeyService().verify_challenge(
            key.public_key,
            key.challenge,
            signature,
            key.fingerprint,
        )
    except VerificationFailed as error:
        return error_response(400, "invalid_signature", str(error))
    except ToolError as error:
        return error_response(503, "tool_unavailable", str(error))
    if not key.is_verified:
        key.is_verified = True
        key.verified_at = timezone.now()
        key.save(update_fields=["is_verified", "verified_at"])
    return JsonResponse({"id": str(key.id), "fingerprint": key.fingerprint, "is_verified": True})


@csrf_exempt
@require_http_methods(["POST"])
@developer_required
def submission_collection(request):
    upload = request.FILES.get("rpm")
    if upload is None:
        return error_response(400, "rpm_required", "Le fichier RPM est obligatoire.")
    if upload.size <= 0 or upload.size > settings.MAX_RPM_SIZE:
        return error_response(400, "invalid_file_size", "Taille de RPM invalide ou excessive.")
    header = upload.read(4)
    upload.seek(0)
    if header != b"\xed\xab\xee\xdb":
        return error_response(400, "invalid_rpm", "Le fichier ne possède pas la signature magique RPM.")
    digest = hashlib.sha256()
    for chunk in upload.chunks():
        digest.update(chunk)
    upload.seek(0)

    package_name = request.POST.get("package_name", "").strip()
    key_id = request.POST.get("key_id", "").strip()
    version = request.POST.get("version", "").strip()
    release = request.POST.get("release", "").strip()
    architecture = request.POST.get("architecture", "").strip()
    try:
        epoch = int(request.POST.get("epoch", "0"))
    except ValueError:
        return error_response(400, "invalid_epoch", "Epoch entier requis.")
    if not 0 <= epoch <= 2147483647:
        return error_response(400, "invalid_epoch", "Epoch hors des limites acceptées.")
    if not all([package_name, key_id, version, release, architecture]):
        return error_response(400, "missing_fields", "package_name, key_id, version, release et architecture sont requis.")
    metadata_parts = [
        (version, 128),
        (release, 128),
        (architecture, 64),
    ]
    if any(not is_safe_rpm_part(value, max_length) for value, max_length in metadata_parts):
        return error_response(
            400,
            "invalid_metadata",
            "Version, release et architecture contiennent des caractères ou une longueur non pris en charge.",
        )
    if len(request.POST.get("changelog", "")) > 100000:
        return error_response(400, "invalid_changelog", "Journal des changements trop long.")
    try:
        application = Application.objects.get(
            package_name=package_name,
            developer=request.developer,
            is_active=True,
        )
        key = GPGKey.objects.get(pk=key_id, developer=request.developer)
    except (Application.DoesNotExist, GPGKey.DoesNotExist, ValueError):
        return error_response(404, "resource_not_found", "Application ou clé introuvable pour ce développeur.")
    if not key.is_usable:
        return error_response(403, "key_not_verified", "La clé GPG doit être vérifiée et non révoquée.")

    submission = Submission(
        application=application,
        developer=request.developer,
        gpg_key=key,
        epoch=epoch,
        version=version,
        release=release,
        architecture=architecture,
        changelog=request.POST.get("changelog", ""),
        original_filename=Path(upload.name).name,
        file_size=upload.size,
        sha256=digest.hexdigest(),
    )
    submission.rpm_file.save("package.rpm", upload, save=False)
    submission.save()
    analyze_submission(submission.id)
    submission.refresh_from_db()
    response = JsonResponse(serialize_submission(submission), status=201)
    response["Location"] = f"/api/v1/submissions/{submission.id}/"
    return response


@require_http_methods(["GET"])
@developer_required
def submission_detail(request, submission_id):
    try:
        submission = Submission.objects.select_related(
            "application", "gpg_key"
        ).prefetch_related("analysis_results").get(
            pk=submission_id,
            developer=request.developer,
        )
    except (Submission.DoesNotExist, ValueError):
        return error_response(404, "submission_not_found", "Soumission introuvable.")
    return JsonResponse(serialize_submission(submission))


@require_http_methods(["GET"])
def catalog(request):
    return JsonResponse(
        {"applications": [serialize_application(app) for app in published_applications()]}
    )
