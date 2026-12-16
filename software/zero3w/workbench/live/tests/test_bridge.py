"""Offline checks for Studio 2026.12.9. Run python3.13 -IB live/tests/test_bridge.py."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import Headers, Response  # Use the workbench's local websockets dependency.
import bridge
from websockets.exceptions import InvalidStatus


ORIGIN = 'http://127.0.0.1:8000'
HEALTH = dict(ok=True, version='0.1.0-dev', suite_version='2026.12.9')
COOKIE = 'studio_session=' + 'X' * 43
META = dict(api_version=1, kind='microduck', release='0.23.2')


def state(**changes):
    return dict(t='state', present=True, robotd_ok=True, robotd_age_ms=200,
                posture='holding', phase='control', mode='motion') | changes


def socket_with(*messages):
    sock = MagicMock(send=AsyncMock(), close=AsyncMock(), recv=AsyncMock())
    sock.__aiter__.return_value = [bridge.encode(m) for m in messages]
    return sock


class Projection(unittest.TestCase):
    def test_allowlist(self):
        expected = state(build='replica-imu-verify-control.69',
                         battery=dict(pct=84, volts=7.8), servos=dict(online=14, total=15),
                         loop=dict(hz=99.5, target=100), imu=dict(status='unverified'),
                         estop=dict(state='ready'))
        data = dict(expected, net={'ssid': 'private'}, auth={'csrf': 'secret'}, joints=[0] * 15,
                    log=['private'], model='private', guard={'debug': True})
        for key in ('battery', 'servos', 'loop', 'imu', 'estop'):
            data[key] = dict(expected[key], diagnostic='private')
        self.assertEqual(bridge.project(data), expected)
        for other in (None, [], {}, state(t='log'), state(t='hello'), state(robotd_ok=1)):
            self.assertIsNone(bridge.project(other))

    def test_bad_fields_are_unknown(self):
        view = bridge.project(state(present=1, robotd_age_ms=True, build='file/path',
                                    posture='private', phase=['control'], mode='other',
                                    battery=dict(pct=101, volts=float('nan')),
                                    servos=dict(online=True, total=16), imu='ok', estop=None,
                                    loop=dict(hz=float('inf'), target=-1)))
        self.assertFalse(view['present'])
        for key in ('robotd_age_ms', 'build', 'posture', 'phase', 'mode'):
            self.assertIsNone(view[key])
        for key in ('battery', 'servos', 'loop', 'imu', 'estop'):
            self.assertTrue(all(v is None for v in view[key].values()))

    def test_studio_statuses(self):
        phases = ('control ready moving holding read_error power_pending stop_unconfirmed '
                  'configuring_bus waiting_for_bus configuration_error')
        for phase in phases.split():
            self.assertEqual(bridge.project(state(phase=phase))['phase'], phase)
        for key, field, values in [('estop', 'state', 'ready confirmed pending unavailable'),
                                   ('imu', 'status', 'ok missing frozen unverified')]:
            for value in values.split():
                item = {field: value}
                self.assertEqual(bridge.project(state(**{key: item}))[key], item)

    def test_studio_origins(self):
        self.assertEqual(bridge.target('https://Duck.local:8000/'), 'https://duck.local:8000')
        for host in ('10.42.0.1', '192.168.1.2', '172.31.255.254', '127.0.0.1'):
            url = f'http://{host}:8000'
            self.assertEqual(bridge.target(url), url)
        for url in ('', 'ws://duck.local:8000', 'http://duck.local', 'http://duck.local:0',
                    'http://127.0.0.1:65536', 'https://u:p@duck.local:8000',
                    'http://example.com:8000', 'http://172.32.0.1:8000', 'http://0.0.0.0:8000',
                    'http://169.254.1.1:80', 'http://[::1]:8000', ORIGIN + '/api/session',
                    ORIGIN + '?token=x', ORIGIN + '#fragment'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                bridge.target(url)


class Freshness(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.local = socket_with({'op': 'camera'})
        self.studio = Mock(camera=AsyncMock(return_value=bridge.READY_CAMERA))
        self.viewer = bridge.Viewer(self.local, self.studio)
        self.clock = self.enterContext(patch.object(bridge, 'time')).monotonic
        self.clock.return_value = 100

    async def test_ttl_includes_studio_age(self):
        await self.viewer.state_stream(socket_with({'t': 'log'}, state(robotd_age_ms=1499)))
        self.local.send.assert_awaited_once()
        self.assertAlmostEqual(self.viewer.fresh_until, 100.001)
        self.clock.return_value = 100.002
        await self.viewer.controls()
        self.studio.camera.assert_not_awaited()
        self.assertFalse(self.viewer.video_grant)

    async def test_servo_override_and_lost_state_revoke_video(self):
        for changes in [dict(posture='servo_session', robotd_age_ms=0), dict(present=None),
                        dict(present=False), dict(robotd_ok=False),
                        *(dict(robotd_age_ms=v) for v in (1500, None, -1, 1.5, True))]:
            with self.subTest(changes=changes):
                self.viewer.media = socket_with()
                self.viewer.video_grant = self.viewer.fresh_until = 105
                await self.viewer.state_stream(socket_with(state(**changes)))
                self.viewer.media.close.assert_awaited_once_with(1000)
                self.assertEqual((self.viewer.video_grant, self.viewer.fresh_until), (0, 0))

    async def test_camera_requires_fresh_state_and_real_source(self):
        await self.viewer.state_stream(socket_with(state()))
        for change in [dict(source='test'), dict(power='absent'), dict(service_state='offline'), {}]:
            self.studio.camera.return_value = bridge.READY_CAMERA | change
            await self.viewer.controls()
            self.assertEqual(self.viewer.video_grant, 0 if change else 105)
        self.viewer.active = True
        self.clock.return_value = 102  # The camera grant outlives the last valid state.
        media = socket_with()
        await self.viewer.video(media)
        media.close.assert_awaited_once_with(4403)
        self.studio.open.assert_not_called()

    async def test_controls_reject_extra_fields(self):
        self.viewer.local = socket_with({'op': 'camera', 'cmd': 'unexpected'})
        with self.assertRaisesRegex(bridge.Failure, 'protocol'):
            await self.viewer.controls()
        self.studio.camera.assert_not_awaited()


class Signaling(unittest.TestCase):
    def setUp(self):
        self.rules = bridge.Signals()

    def receive(self, **message):
        return self.rules.validate(bridge.encode(message), False)

    def send(self, **message):
        return self.rules.validate(bridge.encode(message), True)

    def test_source_selection(self):
        for override in [dict(source='test'), dict(simulated=True), dict(simulated='1'),
                         dict(test=True), dict(kind='other'), dict(api_version='?')]:
            with self.subTest(meta=override):
                self.receive(type='list', producers=[dict(id='p', meta=META | override)])
                with self.assertRaisesRegex(bridge.Failure, 'signal'):
                    self.send(type='startSession', peerId='p')
        self.receive(type='list', producers=[dict(id=i, meta=META) for i in ('p', 'q')])
        with self.assertRaisesRegex(bridge.Failure, 'signal'):
            self.send(type='startSession', peerId='p')

    def test_session_and_directions(self):
        self.assertEqual(self.receive(type='welcome', debug=True), {'type': 'welcome'})
        self.send(type='list')
        data = self.receive(type='list', producers=[dict(id='p', meta=dict(META, private=True))])
        self.assertEqual(data['producers'], [dict(id='p', meta=META)])
        self.send(type='startSession', peerId='p')
        self.receive(type='sessionStarted', sessionId='s')
        offer = dict(type='offer', sdp='v=0')
        answer = dict(type='answer', sdp='v=0')
        peer = dict(type='peer', sessionId='s')
        self.receive(**peer, sdp=offer)
        self.send(**peer, sdp=answer)
        ice = dict(candidate='candidate', sdpMLineIndex=0)
        self.assertEqual(self.send(**peer, ice=dict(ice, private=True)), dict(peer, ice=ice))
        for msg in [dict(type='list', cmd='x'), dict(type='startSession', peerId='p'),
                    dict(peer, sessionId='other', ice=ice), dict(peer, sdp=offer),
                    dict(peer, ice=ice, method='x'), dict(peer, sdp=answer, ice=ice),
                    dict(peer, ice=dict(ice, sdpMLineIndex=True)), dict(method='x')]:
            with self.subTest(msg=msg), self.assertRaisesRegex(bridge.Failure, 'signal'):
                self.send(**msg)
        self.send(type='endSession', sessionId='s')
        with self.assertRaisesRegex(bridge.Failure, 'signal'):
            self.send(**peer, ice=ice)

    def test_protocol_limits(self):
        for raw in (b'{}', '[]', 'invalid', ' ' * bridge.MEDIA_LIMIT + '{}'):
            with self.assertRaisesRegex(bridge.Failure, 'protocol'):
                self.rules.validate(raw, True)


class Session(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.studio = bridge.Studio(ORIGIN)
        self.local = socket_with()
        self.local.recv.return_value = '{"password":"fixture"}'
        self.conn = self.enterContext(patch('http.client.HTTPConnection')).return_value

    def replies(self, *rows):
        replies = []
        for status, body, *cookies in rows:
            response = Mock(status=status)
            response.read.return_value = bridge.encode(body).encode()
            response.getheader.return_value = cookies[0] if cookies else ''
            replies.append(response)
        self.conn.getresponse.side_effect = replies

    async def test_login_camera_and_logout(self):
        self.replies((200, HEALTH), (401, dict(has_password=True)),
                     (200, dict(ok=True), COOKIE + '; HttpOnly; Path=/'),
                     (200, dict(ok=True, csrf='csrf-token')),
                     (200, dict(ok=True, data=dict(bridge.READY_CAMERA, private='hidden'))),
                     (200, dict(ok=True)))
        self.assertEqual(await self.studio.authenticate(self.local), '2026.12.9')
        self.local.send.assert_awaited_once()
        self.assertEqual(json.loads(self.local.send.await_args.args[0]),
                         dict(t='login', encrypted=False, loopback=True))
        self.assertEqual(await self.studio.camera(), bridge.READY_CAMERA)
        await self.studio.logout()
        requests = [c.args for c in self.conn.request.call_args_list]
        self.assertEqual([r[:2] for r in requests], [
            ('GET', '/healthz'), ('GET', '/api/session'), ('POST', '/api/login'),
            ('GET', '/api/session'), ('GET', '/api/camera'), ('POST', '/api/logout')])
        self.assertEqual(json.loads(requests[2][2]), dict(password='fixture', remember=False))
        for i, (_, _, _, headers) in enumerate(requests):
            self.assertEqual(headers['Origin'], ORIGIN)
            self.assertEqual(headers.get('Cookie'), COOKIE if i >= 3 else None)
            self.assertEqual(headers.get('X-CSRF'), 'csrf-token' if i == 5 else None)
        self.assertIsNone(self.studio.cookie)
        self.assertIsNone(self.studio.csrf)

    async def test_no_password_or_release_manifest(self):
        self.replies((200, dict(HEALTH, suite_version=None)), (200, dict(ok=True)))
        self.assertIsNone(await self.studio.authenticate(self.local))
        await self.studio.logout()
        self.local.recv.assert_not_awaited()
        self.assertEqual(self.conn.request.call_count, 2)

    async def test_invalid_login(self):
        for status, body, cookie, reason in [(401, dict(ok=False), '', 'login'),
                                              (200, dict(ok=True), 'studio_session=x', 'session')]:
            self.replies((200, HEALTH), (401, dict(has_password=True)), (status, body, cookie))
            with self.assertRaisesRegex(bridge.Failure, reason):
                await self.studio.authenticate(self.local)
            self.assertIsNone(self.studio.cookie)

    async def test_reject_redirects_and_non_studio_health(self):
        for row in [(302, HEALTH), (401, HEALTH), (200, dict(ok=True)), (200, dict(HEALTH, ok=1))]:
            self.replies(row)
            with self.assertRaisesRegex(bridge.Failure, 'studio'):
                await self.studio.authenticate(self.local)
        self.assertEqual(self.conn.request.call_count, 4)
        self.local.send.assert_not_awaited()

    async def test_websocket_redirects(self):
        self.studio.cookie = COOKIE
        for path in ('/ws', '/media-ws'):
            ws = self.studio.open(path)
            self.assertEqual(ws.uri, 'ws://127.0.0.1:8000' + path)
            self.assertEqual(ws.additional_headers, {'Cookie': COOKIE})
            for location in ('/other', 'ws://other.local:8000/ws'):
                redirect = InvalidStatus(Response(307, 'Redirect', Headers(Location=location)))
                self.assertIs(ws.process_redirect(redirect), redirect)

    async def test_request_allowlist(self):
        for path, body in [('/api/camera', {}), ('/api/login', None), ('/api/control', {})]:
            with self.assertRaisesRegex(bridge.Failure, 'protocol'):
                await self.studio.request(path, body)
        self.conn.request.assert_not_called()
        with self.assertRaisesRegex(bridge.Failure, 'protocol'):
            self.studio.open('/other')


if __name__ == '__main__':
    unittest.main()
