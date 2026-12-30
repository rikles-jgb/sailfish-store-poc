from dataclasses import dataclass

from django.conf import settings

from .process import VerificationFailed, run_command


@dataclass(frozen=True)
class RpmMetadata:
    name: str
    epoch: int
    version: str
    release: str
    architecture: str


class RpmInspector:
    def inspect(self, rpm_path):
        query_format = "%{NAME}\\n%{EPOCH}\\n%{VERSION}\\n%{RELEASE}\\n%{ARCH}\\n"
        result = run_command(
            [settings.RPM_BIN, "-qp", "--qf", query_format, str(rpm_path)]
        )
        lines = result.stdout.splitlines()
        if len(lines) != 5:
            raise VerificationFailed("Métadonnées RPM illisibles.")
        name, epoch, version, release, architecture = lines
        try:
            epoch_number = 0 if epoch == "(none)" else int(epoch)
        except ValueError as error:
            raise VerificationFailed("Epoch RPM invalide.") from error
        if not all([name, version, release, architecture]):
            raise VerificationFailed("Métadonnées RPM incomplètes.")
        return RpmMetadata(name, epoch_number, version, release, architecture)
