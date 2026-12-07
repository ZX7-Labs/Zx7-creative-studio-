"""Offline source-lineage guard for real original-camera native A/V proof.

Protects against the observed real physical failure: a legacy bare upstream
Electron save ACK did not converge to the saved native project revision.
The original editor remains pinned and unchanged; production proof must run
on ZX7's reproducible source-locked cumulative editor.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/zx7-original-camera-native-export.yml"


class OriginalCameraInstalledSourceTests(unittest.TestCase):
    def test_camera_proof_is_bound_to_integrated_save_authoritative_native_source(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("prepare-native-loss-aware-extract-candidate.sh", source)
        self.assertIn("loss_aware_extract_revision", source)
        self.assertIn("--install", source)
        self.assertIn('ZX7_CAMERA_EDITOR=', source)
        self.assertIn('--source "$ZX7_CAMERA_EDITOR"', source)
        self.assertIn('git -C "$ZX7_CAMERA_EDITOR" diff --exit-code HEAD --', source)
        self.assertNotIn('--source "$GITHUB_WORKSPACE/third_party/velorn"', source)
        self.assertNotIn("working-directory: third_party/velorn", source)
        self.assertIn("b3c02adbd5c0779feb8abf34978299e9502cc0e7", source)
        self.assertIn("ORIGINAL_CAMERA_SOURCE_CUSTODY", source)
        self.assertIn("--camera-sha256", source)

    def test_gui_keyboard_proof_requires_a_real_installed_xdotool(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        install = source.split(
            "sudo apt-get install -y --no-install-recommends", 1)[1].split(
            "python -m pip install", 1)[0]
        self.assertIn("xdotool", install)
        self.assertIn("command -v xdotool >/dev/null", source)
        self.assertIn("inject_gui_keyboard", (
            ROOT / "engines/velorn/mcp-e2e.py").read_text(encoding="utf-8"))

    def test_crash_proof_uses_only_source_authorized_isolated_xvfb_display(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        implementation = (
            ROOT / "engines/velorn/native_crash_proof.py").read_text(
                encoding="utf-8")
        self.assertIn('display != "127.0.0.1:97"', implementation)
        self.assertIn("--display 127.0.0.1:97", source)
        self.assertNotIn("--display 127.0.0.1:95", source)
        self.assertIn("--xvfb-binary /usr/bin/Xvfb", source)

    def test_source_guard_runs_before_network_camera_and_physical_proof(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("  source-provenance:", source)
        self.assertIn("    needs: source-provenance", source)
        self.assertIn("python -m unittest scripts.test_original_camera_workflow -v", source)
        self.assertIn("Prove original camera native import, edit", source)


if __name__ == "__main__":
    unittest.main()
