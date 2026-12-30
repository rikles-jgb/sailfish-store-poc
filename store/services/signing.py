import re
import tempfile
from pathlib import Path

from django.conf import settings

from .process import VerificationFailed, run_command


class GPGKeyService:
    def inspect_public_key(self, public_key):
        with tempfile.TemporaryDirectory(prefix="store-gpg-inspect-") as directory:
            home = Path(directory) / "gnupg"
            home.mkdir(mode=0o700)
            result = run_command(
                [
                    settings.GPG_BIN,
                    "--homedir",
                    str(home),
                    "--batch",
                    "--with-colons",
                    "--import-options",
                    "show-only",
                    "--import",
                ],
                input_text=public_key,
            )
        primary_keys = 0
        fingerprint = ""
        for line in result.stdout.splitlines():
            fields = line.split(":")
            if fields[0] == "pub":
                primary_keys += 1
            elif fields[0] == "fpr" and primary_keys == 1 and not fingerprint:
                fingerprint = fields[9].upper()
        if primary_keys != 1 or not re.fullmatch(r"[0-9A-F]{40,64}", fingerprint):
            raise VerificationFailed(
                "La clé doit contenir une seule clé primaire GPG valide."
            )
        return fingerprint

    def verify_challenge(self, public_key, challenge, signature, expected_fingerprint):
        with tempfile.TemporaryDirectory(prefix="store-gpg-verify-") as directory:
            root = Path(directory)
            home = root / "gnupg"
            home.mkdir(mode=0o700)
            run_command(
                [settings.GPG_BIN, "--homedir", str(home), "--batch", "--quiet", "--import"],
                input_text=public_key,
            )
            challenge_path = root / "challenge.txt"
            signature_path = root / "challenge.txt.asc"
            challenge_path.write_bytes(challenge.encode())
            signature_path.write_text(signature)
            result = run_command(
                [
                    settings.GPG_BIN,
                    "--homedir",
                    str(home),
                    "--batch",
                    "--status-fd",
                    "1",
                    "--verify",
                    str(signature_path),
                    str(challenge_path),
                ]
            )
        valid_signature = ""
        for line in result.stdout.splitlines():
            if line.startswith("[GNUPG:] VALIDSIG "):
                valid_signature = line.split()[2:]
        if not valid_signature:
            raise VerificationFailed("Signature GPG invalide.")
        primary_fingerprint = valid_signature[-1].upper()
        if primary_fingerprint != expected_fingerprint.upper():
            raise VerificationFailed("La signature ne correspond pas à la clé enregistrée.")
        return True


class RpmSignatureVerifier:
    def verify(self, rpm_path, public_key, fingerprint):
        with tempfile.TemporaryDirectory(prefix="store-rpm-verify-") as directory:
            root = Path(directory)
            home = root / "gnupg"
            rpmdb = root / "rpmdb"
            home.mkdir(mode=0o700)
            rpmdb.mkdir(mode=0o700)
            run_command(
                [settings.GPG_BIN, "--homedir", str(home), "--batch", "--quiet", "--import"],
                input_text=public_key,
            )
            exported = run_command(
                [
                    settings.GPG_BIN,
                    "--homedir",
                    str(home),
                    "--batch",
                    "--armor",
                    "--export",
                    fingerprint,
                ]
            )
            if "BEGIN PGP PUBLIC KEY BLOCK" not in exported.stdout:
                raise VerificationFailed("Impossible d’exporter la clé développeur.")
            key_path = root / "developer-key.asc"
            key_path.write_text(exported.stdout)
            run_command(
                [
                    settings.RPMKEYS_BIN,
                    "--dbpath",
                    str(rpmdb),
                    "--import",
                    str(key_path),
                ]
            )
            result = run_command(
                [
                    settings.RPM_BIN,
                    "--dbpath",
                    str(rpmdb),
                    "--checksig",
                    "--verbose",
                    str(rpm_path),
                ]
            )
        output = f"{result.stdout}\n{result.stderr}".strip()
        lowered = output.lower()
        if any(marker in lowered for marker in ["not ok", "missing key", "no key"]):
            raise VerificationFailed("Signature RPM invalide.")
        if not re.search(r"signature[^\n]*\bok\b", lowered):
            raise VerificationFailed("Aucune signature RPM valide n’a été détectée.")
        return output[-2000:]
