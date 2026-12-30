import hashlib
import tempfile
from pathlib import Path

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.utils import timezone

from store.models import APIToken, Application, Developer, GPGKey, Submission

from .fakes import rpm_content


class StoreTestCase(TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory(prefix="store-tests-")
        self.addCleanup(self.temporary_directory.cleanup)
        media_root = Path(self.temporary_directory.name) / "media"
        self.settings_override = override_settings(
            MEDIA_ROOT=media_root,
            SIGNATURE_VERIFIER_CLASS="store.tests.fakes.FakeSignatureVerifier",
            RPM_INSPECTOR_CLASS="store.tests.fakes.FakeRpmInspector",
            REPOSITORY_PUBLISHER_CLASS="store.tests.fakes.FakeRepositoryPublisher",
        )
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.developer = Developer.objects.create(name="Alice", slug="alice")
        self.token, self.raw_token = APIToken.issue(self.developer, "test-ci")
        self.key = GPGKey.objects.create(
            developer=self.developer,
            public_key="-----BEGIN PGP PUBLIC KEY BLOCK-----\ntest\n-----END PGP PUBLIC KEY BLOCK-----",
            fingerprint="A" * 40,
            is_verified=True,
            verified_at=timezone.now(),
        )
        self.application = Application.objects.create(
            developer=self.developer,
            package_name="harbour-demo",
            name="Démo",
            summary="Application de démonstration",
            description="Description de test",
        )

    @property
    def auth(self):
        return {"HTTP_AUTHORIZATION": f"Token {self.raw_token}"}

    def metadata(self, **overrides):
        metadata = {
            "name": self.application.package_name,
            "epoch": 0,
            "version": "1.0",
            "release": "1",
            "architecture": "aarch64",
        }
        metadata.update(overrides)
        return metadata

    def submit(self, metadata=None, signature_valid=True, **overrides):
        metadata = metadata or self.metadata()
        data = {
            "package_name": self.application.package_name,
            "key_id": str(self.key.id),
            "epoch": metadata["epoch"],
            "version": metadata["version"],
            "release": metadata["release"],
            "architecture": metadata["architecture"],
            "changelog": "Version de test",
            "rpm": ContentFile(
                rpm_content(metadata, signature_valid=signature_valid),
                name="demo.rpm",
            ),
        }
        data.update(overrides)
        return self.client.post("/api/v1/submissions/", data=data, **self.auth)

    def create_submission_record(
        self,
        status,
        version="1.0",
        release="1",
        epoch=0,
        architecture="aarch64",
    ):
        metadata = self.metadata(
            version=version,
            release=release,
            epoch=epoch,
            architecture=architecture,
        )
        content = rpm_content(metadata)
        submission = Submission(
            application=self.application,
            developer=self.developer,
            gpg_key=self.key,
            epoch=epoch,
            version=version,
            release=release,
            architecture=metadata["architecture"],
            original_filename="demo.rpm",
            file_size=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
            status=status,
        )
        submission.rpm_file.save("package.rpm", ContentFile(content), save=False)
        if status == Submission.Status.PUBLISHED:
            submission.published_at = timezone.now()
            submission.publication_receipt = {"path": "Packages/demo.rpm"}
        submission.save()
        return submission
