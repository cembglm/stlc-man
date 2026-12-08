import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.ifarlab_transport import IFARLabTransport


def _transport(calls):
    def runner(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, b"accepted\n", b"")

    return IFARLabTransport(
        host="restricted.example.invalid",
        user="fixture",
        identity_file=Path("id_ifarlab"),
        known_hosts_file=Path("known_hosts"),
        runner=runner,
    )


def test_submission_uses_restricted_submit_tar_stream(tmp_path):
    calls = []
    transport = _transport(calls)
    name = "S-2026-12-01-0001__REF_001__smoke"
    code = tmp_path / f"{name}.py"
    manifest = tmp_path / f"{name}.manifest.json"
    code.write_text("def test_ref_001():\n    assert True\n", encoding="utf-8")
    manifest.write_text(
        json.dumps(
            {
                "code_sha256": hashlib.sha256(code.read_bytes()).hexdigest(),
                "original_filename": code.name,
            }
        ),
        encoding="utf-8",
    )

    transport.send_submission(code, manifest)

    command, options = calls[0]
    assert command[-2:] == ["submit", code.name]
    assert command[0] == "ssh"
    assert "StrictHostKeyChecking=yes" in command
    assert "HostKeyAlgorithms=ssh-ed25519" in command
    assert "scp" not in command and "sftp" not in command
    with tarfile.open(fileobj=io.BytesIO(options["input"]), mode="r:") as archive:
        assert archive.getnames() == [code.name, manifest.name]


def test_mutant_request_checks_id_hash_and_uses_raw_json(tmp_path):
    calls = []
    transport = _transport(calls)
    diff_text = "--- a/file\n+++ b/file\n"
    request = tmp_path / "M-2026-0001.mutant_request.json"
    request.write_text(
        json.dumps(
            {
                "mutant_id": "M-2026-0001",
                "diff": {
                    "text": diff_text,
                    "sha256": hashlib.sha256(diff_text.encode()).hexdigest(),
                },
            }
        ),
        encoding="utf-8",
    )

    transport.send_mutant_request(request)

    command, options = calls[0]
    assert command[-2:] == ["mutant", request.name]
    assert options["input"] == request.read_bytes()


def test_mutant_request_rejects_wrong_diff_hash(tmp_path):
    request = tmp_path / "M-2026-0001.mutant_request.json"
    request.write_text(
        json.dumps(
            {"mutant_id": "M-2026-0001", "diff": {"text": "patch", "sha256": "0" * 64}}
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="diff.sha256"):
        _transport([]).send_mutant_request(request)
