"""Narrow Studio adapter. There is deliberately no browser-to-robot command channel."""
import asyncio
from contextlib import suppress
import http.client
from http.cookies import SimpleCookie
import ipaddress
import json
import math
import re
import ssl
import time
from urllib.parse import urlsplit

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

MEDIA_LIMIT = 256 * 1024
HEARTBEAT = '{"t":"hb","route":"/logs","visible":true,"pad_visible":false,"diagnostics_visible":false}'
READY_CAMERA = dict(power='on', source='camera', service_state='online')
STALE = 1.5


class Failure(Exception):
    """An error code that can safely cross the local browser boundary."""


def obj(value):
    return value if isinstance(value, dict) else {}


def number(value, high, *, integer=False):
    if type(value) in ((int,) if integer else (float, int)) and 0 <= value <= high and math.isfinite(value):
        return value


def word(value):
    if isinstance(value, str) and re.fullmatch(r'[a-zA-Z0-9.+_-]{1,96}', value):
        return value


def enum(value, options):
    return value if isinstance(value, str) and value in options.split() else None


def project(data):
    """Construct every output field. Do not forward log, model, network or calibration data."""
    if obj(data).get('t') != 'state' or type(data.get('robotd_ok')) is not bool:
        return None
    battery, motors, imu, loop, estop = (obj(data.get(k)) for k in ('battery', 'servos', 'imu', 'loop', 'estop'))
    return dict(
        t='state', present=data.get('present') is True, robotd_ok=data['robotd_ok'], robotd_age_ms=number(data.get('robotd_age_ms'), 86400000, integer=True),
        build=word(data.get('build')), mode=enum(data.get('mode'), 'motion commissioning'),
        phase=enum(data.get('phase'), 'control ready read_error configuring_bus waiting_for_bus holding moving configuration_error stop_unconfirmed power_pending'),
        posture=enum(data.get('posture'), 'absent unknown starting commissioning sitting limp walking policy homing holding servo_session'),
        battery=dict(pct=number(battery.get('pct'), 100), volts=number(battery.get('volts'), 30)),
        servos=dict(online=number(motors.get('online'), 15, integer=True),
                    total=number(motors.get('total'), 15, integer=True)),
        imu=dict(status=enum(imu.get('status'), 'ok missing frozen unverified')),
        loop=dict(hz=number(loop.get('hz'), 1000), target=number(loop.get('target'), 1000)),
        estop=dict(state=enum(estop.get('state'), 'ready confirmed pending unavailable')))


def camera_view(info):
    info = obj(info)
    return dict(power=enum(info.get('power'), 'off absent on'),
                source=enum(info.get('source'), 'camera test'),
                service_state=enum(info.get('service_state'), 'online offline unknown'))


def target(url):
    u = urlsplit(url)
    if (u.scheme not in ('http', 'https') or u.path not in ('', '/') or u.query or u.fragment
            or u.username is not None or not u.hostname or not u.port):
        raise ValueError('请使用 Studio 地址，含协议与端口')
    host = u.hostname
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}\.local', host):
        ip = ipaddress.IPv4Address(host)
        if not (ip.is_loopback or any(ip in ipaddress.ip_network(r) for r in
                ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))):
            raise ValueError('请使用 3W 局域网 IP、.local 主机名或回环地址')
    return f'{u.scheme}://{host}:{u.port}'


class DirectWS(connect):
    # A Studio session cookie must never follow a redirect.
    def process_redirect(self, exc):
        return exc


def decode(text, limit):
    if not isinstance(text, str) or len(text.encode()) > limit:
        raise Failure('protocol')
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        raise Failure('protocol') from None
    if not isinstance(data, dict):
        raise Failure('protocol')
    return data


