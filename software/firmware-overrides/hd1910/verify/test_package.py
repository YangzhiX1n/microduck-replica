import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import airpods
import build_stand
import voice_install as vi


class Packages(unittest.TestCase):
    def test_source_patch(self):
        src = vi.HERE/'bluealsa-4.3.1-airpods.patch'
        self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(), airpods.PATCH)
        self.assertEqual(airpods.SHA, vi.BT_HASH)

    def test_stand(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            weights = root/'policy.onnx'
            weights.write_bytes(b'test model')
            (root/'manifest.json').write_text(json.dumps(dict(
                robot=dict(servos='hd1910'), obs_len=61, action_len=14)))
            ranges = [[0,0]]*2 + [[-.005,.005],[-.05,.05],[-.05,.05]]
            contract = dict(commands=dict(body_pose=dict(ranges=ranges)))
            (root/'deployment-contract.json').write_text(json.dumps(contract))
            runtime = json.loads(build_stand.RUNTIME.read_bytes())
            self.assertEqual(runtime['commands']['body_pose'][2:5],
                             [[-.01,.01],[-.16,.16],[-.143,.143]])
            self.assertEqual(len(runtime['commands']['head_pose']), 4)
            target = root/'output.zip'
            with self.assertRaises(ValueError):
                build_stand.build(root, target)
            runtime['model_sha256'] = vi.digest(weights)
            path = root/'deployment-runtime.json'
            path.write_text(json.dumps(runtime))
            with patch.object(build_stand,'RUNTIME',path):
                build_stand.build(root, target)
            with zipfile.ZipFile(target) as z:
                self.assertEqual(z.read('policy.onnx'), weights.read_bytes())
                self.assertEqual(json.loads(z.read(path.name)), runtime)

    def test_full_plan(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bt, mic = root/'bt', root/'mic'
            bt.write_bytes(b'bluealsa')
            mic.write_bytes(b'fast')
            def fake_hash(p):
                return vi.MIC_HASH if p == mic else vi.BT_HASH
            with patch.multiple(vi, BINARY=bt, FAST=mic, digest=fake_hash,
                                ctl=lambda *args:'99', ETC=Path('/run/systemd/system'),
                                BT=Path('/run/systemd/system/bt'), MIC=Path('/run/systemd/system/mic')):
                original = Path.read_bytes
                def trial(p):
                    if p == vi.BT:
                        return f'[Service]\nExecStart=\nExecStart={bt} -S -p hfp-ag\n'.encode()
                    if p == vi.MIC:
                        return f'[Service]\nBindReadOnlyPaths={mic}:{vi.BASE}/continuous_audio.py\n'.encode()
                    return original(p)
                with patch.object(Path,'read_bytes',trial):
                    plan = vi.plan(True)
                self.assertIn(b'continuous_audio.py', plan[vi.MIC])
                self.assertNotIn(b'pad_mapping.py', plan[vi.MIC])
                self.assertNotIn(b'ExecStartPre', plan[vi.MIC])
