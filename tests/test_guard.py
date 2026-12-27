"""The offline fork must refuse device commands before invoking adb or su."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import target

class Guard(unittest.TestCase):
    def test_status_is_explicitly_offline(self):
        p = subprocess.run(['sh', str(ROOT/'tools/fpv'), 'status'], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        status = json.loads(p.stdout)
        self.assertEqual(status['device'], 'hotdogb')
        self.assertFalse(status['live_enabled'])
        self.assertEqual(status['lineage_version'], '24.0')

    def test_all_live_entry_points_refuse_early(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp); sentinel=path/'invoked'; env={**os.environ,'PATH':str(path)+os.pathsep+os.environ['PATH']}
            # Detect ADB/su attempts without ever running them.
            for command in ('adb','su','fastboot','insmod','iw','ip','svc','mount','settings','sudo'):
                mock=path/command; mock.write_text(f'#!/bin/sh\ntouch "{sentinel}"\nexit 99\n'); mock.chmod(0o755)
            invocations=[['sh',str(ROOT/'tools/fpv'),action] for action in ('start','setup','stop','wifi','rec','view','ch','test','dvr','shot','log')]
            invocations += [['sh',str(ROOT/script)] for script in ('tools/rsh','tools/setup.sh','tools/mon.sh','tools/relink.sh','tools/fpvbg.sh','tools/fpvstart.sh','tools/wifi.sh','tools/ui.sh','tools/st.sh','extras/wifi-fix/wifi_fix.sh','kmod/setup.sh','kmod/build.sh','kmod/env.sh','kmod/wcss/build-tools.sh')]
            for cmd in invocations:
                with self.subTest(cmd=cmd):
                    p=subprocess.run(cmd,env=env,capture_output=True,text=True,timeout=5)
                    self.assertEqual(p.returncode,78,p.stderr)
                    self.assertIn('BLOCKED',p.stderr)
                    self.assertFalse(sentinel.exists())

    def test_hash_and_size_mismatches_refused(self):
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'somefile'; path.write_bytes(b'yes')
            good={'size':3,'sha256':hashlib.sha256(b'yes').hexdigest()}
            self.assertEqual(target.checked_file(path,good),b'yes')
            path.write_bytes(b'no!')
            with self.assertRaisesRegex(ValueError,'SHA-256'): target.checked_file(path,good)
            path.write_bytes(b'no')
            with self.assertRaisesRegex(ValueError,'size'): target.checked_file(path,good)

    def test_manifest_wrong_revision_rejected(self):
        import hashlib
        blob=b'<manifest><project name="LineageOS/kernel" revision="wrong" /></manifest>'
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'manifest.xml'; path.write_bytes(blob)
            profile={'manifest':{'size':len(blob),'sha256':hashlib.sha256(blob).hexdigest()},'sources':{'LineageOS/kernel':'right'}}
            with self.assertRaisesRegex(ValueError,'source mismatch'): target.verify_manifest(path,profile)

    def test_cannot_enable_live_by_profile_edits(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            profile=target.load_profile(); profile['live_enabled']=True
            path=Path(tmp)/'profile.json'; path.write_text(json.dumps(profile))
            with patch.object(target,'PROFILE',path), self.assertRaisesRegex(ValueError,'live access remains blocked'):
                target.load_profile()

if __name__ == '__main__': unittest.main(verbosity=2)
