import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import mic_fast
import r3
import voice_install as installer


class ButtonTest(unittest.TestCase):
    def test_threshold(self):
        for duration, answer in [(999999, 'short'), (1000000, 'long')]:
            b = r3.Button()
            b.event(0, 1, 318, 1)
            self.assertEqual(b.event(duration, 1, 318, 0), answer)

    def test_held_only_once(self):
        b = r3.Button()
        b.event(10, 1, 318, 1)
        b.event(50, 1, 318, 2)
        self.assertIsNone(b.tick(1000009))
        self.assertEqual(b.tick(1000010), 'long')
        self.assertIsNone(b.tick(3000000))
        self.assertIsNone(b.event(3000010, 1, 318, 0))

    def test_dropped(self):
        b = r3.Button()
        b.event(0, 1, 318, 1)
        b.event(1, 0, 3, 0)
        b.event(2, 1, 318, 1)
        b.event(3, 0, 0, 0)
        self.assertIsNone(b.tick(2000000))

    def test_native_precedence(self):
        m = dict(pid=1, blocked=False, bindings=dict(r3=dict(kind='key', code=318)))
        self.assertTrue(r3.allowed(m))
        for change in [dict(node='/dev/input/event4'), dict(blocked=True),
                       dict(legacy=True), dict(bindings={}), dict(pid=None)]:
            self.assertFalse(r3.allowed(dict(m, **change)))

    def test_hotplug(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for number in [7, 8]:
                folder = root/f'event{number}'/'device'
                (folder/'id').mkdir(parents=True)
                for key, value in [('name','Xbox'),('id/vendor','045e'),('id/product','0b13')]:
                    (folder/key).write_text(value)
                self.assertEqual(r3.xbox(root), '/dev/input/event7' if number == 7 else None)


class VoiceTest(unittest.TestCase):
    def setUp(self):
        self.state = dict(listening=False, echo=False)
        self.sounds = []

        def request(**values):
            self.state.update(values)
            return self.state.copy()
        self.handle = r3.Listening(request, self.sounds.append, lambda: None).handle

    def test_cycle(self):
        for action, expected in [('long',(False,False)), ('short',(True,False)),
                                 ('long',(True,True)), ('long',(True,False)),
                                 ('long',(True,True)), ('short',(False,False)),
                                 ('short',(True,False)), ('disconnect',(False,False))]:
            self.handle(action)
            self.assertEqual(tuple(self.state.values()), expected)
        self.assertEqual(self.sounds, [True, False, True])

    def test_external(self):
        self.state.update(listening=True, echo=True)
        self.handle('disconnect')
        self.assertTrue(self.state['listening'])
        self.state['listening'] = False
        self.handle('sync')
        self.assertFalse(self.state['echo'])

    def test_special_modes(self):
        for flag in ['music','self_test']:
            self.state.update({flag:True, 'listening':True})
            for action in ['long','short','sync']:
                self.handle(action)
            self.assertTrue(self.state['listening'])
            self.assertFalse(self.state['echo'])
            del self.state[flag]

    def test_preference(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'voice-echo.json'
            p.write_text('{"echo":true}')
            r3.clear_setting(p)
            self.assertEqual(json.loads(p.read_text()), {'echo': False})

    def test_fast_mic(self):
        ns = {}
        exec(mic_fast.EXTRA, ns)
        ns['_hfp_sample'][0] = ('test', 1, 8.9)
        self.assertFalse(ns['_mature'](9))
        ns['_hfp_sample'][0] = ('test', 1, 9)
        self.assertTrue(ns['_mature'](9))
        self.assertFalse(ns['_mature'](12))

    def test_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def ctl(op, *args):
                return {'is-active':'active','show':'0'}.get(op)
            with patch.multiple(installer, LIB=root/'lib', UNIT=root/'microduck-r3.service',
                                BASE=Path('/opt/microduck/software/current/duck-echo').resolve(),
                                ctl=ctl, pause=lambda *_:None), patch('time.sleep'):
                installer.install(False)
                with self.assertRaises(ValueError):
                    installer.install(False)
                installer.remove()
                self.assertFalse(list(root.iterdir()))
                with patch.object(installer, 'ctl', side_effect=[None,None,'failed',None]), patch('subprocess.run'):
                    with self.assertRaises(ValueError):
                        installer.install(False)
                self.assertFalse(list(root.iterdir()))
