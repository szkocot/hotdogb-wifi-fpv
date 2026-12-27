"""Exercise the uninstaller with a fake adb only; never a physical device."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
PKG='com.hotdogb.fpv'
SERIAL='test-7t:5555'
CONFIRM=f'UNINSTALL {PKG}'
MOCK=r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
log=Path(os.environ['FAKE_ADB_LOG'])
args=sys.argv[1:]
with log.open('a') as f: f.write(json.dumps(args)+'\n')
if args[:2]!=['-s',os.environ['FAKE_ADB_SERIAL']]: sys.exit(99)
cmd=args[2:]
if cmd==['get-state']:
    print(os.environ.get('FAKE_STATE','device')); sys.exit(0)
if cmd[:2]==['shell','getprop'] and len(cmd)==3:
    count=sum(1 for line in log.read_text().splitlines() if json.loads(line)[2:]==['shell','getprop','ro.lineage.device'])
    v=os.environ.get('FAKE_CODENAME','hotdogb')
    if os.environ.get('FAKE_CHANGED') and count>=2: v='hotdog'
    if cmd[2]=='ro.lineage.device': print(v)
    else: print(os.environ.get('FAKE_PRODUCT',v))
    sys.exit(0)
if cmd==['shell','pm','list','packages','com.hotdogb.fpv']:
    if os.environ.get('FAKE_LIST_ERROR'): print('cmd: service unavailable');sys.exit(1)
    if os.environ.get('FAKE_INVALID_OUTPUT'): print('cmd: unexpected text');sys.exit(0)
    count=sum(1 for line in log.read_text().splitlines() if json.loads(line)[2:]==cmd)
    if os.environ.get('FAKE_DISAPPEARED') and count >= 2: sys.exit(0)
    marker=Path(os.environ['FAKE_ADB_REMOVED'])
    if os.environ.get('FAKE_INITIAL_PRESENT','1')=='1' and (not marker.exists() or os.environ.get('FAKE_STILL_PRESENT')):
        print('package:com.hotdogb.fpv')
    if os.environ.get('FAKE_SIMILAR'): print('package:com.hotdogb.fpv.other')
    sys.exit(0)
if cmd==['uninstall','com.hotdogb.fpv']:
    if os.environ.get('FAKE_UNINSTALL_ERROR'): print('Failure');sys.exit(1)
    Path(os.environ['FAKE_ADB_REMOVED']).touch(); print('Success'); sys.exit(0)
sys.exit(98)
'''

class Uninstall(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        folder=Path(self.tmp.name)
        self.log=folder/'adb.log';self.removed=folder/'removed'
        mock=folder/'adb';mock.write_text(MOCK);mock.chmod(0o755)
        self.env={**os.environ,'PATH':str(folder)+os.pathsep+os.environ['PATH'],'FAKE_ADB_LOG':str(self.log),'FAKE_ADB_REMOVED':str(self.removed),'FAKE_ADB_SERIAL':SERIAL}

    def run_script(self,args=None,answer='',**overrides):
        cmd=['sh',str(ROOT/'tools/uninstall.sh'),*(['--serial',SERIAL] if args is None else args)]
        return subprocess.run(cmd,input=answer,text=True,capture_output=True,env={**self.env,**overrides},timeout=10)

    def calls(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []

    def mutations(self):
        return [x for x in self.calls() if x[2:3]==['uninstall']]

    def test_requires_explicit_serial_no_adb(self):
        self.assertNotEqual(self.run_script(args=[]).returncode,0);self.assertEqual(self.calls(),[])

    def test_bad_serial_no_adb(self):
        self.assertNotEqual(self.run_script(args=['--serial','x;evil']).returncode,0);self.assertEqual(self.calls(),[])

    def test_wrong_device_refuses(self):
        res=self.run_script(answer=CONFIRM+'\n',FAKE_CODENAME='hotdog')
        self.assertNotEqual(res.returncode,0);self.assertIn('hotdogb',res.stderr);self.assertEqual(self.mutations(),[])

    def test_disconnected_device_refuses(self):
        self.assertNotEqual(self.run_script(answer=CONFIRM+'\n',FAKE_STATE='offline').returncode,0);self.assertEqual(self.mutations(),[])

    def test_absent_exact_app_does_not_remove_similarly_named_app(self):
        res=self.run_script(answer=CONFIRM+'\n',FAKE_INITIAL_PRESENT='0',FAKE_SIMILAR='1')
        self.assertEqual(res.returncode,0,res.stderr);self.assertEqual(self.mutations(),[]);self.assertIn('not installed',res.stdout)

    def test_cancelled_no_mutation(self):
        res=self.run_script(answer='no\n')
        self.assertNotEqual(res.returncode,0);self.assertEqual(self.mutations(),[]);self.assertIn('data',res.stdout.lower())

    def test_eof_no_mutation(self):
        self.assertNotEqual(self.run_script().returncode,0);self.assertEqual(self.mutations(),[])

    def test_exact_package_only_after_confirm_and_recheck(self):
        res=self.run_script(answer=CONFIRM+'\n',FAKE_SIMILAR='1')
        self.assertEqual(res.returncode,0,res.stderr)
        self.assertEqual(self.mutations(),[['-s',SERIAL,'uninstall',PKG]])
        self.assertTrue(self.removed.exists());self.assertIn('Uninstalled',res.stdout)
        self.assertGreaterEqual(sum(c[2:]==['get-state'] for c in self.calls()),2)
        self.assertEqual(self.calls()[-1][2:],['shell','pm','list','packages',PKG])

    def test_changed_device_after_confirmation_refuses(self):
        self.assertNotEqual(self.run_script(answer=CONFIRM+'\n',FAKE_CHANGED='1').returncode,0);self.assertEqual(self.mutations(),[])

    def test_error_listing_packages_refuses(self):
        self.assertNotEqual(self.run_script(answer=CONFIRM+'\n',FAKE_LIST_ERROR='1').returncode,0);self.assertEqual(self.mutations(),[])

    def test_unexpected_package_output_refuses(self):
        self.assertNotEqual(self.run_script(answer=CONFIRM+'\n',FAKE_INVALID_OUTPUT='1').returncode,0);self.assertEqual(self.mutations(),[])

    def test_package_disappeared_before_mutation(self):
        res=self.run_script(answer=CONFIRM+'\n',FAKE_DISAPPEARED='1')
        self.assertEqual(res.returncode,0,res.stderr);self.assertEqual(self.mutations(),[])

    def test_product_codename_fallback_when_lineage_prop_absent(self):
        res=self.run_script(answer=CONFIRM+'\n',FAKE_CODENAME='',FAKE_PRODUCT='hotdogb')
        self.assertEqual(res.returncode,0,res.stderr);self.assertEqual(self.mutations(),[['-s',SERIAL,'uninstall',PKG]])

    def test_failed_uninstall_not_success(self):
        res=self.run_script(answer=CONFIRM+'\n',FAKE_UNINSTALL_ERROR='1')
        self.assertNotEqual(res.returncode,0);self.assertNotIn('Uninstalled',res.stdout)

    def test_package_still_present_not_success(self):
        res=self.run_script(answer=CONFIRM+'\n',FAKE_STILL_PRESENT='1')
        self.assertNotEqual(res.returncode,0);self.assertNotIn('Uninstalled',res.stdout);self.assertNotIn('Success',res.stdout)

if __name__=='__main__': unittest.main(verbosity=2)
