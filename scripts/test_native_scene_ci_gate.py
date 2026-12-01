"""Source-only guard for the installed scene proof's Electron runtime admission.

The exact installed archive is SHA-256 checked by install-supported-electron.sh.
A second headless Electron startup under Xvfb can fail without exercising the
actual GUI/editor, so this check requires an on-disk version assertion and
retains the independent real desktop creative-revision workload.
"""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/zx7-native-scene-candidate.yml"


class InstalledSceneElectronProbeTests(unittest.TestCase):
    def test_exact_installed_version_is_verified_without_spurious_headless_launch(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        block = re.search(
            r"(?ms)^      - name: Build real save-authoritative Electron desktop scene variant\n"
            r"(?P<steps>.*?)(?=^      - name:|\Z)",
            workflow,
        )
        self.assertIsNotNone(block, "Installed scene build job removed")
        build = block.group("steps")
        for requirement in (
            'install-ci-dependencies.sh" supported-electron',
            "npm run build",
            "test -s dist/index.html",
            'helper="$PWD/node_modules/electron/dist/chrome-sandbox"',
            "sudo chmod 4755",
            'version_file="$PWD/node_modules/electron/dist/version"',
            'test -f "$version_file"',
            'test "${installed_version#v}" = "45.2.3"',
        ):
            with self.subTest(requirement=requirement):
                self.assertIn(requirement, build)
        self.assertNotIn("xvfb-run", build)
        self.assertNotIn("electron --version", build)

    def test_actual_save_authoritative_gui_and_source_pins_stay_mandatory(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('prepare-native-save-order-candidate.sh', workflow)
        self.assertIn('collab_save_order_revision', workflow)
        self.assertIn('mcp-e2e.py', workflow)
        self.assertIn('--xvfb-binary /usr/bin/Xvfb', workflow)
        self.assertIn('--display 127.0.0.1:97', workflow)
        self.assertIn('git -C third_party/velorn diff --exit-code HEAD --', workflow)


if __name__ == "__main__":
    unittest.main()
