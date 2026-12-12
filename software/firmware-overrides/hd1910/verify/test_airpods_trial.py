"""Offline only. Replace the remote filesystem and systemctl, never launch BlueALSA."""
import os, sys, tempfile, unittest, subprocess
from pathlib import Path
from unittest.mock import patch
import airpods

class Trial(unittest.TestCase):
    def test_install_and_rollback(self):
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/'upload'
            f.write_bytes(b'offline fixture')
            import hashlib
            digest=hashlib.sha256(f.read_bytes()).hexdigest()
            ns={}
            with patch.object(sys,'argv',['','trial',digest,str(f)]):
                exec(airpods.REMOTE.split('try:\n    main()')[0].replace("Path('/","Path('"+td+"/").replace('st_uid==0','st_uid==os.getuid()'),ns)
            def cmd(*args):
                return 'install ok installed 4.3.1-3' if args[0]=='dpkg-query' else 'test status=203/EXEC'
            def running():
                return [str(ns['binary']) if ns['drop'].exists() else '/usr/bin/bluealsa','-S','-p','hfp-ag']
            ns.update(running=running,cmd=cmd,warn=print,noexec=lambda path:str(path)=='/run',verify_process=lambda:None,reload_audio=lambda:None)
            with patch('platform.freedesktop_os_release',create=True,return_value={'VERSION_CODENAME':'trixie'}),patch('platform.machine',return_value='aarch64'):
                ns['main']()
                self.assertTrue(ns['drop'].exists())
                ns['main']()
                ns['drop'].unlink() # reboot
                ns['main']()
                ns['undo']()
                def fail():
                    if ns['drop'].exists():raise subprocess.CalledProcessError(1,'restart','test fail')
                ns['reload_audio']=fail
                with self.assertRaises(subprocess.CalledProcessError):
                    ns['main']()
                self.assertFalse(ns['drop'].exists() or ns['binary'].exists())
