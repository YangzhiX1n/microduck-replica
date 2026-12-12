"""Fallback only when a live padd has bindings but no device. No input grab."""
import json
import os
from pathlib import Path
import select
import socket
import struct
import sys
import tempfile
import time

EVENT = struct.Struct('@llHHi')
PREFERENCE = Path('/var/lib/microduck-studio/voice-echo.json')


def voice(**changes):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(3)
        client.connect('/run/duck-echo/control.sock')
        request = dict(method='set' if changes else 'status', **changes)
        client.sendall((json.dumps(request)+'\n').encode())
        with client.makefile('rb') as fp:
            result = json.loads(fp.readline(65536))
    if not result.get('ok'):
        raise RuntimeError(result.get('error'))
    return result['status']


def clear_setting(path=PREFERENCE):
    try:
        if json.loads(path.read_bytes()).get('echo') is False:
            return
    except (FileNotFoundError, ValueError):
        pass
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(b'{"echo":false}\n')
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def cue(enabled):
    from voice_commands import RobotClient
    RobotClient().call('robot.sound', {'tag': 'chirp' if enabled else 'coo'})


def allowed(state):
    return (bool(state.get('pid')) and not state.get('blocked', True)
            and not state.get('legacy') and not state.get('node')
            and state.get('bindings', {}).get('r3') == {'kind': 'key', 'code': 318})


def xbox(root=Path('/sys/class/input')):
    found = []
    for entry in root.glob('event*'):
        try:
            device = entry/'device'
            if ('xbox' in (device/'name').read_text().lower()
                    and (device/'id/vendor').read_text().strip().lower() == '045e'
                    and (device/'id/product').read_text().strip().lower() == '0b13'):
                found.append('/dev/input/'+entry.name)
        except OSError:
            continue
    return found[0] if len(found) == 1 else None


class Button:
    def __init__(self):
        self.down = None
        self.resync = False

    def event(self, stamp, kind, key, value):
        if kind == 0 and key == 3:  # SYN_DROPPED
            self.down = None
            self.resync = True
        if self.resync:
            if kind == 0 and key == 0:
                self.resync = False
            return
        if (kind, key) != (1, 318):
            return
        if value == 1 and self.down is None:
            self.down = stamp
        elif value == 0 and self.down is not None:
            elapsed = stamp - self.down
            self.down = None
            if elapsed >= 0:
                return 'long' if elapsed >= 1_000_000 else 'short'

    def tick(self, stamp):
        if self.down is not None and stamp - self.down >= 1_000_000:
            self.down = None
            return 'long'


class Listening:
    def __init__(self, rpc=voice, sound=cue, save=clear_setting):
        self.rpc, self.sound, self.save = rpc, sound, save
        self.owned = False

    def handle(self, action):
        state = self.rpc()
        if state.get('self_test') or state.get('music'):
            self.owned = False
            return
        if not state['listening']:
            self.owned = False
        if action == 'short' or (action == 'disconnect' and self.owned):
            result = self.rpc(listening=not state['listening'], echo=False)
            self.owned = result['listening']
            self.save()
            print('R3 监听', self.owned, '复读', result['echo'])
        elif not state['listening'] and state['echo']:
            self.rpc(echo=False)
            self.save()
        elif action == 'long' and state['listening']:
            target = not state['echo']
            result = self.rpc(echo=target)
            if not result['listening'] or result['echo'] != target:
                self.rpc(echo=False)
                return
            self.save()
            print('R3 复读', target)
            try:
                self.sound(target)
            except Exception as exc:
                print('提示音失败', str(exc)[:120])


def run(mapping):
    session = Listening()
    sync = 0
    fd = None
    while True:
        try:
            if time.monotonic() >= sync:
                session.handle('sync')
                sync = time.monotonic()+0.8
            if not allowed(mapping.read()) or fd is None:
                if fd is not None:
                    os.close(fd)
                    fd = None
                    session.handle('disconnect')
                node = xbox() if allowed(mapping.read()) else None
                if not node:
                    time.sleep(0.5)
                    continue
                fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
                button = Button()
                print('Xbox connected', node)
            if select.select([fd], [], [], 0.02 if button.down is not None else 0.25)[0]:
                data = os.read(fd, EVENT.size*64)
                if not data:
                    raise OSError('Xbox disconnected')
                for sec, usec, kind, key, value in EVENT.iter_unpack(data):
                    action = button.event(sec*1_000_000+usec, kind, key, value)
                    if action and allowed(mapping.read()):
                        session.handle(action)
            # Linux evdev default timestamps use CLOCK_REALTIME.
            if button.tick(time.time_ns()//1000) and allowed(mapping.read()):
                session.handle('long')
        except Exception as exc:
            if fd is not None:
                os.close(fd)
                fd = None
            print('R3 retry', str(exc)[:120])
            try:
                session.handle('disconnect')
            except Exception as error:
                print('无法确认监听已关闭', str(error)[:100])
            time.sleep(1)


if __name__ == '__main__':
    sys.path.insert(0, '/opt/microduck/software/current/duck-echo')
    from pad_mapping import PAD_MAPPING
    clear_setting()
    run(PAD_MAPPING)