def encode(msg):
    return json.dumps(msg, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


class Studio:
    """One short-lived Studio login per local browser session."""
    def __init__(self, origin, ca=None):
        self.origin = target(origin)
        self.tls = ssl.create_default_context(cafile=ca) if self.origin.startswith('https:') else None
        self.cookie = self.csrf = None

    def _request(self, path, body):
        if (path, body is not None) not in {
            ('/healthz', False), ('/api/session', False), ('/api/camera', False),
            ('/api/login', True), ('/api/logout', True)
        }:
            raise Failure('protocol')
        u = urlsplit(self.origin)
        headers = {'Origin': self.origin, 'Accept': 'application/json', 'Connection': 'close'}
        if self.cookie:
            headers['Cookie'] = self.cookie
        if path == '/api/logout':
            headers['X-CSRF'] = self.csrf
        if body is not None:
            headers['Content-Type'] = 'application/json'
        client = (http.client.HTTPSConnection(u.hostname, u.port, timeout=4, context=self.tls)
                  if self.tls else http.client.HTTPConnection(u.hostname, u.port, timeout=4))
        try:
            client.request('GET' if body is None else 'POST', path,
                           None if body is None else encode(body).encode(), headers)
            r = client.getresponse()
            raw = r.read(131073)
            if len(raw) > 131072 or r.status not in (200, 401):
                raise Failure('studio')
            return r.status, decode(raw.decode(), 131072), r.getheader('Set-Cookie', '')
        finally:
            client.close()

    async def request(self, path, body=None):
        return await asyncio.wait_for(asyncio.to_thread(self._request, path, body), 6)

    async def authenticate(self, local):
        code, health, _ = await self.request('/healthz')
        if code != 200 or health.get('ok') is not True or 'suite_version' not in health:
            raise Failure('studio')
        code, state, _ = await self.request('/api/session')
        if code == 401:
            if state.get('has_password') is not True:
                raise Failure('session')
            await local.send(encode(dict(t='login', encrypted=bool(self.tls),
                                         loopback=urlsplit(self.origin).hostname == '127.0.0.1')))
            form = decode(await asyncio.wait_for(local.recv(), 120), 2048)
            if set(form) != {'password'} or not isinstance(form['password'], str) or not form['password']:
                raise Failure('protocol')
            code, result, header = await self.request('/api/login', dict(password=form.pop('password'), remember=False))
            if code != 200 or result.get('ok') is not True:
                raise Failure('login')
            cookie = SimpleCookie(header).get('studio_session')
            if not cookie or not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', cookie.value):
                raise Failure('session')
            self.cookie = 'studio_session=' + cookie.value
            code, state, _ = await self.request('/api/session')
        if code != 200 or state.get('ok') is not True:
            raise Failure('session')
        self.csrf = word(state.get('csrf'))
        if self.cookie and not self.csrf:
            raise Failure('session')
        return word(health.get('suite_version'))

    async def logout(self):
        try:
            if self.cookie and self.csrf:
                with suppress(Exception):
                    await self.request('/api/logout', {})
        finally:
            self.cookie = self.csrf = None

    def open(self, path):
        if path not in ('/ws', '/media-ws'):
            raise Failure('protocol')
        options = dict(origin=self.origin, proxy=None, open_timeout=5, close_timeout=1,
                       max_size=MEDIA_LIMIT if path == '/media-ws' else 2**20,
                       compression=None, max_queue=8)
        if self.cookie:
            options['additional_headers'] = {'Cookie': self.cookie}
        if self.tls:
            options['ssl'] = self.tls
        return DirectWS('ws' + self.origin[4:] + path, **options)

    async def camera(self):
        code, reply, _ = await self.request('/api/camera')
        if code == 401:
            raise Failure('session')
        if reply.get('ok') is not True:
            raise Failure('camera')
        return camera_view(reply.get('data'))


def is_id(v):
    return isinstance(v, str) and 1 <= len(v) <= 256 and not any(ord(c) < 32 for c in v)


class Signals:
    """Check the media session and reconstruct downstream and upstream text messages."""
    def __init__(self):
        self.peers = set()
        self.requested = False
        self.sid = None
        self.ice_count = [0, 0]

    def validate(self, raw, outbound):
        d = decode(raw, MEDIA_LIMIT)
        kind = d.get('type')
        if outbound and kind == 'list' and set(d) == {'type'}:
            return d
        if not outbound and kind == 'welcome':
            return dict(type='welcome')
        if not outbound and kind == 'list' and isinstance(d.get('producers'), list) and len(d['producers']) <= 64:
            send = []
            self.peers.clear()
            for row in d['producers']:
                name = obj(row).get('id')
                meta = obj(obj(row).get('meta'))
                if not is_id(name):
                    continue
                safe = {k: meta[k] for k in ('api_version', 'release', 'kind', 'simulated', 'source', 'test')
                        if k in meta and type(meta[k]) in (str, int, bool)}
                if meta.get('simulated') not in (None, False, 'false', 0, '0') or meta.get('test') is True or meta.get('source') == 'test':
                    safe['simulated'] = True
                elif (isinstance(safe.get('release'), str) and str(safe.get('api_version', '')).isdigit()
                      and safe.get('kind', 'microduck') == 'microduck'):
                    self.peers.add(name)
                send.append(dict(id=name, meta=safe))
            return dict(type='list', producers=send)
        if outbound and kind == 'startSession' and set(d) == {'type','peerId'} and is_id(d.get('peerId')):
            if not self.requested and self.peers == {d['peerId']}:
                self.requested = True
                return d
        sid = d.get('sessionId')
        if not outbound and kind == 'sessionStarted' and self.requested and not self.sid and is_id(sid):
            self.sid = sid
            return dict(type=kind, sessionId=sid)
        if not outbound and kind in ('error','sessionRejected'):
            return dict(type=kind)
        if self.sid and sid == self.sid:
            if kind == 'endSession' and (not outbound or set(d) == {'type','sessionId'}):
                self.sid = None
                return dict(type=kind, sessionId=sid)
            if kind == 'peer' and ('sdp' in d) != ('ice' in d):
                part = 'sdp' if 'sdp' in d else 'ice'
                if outbound and set(d) != {'type','sessionId',part}:
                    raise Failure('signal')
                sub = obj(d.get(part))
                if part == 'sdp' and sub.get('type') == ('answer' if outbound else 'offer'):
                    s = sub.get('sdp')
                    if isinstance(s, str) and 0 < len(s) <= 131072:
                        return dict(type=kind, sessionId=sid, sdp=dict(type=sub['type'], sdp=s))
                if part == 'ice':
                    c, i = sub.get('candidate'), number(sub.get('sdpMLineIndex'), 32, integer=True)
                    self.ice_count[int(outbound)] += 1
                    if isinstance(c,str) and len(c) <= 8192 and i is not None and self.ice_count[int(outbound)] <= 256:
                        return dict(type=kind, sessionId=sid, ice=dict(candidate=c, sdpMLineIndex=i))
        raise Failure('signal')


async def race(*jobs):
    tasks = [asyncio.create_task(job) for job in jobs]
    try:
        finished, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in finished:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class Viewer:
    def __init__(self, local, studio):
        self.local, self.studio = local, studio
        self.fresh_until = self.video_grant = 0
        self.media = None
        self.active = False

    async def close_video(self):
        self.video_grant = 0
        if self.media:
            await self.media.close(1000)

    async def state_stream(self, upstream):
        # Only frames projected by Studio are consumed. Ignore hello, log, pad, etc.
        async for raw in upstream:
            frame = project(decode(raw, 2**20))
            if not frame:
                continue
            age = frame['robotd_age_ms']
            if (frame['present'] and frame['robotd_ok'] and frame['posture'] != 'servo_session'
                    and age is not None and age < STALE * 1000):
                self.fresh_until = time.monotonic() + STALE - age / 1000
            else:
                self.fresh_until = 0
                await self.close_video()
            await self.local.send(encode(frame))

    async def heartbeat(self, upstream):
        while True:
            await upstream.send(HEARTBEAT)
            await asyncio.sleep(2)

    async def guard(self):
        while True:
            await asyncio.sleep(.25)
            if time.monotonic() >= self.fresh_until and (self.media or self.video_grant):
                await self.close_video()

    async def controls(self):
        async for msg in self.local:
            req = decode(msg, 100)
            if req == {'op':'closeVideo'}:
                await self.close_video()
            elif req == {'op':'camera'}:
                if time.monotonic() >= self.fresh_until or self.media:
                    await self.local.send(encode(dict(t='camera', data={})))
                    continue
                try:
                    state = await self.studio.camera()
                except Exception as exc:
                    if isinstance(exc,Failure) and exc.args == ('session',):
                        raise
                    state = {}
                self.video_grant = time.monotonic() + 5 if state == READY_CAMERA and time.monotonic() < self.fresh_until else 0
                await self.local.send(encode(dict(t='camera', data=state)))
            else:
                raise Failure('protocol')

    async def run(self):
        try:
            version = await self.studio.authenticate(self.local)
            async with self.studio.open('/ws') as upstream:
                self.active = True
                await self.local.send(encode(dict(t='connected', version=version)))
                await race(self.heartbeat(upstream), self.state_stream(upstream), self.controls(), self.guard())
        finally:
            self.active = False
            self.fresh_until = 0
            await self.close_video()
            await self.studio.logout()

    async def video(self, ws):
        if self.media or not self.active or time.monotonic() >= min(self.fresh_until, self.video_grant):
            await ws.close(4403)
            return
        self.video_grant = 0
        self.media = ws
        rules = Signals()

        async def pipe(a, b, outbound):
            async for raw in a:
                await b.send(encode(rules.validate(raw, outbound)))

        try:
            async with self.studio.open('/media-ws') as upstream:
                await race(pipe(ws, upstream, True), pipe(upstream, ws, False))
        finally:
            self.media = None
