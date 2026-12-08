"""Restricted-command transport for the IFARLAB joint-test endpoint.

The endpoint deliberately has no shell, SCP, or SFTP access.  Normal test
submissions are a two-file tar stream sent to ``submit``; mutant requests are
one validated JSON document sent to ``mutant``.
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
from typing import Callable, Optional, Sequence


SUBMISSION_NAME = re.compile(
    r"^S-[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{4}__(?:REF|MOTION)_[0-9]{3}"
    r"(?:\+[0-9]+)?__[a-z0-9_]+$"
)
MUTANT_NAME = re.compile(r"^(M-[0-9]{4}-[0-9]{4})\.mutant_request\.json$")
MAX_MUTANT_BYTES = 64 * 1024


class IFARLabTransportError(RuntimeError):
    """The local gate or remote restricted command rejected a transfer."""


Runner = Callable[..., subprocess.CompletedProcess[bytes]]


class IFARLabTransport:
    """Send approved artifacts through IFARLAB's restricted SSH commands."""

    def __init__(
        self,
        *,
        identity_file: Path,
        known_hosts_file: Path,
        host: str,
        user: str,
        port: int = 22,
        runner: Runner = subprocess.run,
    ) -> None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:-]*", host):
            raise ValueError("Invalid SSH host")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", user):
            raise ValueError("Invalid SSH user")
        if not 1 <= port <= 65535:
            raise ValueError("Invalid SSH port")
        self.identity_file = Path(identity_file)
        self.known_hosts_file = Path(known_hosts_file)
        self.host = host
        self.port = port
        self.user = user
        self.runner = runner

    def _ssh_command(self, command: str, filename: str) -> list[str]:
        return [
            "ssh",
            "-p",
            str(self.port),
            "-i",
            str(self.identity_file),
            "-o",
            "BatchMode=yes",
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            f"UserKnownHostsFile={self.known_hosts_file}",
            "-o",
            "HostKeyAlgorithms=ssh-ed25519",
            f"{self.user}@{self.host}",
            command,
            filename,
        ]

    def _run(self, command: Sequence[str], payload: bytes) -> subprocess.CompletedProcess[bytes]:
        result = self.runner(
            list(command), input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False
        )
        if result.returncode != 0:
            output = (result.stderr or result.stdout).decode("utf-8", errors="replace").strip()
            raise IFARLabTransportError(
                f"IFARLAB restricted command failed with exit {result.returncode}: {output}"
            )
        return result

    def send_submission(
        self, code_path: Path, manifest_path: Path
    ) -> subprocess.CompletedProcess[bytes]:
        """Send ``NAME.py`` plus ``NAME.manifest.json`` as a tar stream."""

        code_path = Path(code_path)
        manifest_path = Path(manifest_path)
        if code_path.suffix != ".py":
            raise ValueError("submission code must be a .py file")
        name = code_path.stem
        if not SUBMISSION_NAME.fullmatch(name):
            raise ValueError("submission filename does not follow the IFARLAB contract")
        if manifest_path.name != f"{name}.manifest.json":
            raise ValueError("code and manifest must use the same NAME")

        code = code_path.read_bytes()
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("manifest must be one UTF-8 JSON document") from exc
        if not isinstance(manifest, dict):
            raise ValueError("manifest must be a JSON object")
        actual_code_sha256 = hashlib.sha256(code).hexdigest()
        if manifest.get("code_sha256") != actual_code_sha256:
            raise ValueError("manifest code_sha256 does not match the Python file")
        if manifest.get("original_filename") != code_path.name:
            raise ValueError("manifest original_filename does not match the Python file")

        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as archive:
            archive.add(code_path, arcname=code_path.name, recursive=False)
            archive.add(manifest_path, arcname=manifest_path.name, recursive=False)
        return self._run(self._ssh_command("submit", code_path.name), stream.getvalue())

    def send_mutant_request(self, request_path: Path) -> subprocess.CompletedProcess[bytes]:
        """Validate and send one canonical v1.0 mutant request JSON file."""

        request_path = Path(request_path)
        match = MUTANT_NAME.fullmatch(request_path.name)
        if not match:
            raise ValueError("mutant request name must be M-YYYY-NNNN.mutant_request.json")
        payload = request_path.read_bytes()
        if len(payload) > MAX_MUTANT_BYTES:
            raise ValueError("mutant request exceeds 64 KB")
        try:
            document = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("mutant request must be one UTF-8 JSON document") from exc
        if not isinstance(document, dict):
            raise ValueError("mutant request must be a JSON object")
        mutant_id = match.group(1)
        if document.get("mutant_id") != mutant_id:
            raise ValueError("mutant_id does not match the request filename")
        diff = document.get("diff")
        if not isinstance(diff, dict) or not isinstance(diff.get("text"), str):
            raise ValueError("mutant request diff.text must be a string")
        actual_diff_sha256 = hashlib.sha256(diff["text"].encode("utf-8")).hexdigest()
        if diff.get("sha256") != actual_diff_sha256:
            raise ValueError("diff.sha256 does not match diff.text")
        return self._run(self._ssh_command("mutant", request_path.name), payload)
