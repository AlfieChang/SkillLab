"""Unittest coverage for fixed offline fixtures and fail-closed selection."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import probes
finally:
    sys.path.pop(0)


class ProbeTests(unittest.TestCase):
    def test_no_implicit_trust(self):
        with tempfile.TemporaryDirectory(dir=probes._HERE.parent) as td, mock.patch.object(probes,'_HERE',Path(td)), mock.patch.object(probes.subprocess, 'run') as child:
            rows=probes.run()
            self.assertEqual(4,len(rows))
            self.assertTrue(all(x['status']=='skip' for x in rows))
            child.assert_not_called()

    def test_only_known_ids_may_run(self):
        with mock.patch.object(probes, "_one", return_value=("pass", "检查通过")) as probe:
            self.assertEqual([], probes.run([]))
            self.assertEqual([], probes.run(["../test.py", "caveman", "--all"]))
            probe.assert_not_called()
            rows = probes.run(["distilly", "distilly", "unlisted"])
            self.assertEqual(["distilly"], [r["id"] for r in rows])
            probe.assert_called_once()
            self.assertEqual(1, len(probes.run("huashu-nuwa")))

    def test_missing_and_changed_scripts_are_never_executed(self):
        with tempfile.TemporaryDirectory(dir=probes._HERE.parent) as td, \
                mock.patch.object(probes, "_SKILLS", Path(td)), \
                mock.patch.object(probes, "_preflight"), \
                mock.patch.object(probes.subprocess, "run") as child:
            root = Path(td) / "huashu-nuwa"
            (root / "scripts").mkdir(parents=True)
            (root / "SKILL.md").touch()
            self.assertEqual("skip", probes.run("huashu-nuwa")[0]["status"])
            (root / "scripts/srt_to_transcript.py").write_bytes(b"changed")
            row = probes.run("huashu-nuwa")[0]
            self.assertEqual("skip", row["status"])
            self.assertIn("指纹", row["detail"])
            child.assert_not_called()

    def test_runtime_pin_and_link_guard(self):
        with tempfile.TemporaryDirectory(dir=probes._HERE.parent) as td:
            file = Path(td) / "fixture"
            file.write_bytes(b"sample")
            sha = hashlib.sha256(b"sample").hexdigest()
            self.assertEqual(b"sample", probes._verified(file, sha))
            with self.assertRaises(probes._Skip):
                probes._verified(file, "f" * 64)
            with mock.patch.object(probes, "_plain", return_value=False):
                with self.assertRaises(probes._Skip):
                    probes._verified(file, sha)

    def test_process_options_and_no_inherited_secrets(self):
        with mock.patch.dict(probes.os.environ, {"EXAMPLE_SECRET": "private"}), \
                mock.patch.object(probes.subprocess, "run") as child:
            child.return_value = subprocess.CompletedProcess([], 0, b"ok")
            self.assertEqual("ok", probes._execute(probes._HERE, "fixture.py"))
            cmd = child.call_args.args[0]
            settings = child.call_args.kwargs
            self.assertEqual(str(probes._PY), cmd[0])
            self.assertTrue({"-I", "-B", "-S"}.issubset(cmd))
            self.assertNotIn("EXAMPLE_SECRET", settings["env"])
            self.assertEqual(settings["env"]["HOME"], str(probes._HERE))
            self.assertFalse(settings.get("shell"))
            self.assertLessEqual(settings["timeout"], 30)
            self.assertEqual(getattr(subprocess, "CREATE_NO_WINDOW", 0),
                             settings["creationflags"])

    def test_errors_are_redacted_and_scratch_is_removed(self):
        with tempfile.TemporaryDirectory(dir=probes._HERE.parent) as td, \
                mock.patch.object(probes, "_HERE", Path(td)), \
                mock.patch.object(probes, "_SKILLS", Path(td)), \
                mock.patch.object(probes, "_preflight"), \
                mock.patch.object(probes, "_verified", return_value=b"fixture"), \
                mock.patch.object(probes.subprocess, "run") as child:
            name = "huashu-nuwa"
            (Path(td) / name).mkdir()
            (Path(td) / name / "SKILL.md").touch()
            for issue, expected in ((subprocess.TimeoutExpired("private", 12), "超时"),
                                    (PermissionError("private"), "权限"),
                                    (RuntimeError("private"), "异常")):
                child.side_effect = issue
                row = probes.run(name)[0]
                self.assertEqual("fail", row["status"])
                self.assertIn(expected, row["detail"])
                self.assertNotIn("private", row["detail"])
                self.assertFalse(list(Path(td).glob(".probe-*")))


if __name__ == "__main__":
    unittest.main()
