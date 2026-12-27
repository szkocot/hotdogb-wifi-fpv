#!/usr/bin/env python3
"""Synthetic PAL/NTSC file tests. No RF, no ADB, no physical device."""
from pathlib import Path
import struct
import os
import socket
import time
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / 'rx/out/fpvrx_host'
SIM = ROOT / 'rx/out/simbeats'


class OfflineReceiver(unittest.TestCase):
    def run_rx(self, *args):
        return subprocess.run([str(BIN), *map(str,args)], text=True, capture_output=True, timeout=120)

    def test_requires_file(self):
        result = self.run_rx()
        self.assertEqual(result.returncode, 78)
        self.assertIn('live RF disabled', result.stderr)

    def test_no_live_tune(self):
        result = self.run_rx('--freq', 5740)
        self.assertEqual(result.returncode, 78)

    def test_missing_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertNotEqual(self.run_rx('--file',Path(tmp)/'missing.beats').returncode,0)

    @unittest.skipUnless(os.environ.get('FPV_TEST_LOOPBACK') == '1', 'optional localhost socket test')
    def test_loopback_only_viewer_protocol(self):
        with tempfile.TemporaryDirectory() as tmp:
            sample=Path(tmp)/'bars.beats'
            gen=subprocess.run([str(SIM),str(sample),'0.3','--ntsc'],capture_output=True,timeout=120)
            self.assertEqual(gen.returncode,0,gen.stderr)
            with socket.socket() as reserve:
                reserve.bind(('127.0.0.1',0)); port=reserve.getsockname()[1]
            proc=subprocess.Popen([str(BIN),'--file',str(sample),'--loop','--quiet','--serve',str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                deadline=time.monotonic()+10
                conn=None
                while time.monotonic()<deadline:
                    try: conn=socket.create_connection(('127.0.0.1',port),timeout=2);break
                    except OSError: time.sleep(.05)
                self.assertIsNotNone(conn,'loopback frame socket did not start')
                with conn:
                    data=conn.recv(16)
                    self.assertIn(data[:4],(b'FPV1',b'FPV2',b'FPVS'))
                # lsof reports the actual listen address on the live host process.
                if subprocess.run(['which','lsof'],capture_output=True).returncode==0:
                    listing=subprocess.check_output(['lsof','-nP','-a','-p',str(proc.pid),'-iTCP','-sTCP:LISTEN'],text=True)
                    self.assertIn(f'127.0.0.1:{port}',listing)
                    self.assertNotIn(f'*:{port}',listing)
            finally:
                proc.terminate()
                try: proc.wait(timeout=5)
                except subprocess.TimeoutExpired: proc.kill();proc.wait()

    def test_ntsc_pal_offline(self):
        for standard, height in [('ntsc',484),('pal',576)]:
            with self.subTest(standard=standard), tempfile.TemporaryDirectory() as tmp:
                sample=Path(tmp)/'bars.beats'; frames=Path(tmp)/'frames.rgba'
                # 0.65 s = 416 MB of synthetic I/Q; removed on completion.
                gen=subprocess.run([str(SIM),str(sample),'0.65',f'--{standard}','--offset','-5e6','--snr','25'],capture_output=True,text=True,timeout=120)
                self.assertEqual(gen.returncode,0,gen.stderr)
                result=self.run_rx('--file',sample,'--fast','--serve','0','--frames',frames,'8')
                self.assertEqual(result.returncode,0,result.stderr)
                data=frames.read_bytes(); count=0; pos=0
                while pos<len(data):
                    self.assertGreaterEqual(len(data)-pos,16)
                    magic,w,h,seq=struct.unpack_from('<4sIII',data,pos); pos+=16
                    self.assertEqual(magic,b'FPV1'); self.assertEqual(w,720); self.assertEqual(h,height)
                    end=pos+w*h*4; self.assertLessEqual(end,len(data))
                    # Confirm actual varied picture values, not just frame headers.
                    row=data[pos+(h//2)*w*4:pos+(h//2+1)*w*4]
                    self.assertGreater(max(row[0::4])-min(row[0::4]),20)
                    pos=end; count+=1
                self.assertGreaterEqual(count,1,result.stderr)
                print(f'{standard.upper()}: {count} decoded {720}x{height} frame(s)')


if __name__ == '__main__': unittest.main(verbosity=2)
