import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.test import SimpleTestCase

from store.services.process import VerificationFailed
from store.services.signing import GPGKeyService


@skipUnless(shutil.which("gpg"), "GPG est nécessaire pour ce test d’intégration")
class GPGKeyServiceTests(SimpleTestCase):
    def test_public_key_fingerprint_and_challenge_roundtrip(self):
        with tempfile.TemporaryDirectory(prefix="store-gpg-test-") as directory:
            root = Path(directory)
            home = root / "home"
            home.mkdir(mode=0o700)
            subprocess.run(
                [
                    "gpg",
                    "--homedir",
                    str(home),
                    "--batch",
                    "--yes",
                    "--pinentry-mode",
                    "loopback",
                    "--passphrase",
                    "",
                    "--quick-generate-key",
                    "Store Test <store@example.invalid>",
                    "ed25519",
                    "sign",
                    "never",
                ],
                check=True,
                capture_output=True,
            )
            public_key = subprocess.run(
                ["gpg", "--homedir", str(home), "--batch", "--armor", "--export"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
            service = GPGKeyService()
            fingerprint = service.inspect_public_key(public_key)
            challenge = "challenge-de-test-sailfish-store"
            challenge_path = root / "challenge.txt"
            signature_path = root / "challenge.txt.asc"
            challenge_path.write_text(challenge)
            subprocess.run(
                [
                    "gpg",
                    "--homedir",
                    str(home),
                    "--batch",
                    "--yes",
                    "--armor",
                    "--detach-sign",
                    "--output",
                    str(signature_path),
                    str(challenge_path),
                ],
                check=True,
                capture_output=True,
            )
            signature = signature_path.read_text()
            self.assertTrue(
                service.verify_challenge(public_key, challenge, signature, fingerprint)
            )
            with self.assertRaises(VerificationFailed):
                service.verify_challenge(
                    public_key,
                    challenge + "-modifie",
                    signature,
                    fingerprint,
                )
