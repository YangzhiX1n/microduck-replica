"""Exercise generated installer in a temporary directory without SSH or hardware."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import start_trial


class Installer(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.restarts=0
        self.loaded=True

    def run_action(self, action, fail=False):
        prefix=start_trial.install.split('\ntry:\n    main(ACTION)')[0]
        prefix=prefix.replace('ACTION='+repr(start_trial.action)+'\n','ACTION='+repr(action)+'\n',1)
        prefix=prefix.replace("Path('/","Path('"+str(self.root)+"/")
        ns={'__name__':'offline'}
        exec(prefix, ns)
        def current():
            if ns['perm_conf'].exists() or ns['temp_conf'].exists():
                return ns['expected'][:2]+[ns['local']]+ns['expected'][3:]
            return ns['expected']
        def restart():
            self.restarts+=1
        def check_model(**opts):
            if not self.loaded:
                raise ValueError('skill missing')
        ns.update(configure_pair=lambda add:None,args=current, restart=restart,preflight=check_model,
                  system=lambda *a:'enabled' if 'is-enabled' in a else 'active',
                  rpc=lambda method:{'native':dict(torque_enabled=False,torque_state_confirmed=False)})
        with patch.object(Path,'is_socket',return_value=not fail), patch('time.sleep'), contextlib.redirect_stdout(io.StringIO()):
            ns['main'](action)
        return ns

    def test_install_repeat_remove(self):
        n=self.run_action('persist')
        self.assertEqual(n['permanent'].read_text(),start_trial.bridge)
        self.assertIn(str(n['permanent']),n['perm_conf'].read_text())
        self.run_action('persist')
        self.assertEqual(self.restarts,1)
        self.run_action('remove')
        self.assertFalse(n['perm_conf'].exists() or n['permanent'].exists())

    def test_failure_reverts(self):
        with self.assertRaisesRegex(ValueError,'手柄服务未就绪'):
            self.run_action('persist',fail=True)
        self.assertFalse(any(p.is_file() for p in self.root.rglob('*')))
        self.assertEqual(self.restarts,2)

    def test_missing_skill(self):
        self.loaded=False
        with self.assertRaisesRegex(ValueError,'skill missing'):
            self.run_action('persist')
        self.assertEqual(self.restarts,0)

    def test_no_mixing(self):
        self.run_action('trial')
        with self.assertRaisesRegex(ValueError,'已有临时版'):
            self.run_action('persist')
        self.run_action('undo')
        self.run_action('persist')
        with self.assertRaisesRegex(ValueError,'已有常驻版'):
            self.run_action('trial')

    def test_squat_upgrade_revert(self):
        path=self.run_action('persist')['permanent']
        old=path.read_bytes()
        self.run_action('squat')
        self.assertEqual(path.read_text(),start_trial.squat_bridge)
        self.run_action('persist')
        self.assertEqual(path.read_bytes(),old)
