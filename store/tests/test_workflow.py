import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings

from store.models import ModerationDecision, Submission
from store.services.moderation import moderate_submission
from store.services.process import ToolError, WorkflowError
from store.services.publisher import RepositoryPublisher, publish_submission
from store.services.utils import file_sha256

from .base import StoreTestCase


class ModerationWorkflowTests(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.moderator = get_user_model().objects.create_user(
            username="moderator",
            password="test-password",
            is_staff=True,
        )
        self.submission = Submission.objects.get(pk=self.submit().json()["id"])

    def test_rejection_requires_a_reason_and_is_audited(self):
        with self.assertRaises(WorkflowError):
            moderate_submission(
                self.submission.id,
                self.moderator,
                ModerationDecision.Decision.REJECT,
                "",
            )
        moderate_submission(
            self.submission.id,
            self.moderator,
            ModerationDecision.Decision.REJECT,
            "Permissions non justifiées",
        )
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, Submission.Status.REJECTED)
        decision = ModerationDecision.objects.get(submission=self.submission)
        self.assertEqual(decision.moderator, self.moderator)
        self.assertEqual(decision.reason, "Permissions non justifiées")

    def test_approval_then_publication_updates_public_catalog(self):
        moderate_submission(
            self.submission.id,
            self.moderator,
            ModerationDecision.Decision.APPROVE,
            "Contrôles satisfaisants",
        )
        publish_submission(self.submission.id)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, Submission.Status.PUBLISHED)
        response = self.client.get("/api/v1/catalog/")
        self.assertEqual(len(response.json()["applications"]), 1)
        self.assertEqual(response.json()["applications"][0]["latest_version"], "0:1.0-1")
        response = self.client.get(f"/apps/{self.application.slug}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "0:1.0-1")

    def test_a_decided_submission_cannot_be_moderated_twice(self):
        moderate_submission(
            self.submission.id,
            self.moderator,
            ModerationDecision.Decision.APPROVE,
        )
        with self.assertRaises(WorkflowError):
            moderate_submission(
                self.submission.id,
                self.moderator,
                ModerationDecision.Decision.REJECT,
                "Tentative tardive",
            )
        self.assertEqual(ModerationDecision.objects.filter(submission=self.submission).count(), 1)

    def test_conflicting_evr_cannot_be_approved(self):
        self.create_submission_record(Submission.Status.APPROVED, version="1.0")
        with self.assertRaises(WorkflowError):
            moderate_submission(
                self.submission.id,
                self.moderator,
                ModerationDecision.Decision.APPROVE,
            )

    def test_moderation_pages_require_staff(self):
        response = self.client.get("/moderation/")
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.moderator)
        response = self.client.get("/moderation/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Démo")

    def test_publish_command_uses_the_configured_publisher(self):
        moderate_submission(
            self.submission.id,
            self.moderator,
            ModerationDecision.Decision.APPROVE,
        )
        call_command("publish_approved", verbosity=0)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, Submission.Status.PUBLISHED)


class PublisherSafetyTests(StoreTestCase):
    def test_real_publisher_refuses_to_publish_without_repository_signing_key(self):
        submission = self.create_submission_record(Submission.Status.APPROVED)
        with override_settings(REPO_GPG_HOMEDIR="", REPO_KEY_FINGERPRINT=""):
            with self.assertRaises(ToolError):
                RepositoryPublisher().publish(submission.id)
        submission.refresh_from_db()
        self.assertEqual(submission.status, Submission.Status.APPROVED)

    def test_real_publisher_rejects_unapproved_submission(self):
        submission = self.create_submission_record(Submission.Status.PENDING_MODERATION)
        with override_settings(REPO_GPG_HOMEDIR="/tmp/unused", REPO_KEY_FINGERPRINT="D" * 40):
            with self.assertRaises(WorkflowError):
                RepositoryPublisher().publish(submission.id)

    def test_real_publisher_rejects_path_traversal_metadata(self):
        submission = self.create_submission_record(
            Submission.Status.APPROVED,
            version="../1.0",
        )
        with tempfile.TemporaryDirectory(prefix="store-publisher-path-") as directory:
            with override_settings(
                REPOSITORY_ROOT=Path(directory) / "repository",
                REPO_GPG_HOMEDIR="/tmp/unused",
                REPO_KEY_FINGERPRINT="D" * 40,
            ):
                with self.assertRaises(WorkflowError):
                    RepositoryPublisher().publish(submission.id)
            self.assertFalse((Path(directory) / "repository").exists())

    def test_real_publisher_generates_and_signs_repository_metadata(self):
        submission = self.create_submission_record(Submission.Status.APPROVED)
        with tempfile.TemporaryDirectory(prefix="store-publisher-test-") as directory:
            root = Path(directory)
            repository = root / "repository"
            createrepo = root / "createrepo_c"
            createrepo.write_text(
                "#!/bin/sh\n"
                "mkdir -p \"$1/repodata\"\n"
                "printf '<repomd/>' > \"$1/repodata/repomd.xml\"\n"
            )
            createrepo.chmod(0o755)
            gpg = root / "gpg"
            gpg.write_text(
                "#!/bin/sh\n"
                "output=''\n"
                "while [ \"$#\" -gt 0 ]; do\n"
                "  if [ \"$1\" = '--output' ]; then shift; output=$1; fi\n"
                "  shift\n"
                "done\n"
                "printf 'signature-de-test' > \"$output\"\n"
            )
            gpg.chmod(0o755)
            with override_settings(
                REPOSITORY_ROOT=repository,
                CREATEREPO_C_BIN=str(createrepo),
                GPG_BIN=str(gpg),
                REPO_GPG_HOMEDIR=str(root / "repo-gnupg"),
                REPO_KEY_FINGERPRINT="F" * 40,
            ):
                published = RepositoryPublisher().publish(submission.id)
            package = repository / "Packages" / "harbour-demo-1.0-1.aarch64.rpm"
            self.assertTrue(package.exists())
            self.assertEqual(file_sha256(package), submission.sha256)
            self.assertEqual(
                (repository / "repodata" / "repomd.xml.asc").read_text(),
                "signature-de-test",
            )
            self.assertEqual(published.status, Submission.Status.PUBLISHED)
            self.assertEqual(
                published.publication_receipt["repository_key_fingerprint"],
                "F" * 40,
            )
