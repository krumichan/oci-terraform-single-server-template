"""Check the commands exposed to the Tokyo workflow's restricted SSH key."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 40


class CommandTest(unittest.TestCase):
    """A CI invocation may only select an operation and a full release SHA."""

    def invoke(self, command):
        with tempfile.TemporaryDirectory() as workspace:
            sudo = Path(workspace) / "sudo"
            sudo.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n', encoding="utf-8")
            sudo.chmod(0o755)
            env = {**os.environ, "SSH_ORIGINAL_COMMAND": command, "PATH": f"{workspace}:{os.environ['PATH']}"}
            return subprocess.run(["bash", str(ROOT / "ci-ssh.sh")], env=env, capture_output=True, text=True)

    def test_valid_commands(self):
        for command in ("status", "rollback", f"prepare {SHA}", f"deploy {SHA}"):
            with self.subTest(command=command):
                result = self.invoke(command)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(
                    result.stdout.splitlines(),
                    ["-n", "/usr/local/sbin/translacat-tokyo-release", *command.split()],
                )

    def test_invalid_commands(self):
        for command in ("", "bash", "deploy", "status extra", f"deploy {SHA} extra", "prepare ../current"):
            with self.subTest(command=command):
                self.assertEqual(self.invoke(command).returncode, 64)
