import json
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.test import override_settings
from django.utils import timezone

from store.models import APIToken, Application, Developer, GPGKey, Submission
from store.services.process import VerificationFailed

from .base import StoreTestCase


class AuthenticationTests(StoreTestCase):
    def test_submission_requires_a_token(self):
        response = self.client.post("/api/v1/submissions/", data={})
        self.assertEqual(response.status_code, 401)

    def test_revoked_token_is_rejected(self):
        self.token.revoked_at = timezone.now()
        self.token.save(update_fields=["revoked_at"])
        response = self.submit()
        self.assertEqual(response.status_code, 401)

    def test_inactive_developer_is_rejected(self):
        self.developer.is_active = False
        self.developer.save(update_fields=["is_active"])
        response = self.submit()
        self.assertEqual(response.status_code, 401)


class ApplicationAPITests(StoreTestCase):
    def test_developer_can_register_an_application(self):
        response = self.client.post(
            "/api/v1/apps/",
            data=json.dumps(
                {
                    "package_name": "harbour-new",
                    "name": "Nouvelle application",
                    "summary": "Résumé",
                    "description": "Description",
                }
            ),
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 201, response.content)
        application = Application.objects.get(package_name="harbour-new")
        self.assertEqual(application.developer, self.developer)
        self.assertTrue(application.slug)

    def test_duplicate_package_name_is_rejected(self):
        response = self.client.post(
            "/api/v1/apps/",
            data=json.dumps(
                {
                    "package_name": self.application.package_name,
                    "name": "Doublon",
                    "summary": "Résumé",
                }
            ),
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 400)

    def test_public_catalog_is_empty_before_publication(self):
        response = self.client.get("/api/v1/catalog/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["applications"], [])


class KeyAPITests(StoreTestCase):
    @patch("store.api_views.GPGKeyService")
    def test_key_registration_and_challenge_verification(self, service_class):
        service_class.return_value.inspect_public_key.return_value = "B" * 40
        public_key = "-----BEGIN PGP PUBLIC KEY BLOCK-----\nabc\n-----END PGP PUBLIC KEY BLOCK-----"
        response = self.client.post(
            "/api/v1/keys/",
            data=json.dumps({"public_key": public_key}),
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 201, response.content)
        payload = response.json()
        key = GPGKey.objects.get(pk=payload["id"])
        self.assertFalse(key.is_verified)
        service_class.return_value.verify_challenge.return_value = True
        response = self.client.post(
            f"/api/v1/keys/{key.id}/verify/",
            data=json.dumps({"signature": "-----BEGIN PGP SIGNATURE-----\nabc\n-----END PGP SIGNATURE-----"}),
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        key.refresh_from_db()
        self.assertTrue(key.is_verified)
        service_class.return_value.verify_challenge.assert_called_once_with(
            key.public_key,
            key.challenge,
            "-----BEGIN PGP SIGNATURE-----\nabc\n-----END PGP SIGNATURE-----",
            key.fingerprint,
        )

    @patch("store.api_views.GPGKeyService")
    def test_invalid_challenge_signature_is_rejected(self, service_class):
        service_class.return_value.inspect_public_key.return_value = "C" * 40
        service_class.return_value.verify_challenge.side_effect = VerificationFailed("Invalide")
        response = self.client.post(
            "/api/v1/keys/",
            data=json.dumps(
                {"public_key": "-----BEGIN PGP PUBLIC KEY BLOCK-----\nabc\n-----END PGP PUBLIC KEY BLOCK-----"}
            ),
            content_type="application/json",
            **self.auth,
        )
        key_id = response.json()["id"]
        response = self.client.post(
            f"/api/v1/keys/{key_id}/verify/",
            data=json.dumps({"signature": "invalid"}),
            content_type="application/json",
            **self.auth,
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(GPGKey.objects.get(pk=key_id).is_verified)


class SubmissionAPITests(StoreTestCase):
    def test_valid_submission_reaches_human_moderation(self):
        response = self.submit()
        self.assertEqual(response.status_code, 201, response.content)
        payload = response.json()
        self.assertEqual(payload["status"], Submission.Status.PENDING_MODERATION)
        self.assertEqual(len(payload["sha256"]), 64)
        self.assertEqual(
            {result["name"] for result in payload["analysis"]},
            {"Empreinte du fichier", "Signature RPM", "Métadonnées RPM", "Anti-retour arrière"},
        )
        submission = Submission.objects.get(pk=payload["id"])
        self.assertEqual(submission.developer, self.developer)
        self.assertTrue(submission.rpm_file.name.endswith("package.rpm"))

    def test_invalid_signature_is_rejected_automatically(self):
        response = self.submit(signature_valid=False)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["status"], Submission.Status.REJECTED)
        result = Submission.objects.get(pk=response.json()["id"]).analysis_results.get(
            name="Signature RPM"
        )
        self.assertEqual(result.status, "fail")

    def test_metadata_mismatch_is_rejected(self):
        metadata = self.metadata(version="9.9")
        response = self.submit(metadata=metadata, version="1.0")
        self.assertEqual(response.json()["status"], Submission.Status.REJECTED)
        self.assertEqual(
            Submission.objects.get(pk=response.json()["id"]).analysis_results.get(
                name="Métadonnées RPM"
            ).status,
            "fail",
        )

    def test_non_rpm_file_is_rejected_before_storage(self):
        response = self.submit(rpm=ContentFile(b"not an rpm", name="bad.rpm"))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Submission.objects.count(), 0)

    def test_older_version_is_rejected(self):
        self.create_submission_record(Submission.Status.PUBLISHED, version="2.0")
        response = self.submit()
        self.assertEqual(response.json()["status"], Submission.Status.REJECTED)
        self.assertEqual(
            Submission.objects.get(pk=response.json()["id"]).analysis_results.get(
                name="Anti-retour arrière"
            ).status,
            "fail",
        )

    def test_same_evr_can_be_submitted_for_another_architecture(self):
        self.create_submission_record(Submission.Status.PUBLISHED, version="1.0")
        metadata = self.metadata(architecture="armv7hl")
        response = self.submit(metadata=metadata, architecture="armv7hl")
        self.assertEqual(response.json()["status"], Submission.Status.PENDING_MODERATION)

    def test_tool_failure_sets_analysis_error_instead_of_rejecting_the_developer(self):
        with override_settings(
            SIGNATURE_VERIFIER_CLASS="store.tests.fakes.BrokenSignatureVerifier"
        ):
            response = self.submit()
        self.assertEqual(response.json()["status"], Submission.Status.ANALYSIS_ERROR)

    def test_path_separators_are_rejected_in_version_metadata(self):
        metadata = self.metadata(version="../1.0")
        response = self.submit(metadata=metadata, version="../1.0")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "invalid_metadata")
        self.assertEqual(Submission.objects.count(), 0)

    def test_unverified_key_cannot_submit(self):
        self.key.is_verified = False
        self.key.save(update_fields=["is_verified"])
        response = self.submit()
        self.assertEqual(response.status_code, 403)

    def test_developer_cannot_use_another_developers_application(self):
        other = Developer.objects.create(name="Bob", slug="bob")
        _, raw_token = APIToken.issue(other, "ci")
        other_key = GPGKey.objects.create(
            developer=other,
            public_key=self.key.public_key,
            fingerprint="E" * 40,
            is_verified=True,
        )
        response = self.client.post(
            "/api/v1/submissions/",
            data={
                "package_name": self.application.package_name,
                "key_id": str(other_key.id),
                "version": "1.0",
                "release": "1",
                "architecture": "aarch64",
                "rpm": ContentFile(b"\xed\xab\xee\xdb{}", name="demo.rpm"),
            },
            HTTP_AUTHORIZATION=f"Token {raw_token}",
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Submission.objects.count(), 0)

    def test_submission_detail_is_limited_to_its_owner(self):
        submission_id = self.submit().json()["id"]
        other = Developer.objects.create(name="Bob", slug="bob")
        _, raw_token = APIToken.issue(other, "ci")
        response = self.client.get(
            f"/api/v1/submissions/{submission_id}/",
            HTTP_AUTHORIZATION=f"Token {raw_token}",
        )
        self.assertEqual(response.status_code, 404)
        response = self.client.get(f"/api/v1/submissions/{submission_id}/", **self.auth)
        self.assertEqual(response.status_code, 200)
