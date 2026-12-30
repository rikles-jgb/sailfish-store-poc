import hashlib
import secrets
import uuid

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


def generate_challenge():
    return secrets.token_hex(32)


def submission_upload_to(instance, filename):
    return f"submissions/{instance.id}/package.rpm"


class Developer(models.Model):
    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class APIToken(models.Model):
    developer = models.ForeignKey(Developer, on_delete=models.CASCADE, related_name="tokens")
    name = models.CharField(max_length=150)
    prefix = models.CharField(max_length=16)
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    @classmethod
    def issue(cls, developer, name):
        raw_token = secrets.token_urlsafe(32)
        token = cls.objects.create(
            developer=developer,
            name=name,
            prefix=raw_token[:12],
            token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        )
        return token, raw_token

    @classmethod
    def authenticate(cls, raw_token):
        if not raw_token:
            return None
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        token = (
            cls.objects.select_related("developer")
            .filter(
                token_hash=token_hash,
                revoked_at__isnull=True,
                developer__is_active=True,
            )
            .first()
        )
        if token is None:
            return None
        token.last_used_at = timezone.now()
        token.save(update_fields=["last_used_at"])
        return token.developer

    def __str__(self):
        return f"{self.developer} — {self.name} ({self.prefix}…)"


class GPGKey(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    developer = models.ForeignKey(Developer, on_delete=models.CASCADE, related_name="gpg_keys")
    public_key = models.TextField()
    fingerprint = models.CharField(max_length=64, unique=True)
    challenge = models.CharField(max_length=64, unique=True, default=generate_challenge)
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    @property
    def is_usable(self):
        return self.is_verified and self.revoked_at is None

    def __str__(self):
        return f"{self.developer} — {self.fingerprint[-16:]}"


class Application(models.Model):
    package_name_validator = RegexValidator(
        regex=r"^[A-Za-z0-9][A-Za-z0-9+_.-]*$",
        message="Nom de paquet RPM invalide.",
    )

    developer = models.ForeignKey(
        Developer, on_delete=models.CASCADE, related_name="applications"
    )
    package_name = models.CharField(
        max_length=128, unique=True, validators=[package_name_validator]
    )
    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True, blank=True)
    summary = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "application"
            candidate = base
            while Application.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                candidate = f"{base}-{uuid.uuid4().hex[:8]}"
            self.slug = candidate
        super().save(*args, **kwargs)

    def latest_published(self):
        return (
            self.submissions.filter(status=Submission.Status.PUBLISHED)
            .order_by("-published_at")
            .first()
        )

    def __str__(self):
        return self.name


class Submission(models.Model):
    class Status(models.TextChoices):
        PENDING_ANALYSIS = "pending_analysis", "Analyse en attente"
        ANALYSIS_ERROR = "analysis_error", "Erreur d’analyse"
        PENDING_MODERATION = "pending_moderation", "Modération en attente"
        APPROVED = "approved", "Approuvée"
        REJECTED = "rejected", "Rejetée"
        PUBLISHED = "published", "Publiée"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application = models.ForeignKey(
        Application, on_delete=models.PROTECT, related_name="submissions"
    )
    developer = models.ForeignKey(
        Developer, on_delete=models.PROTECT, related_name="submissions"
    )
    gpg_key = models.ForeignKey(
        GPGKey, on_delete=models.PROTECT, related_name="submissions"
    )
    epoch = models.PositiveIntegerField(default=0)
    version = models.CharField(max_length=128)
    release = models.CharField(max_length=128)
    architecture = models.CharField(max_length=64)
    changelog = models.TextField(blank=True)
    rpm_file = models.FileField(upload_to=submission_upload_to, max_length=500)
    original_filename = models.CharField(max_length=255)
    file_size = models.BigIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True)
    status = models.CharField(
        max_length=32, choices=Status.choices, default=Status.PENDING_ANALYSIS
    )
    moderation_reason = models.TextField(blank=True)
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="moderated_submissions",
    )
    moderated_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    publication_receipt = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def evr(self):
        return f"{self.epoch}:{self.version}-{self.release}"

    def __str__(self):
        return f"{self.application.package_name} {self.evr} ({self.status})"


class AnalysisResult(models.Model):
    class Status(models.TextChoices):
        PASS = "pass", "Réussi"
        FAIL = "fail", "Échec"
        WARN = "warn", "Avertissement"
        SKIP = "skip", "Ignoré"

    submission = models.ForeignKey(
        Submission, on_delete=models.CASCADE, related_name="analysis_results"
    )
    name = models.CharField(max_length=100)
    status = models.CharField(max_length=16, choices=Status.choices)
    detail = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.name}: {self.status}"


class ModerationDecision(models.Model):
    class Decision(models.TextChoices):
        APPROVE = "approve", "Approbation"
        REJECT = "reject", "Rejet"

    submission = models.ForeignKey(
        Submission, on_delete=models.PROTECT, related_name="moderation_decisions"
    )
    moderator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    decision = models.CharField(max_length=16, choices=Decision.choices)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.submission} — {self.decision}"
