"""Prerelease tags can identify a DEV APK, never a stable release."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ci'))
from release_version import parse_tag

class ReleaseVersion(unittest.TestCase):
    def test_first_dev_tag(self):
        self.assertEqual(parse_tag('v0.1.0-dev.1'), ('0.1.0-dev.1', 1000001))
    def test_version_codes_sort_with_tags(self):
        vals=[parse_tag(x)[1] for x in ('v0.1.0-dev.1','v0.1.0-dev.2','v0.1.1-dev.1','v1.0.0-dev.1')]
        self.assertEqual(vals,sorted(set(vals)))
    def test_stable_and_malformed_rejected(self):
        for name in ('v0.1.0','0.1.0-dev.1','v01.1.0-dev.1','v0.1.0-dev.0','v0.100.0-dev.1','v21.0.0-dev.1','v0.1.0-dev.10000','v0.1.0-dev.1\nX=Y'):
            with self.subTest(name=name), self.assertRaises(ValueError): parse_tag(name)

if __name__=='__main__': unittest.main(verbosity=2)
