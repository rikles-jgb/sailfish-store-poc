import os
import subprocess


class ToolError(Exception):
    pass


class VerificationFailed(Exception):
    pass


class WorkflowError(Exception):
    pass


def run_command(arguments, input_text=None, timeout=60):
    environment = os.environ.copy()
    environment["LC_ALL"] = "C"
    try:
        result = subprocess.run(
            arguments,
            input=input_text,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=environment,
            check=False,
        )
    except FileNotFoundError as error:
        raise ToolError(f"Outil indisponible : {arguments[0]}") from error
    except subprocess.TimeoutExpired as error:
        raise ToolError(f"Délai dépassé pour {arguments[0]}") from error
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()[:2000]
        raise VerificationFailed(detail or f"Échec de {arguments[0]}")
    return result
