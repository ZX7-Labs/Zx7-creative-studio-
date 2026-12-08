"""Offline admission for ZX7's source-installed official Electron security line.

Pinned source: electron/electron release v45.6.1 (3 Dec 2026), Linux x64 asset
SHA-256 c0970f342bf3d1483195437015f1bb0d319478f6c3d210d538ed21e4222f6a3c.
No external requests or unreviewed mirrors during this test.
"""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'engines/velorn/install-supported-electron.sh'
EXPECTED_SHA256 = 'c0970f342bf3d1483195437015f1bb0d319478f6c3d210d538ed21e4222f6a3c'


class SupportedElectronReleaseTests(unittest.TestCase):
    def test_pinned_binary_is_current_verified_stable_electron_45_not_old_45_2(self):
        source = SCRIPT.read_text(encoding='utf-8')
        self.assertRegex(source, r'(?m)^version=45\.6\.1$')
        self.assertRegex(source, rf'(?m)^digest={EXPECTED_SHA256}$')
        self.assertIn('archive="electron-v$version-linux-x64.zip"', source)
        self.assertIn('https://github.com/electron/electron/releases/download/v$version/$archive', source)
        self.assertIn("--proto '=https' --proto-redir '=https'", source)
        self.assertIn('sha256sum --check --status', source)
        self.assertIn('test "' + '$' + '{actual#v}" = "$version"', source)
        self.assertNotIn('ELECTRON_SKIP_BINARY_DOWNLOAD=0', source)

    def test_untrusted_download_is_rejected_before_any_file_is_installed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / 'node_modules/electron'
            package.mkdir(parents=True)
            (package / 'index.js').write_text('// test pinned npm shim\n', encoding='utf-8')
            binary = root / 'bin'
            binary.mkdir()
            fake_curl = binary / 'curl'
            fake_curl.write_text(
                '#!/bin/sh\n'
                'while [ "$#" -gt 0 ]; do\n'
                '  if [ "$1" = "--output" ]; then shift; dest="$1"; fi\n'
                '  shift\n'
                'done\n'
                'printf "untrusted fake electron archive" > "$dest"\n',
                encoding='utf-8')
            fake_curl.chmod(0o755)
            outcome = subprocess.run(['bash', str(SCRIPT)], cwd=root,
                env={**os.environ, 'PATH': f'{binary}{os.pathsep}{os.environ["PATH"]}'},
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                timeout=15, check=False)
            self.assertNotEqual(outcome.returncode, 0,
                'A bad checksum must prevent installing an untrusted Electron binary')
            self.assertFalse((package / 'dist').exists())
            self.assertFalse((package / 'path.txt').exists())
            self.assertEqual((package / 'index.js').read_text(),
                '// test pinned npm shim\n')


if __name__ == '__main__':
    unittest.main()
