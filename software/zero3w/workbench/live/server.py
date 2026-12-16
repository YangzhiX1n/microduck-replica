"""MicroDuck Studio read-only local viewer. Run with --studio URL or --demo."""
import argparse
import asyncio
from contextlib import asynccontextmanager, suppress
from http import HTTPStatus
import json
import logging
from pathlib import Path
import signal
import webbrowser
import sys

HERE = Path(__file__).resolve().parent
if sys.version_info < (3, 11):
    raise SystemExit('需要 Python 3.11 或更新版本')
sys.path.insert(0, str(HERE))

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Response
from websockets.datastructures import Headers
from demo.service import Demo
from bridge import Failure, MEDIA_LIMIT, Studio, Viewer, encode, target

HOST = '127.0.0.1'
ASSETS = {
    '/': ('text/html', HERE / 'ui.html'),
    '/style.css': ('text/css', HERE / 'style.css'),
    '/recording.js': ('text/javascript', HERE / 'recording.js'),
    '/paper.mjs': ('text/javascript', HERE / 'paper.mjs'),
    '/tracker.mjs': ('text/javascript', HERE / 'tracker.mjs'),
    '/vision.js': ('text/javascript', HERE / 'vision.js'),
    '/client.js': ('text/javascript', HERE / 'client.js'),
    '/camera/index.js': ('text/javascript', HERE / 'camera/index.js'),
    '/camera/camera-link.js': ('text/javascript', HERE / 'camera/camera-link.js'),
    '/preview': ('text/html', HERE.parent / 'index.html')
}


class Workbench:
    def __init__(self, studio, ca=None, demo=None, agnes=False):
        self.agnes = agnes
        self.studio = target(studio) if studio else None
        if not self.studio and not demo:
            raise ValueError("Studio address required")
        self.ca, self.demo = ca, demo
        self.viewer = None
        self.origin = None

    def http(self, conn, req):
        if req.headers.get_all('Host') != [self.origin[7:]]:
            return conn.respond(HTTPStatus.MISDIRECTED_REQUEST, 'Invalid host')
        if req.path in ('/telemetry','/media-ws') or (self.demo and req.path == '/demo-source'):
            if req.headers.get_all('Origin') != [self.origin]:
                return conn.respond(HTTPStatus.FORBIDDEN, 'Local page required')
            return None
        if req.path == '/config.json':
            mime, data = 'application/json', encode(dict(studio=self.studio, demo=bool(self.demo), agnes=self.agnes)).encode()
        elif self.demo and req.path == '/demo/producer.js':
            mime, data = 'text/javascript', (HERE/'demo/producer.js').read_bytes()
        elif req.path in ASSETS:
            mime, path = ASSETS[req.path]
            data = path.read_bytes()
        else:
            return conn.respond(HTTPStatus.NOT_FOUND, 'Not found')
        policy = ("default-src 'none'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'; "
                  "style-src 'self' 'unsafe-inline'; img-src 'self' data:; ")
        if req.path == '/preview':
            policy += "script-src 'unsafe-inline'; connect-src 'none'"
        else:
            policy += "script-src 'self'; media-src 'self' blob:; connect-src 'self' ws://"+self.origin[7:]
        return Response(200,'OK',Headers({
            'Content-Type': mime+'; charset=utf-8', 'Content-Length': str(len(data)),
            'Connection':'close', 'Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff',
            'Cache-Control':'no-store', 'Content-Security-Policy':policy,
            'Permissions-Policy':'camera=(), microphone=(), geolocation=()',
        }),data)

    async def handle(self, ws):
        # Only one local observation session; video may not outlive it.
        media = ws.request.path == '/media-ws'
        if ws.request.path == '/demo-source':
            if not self.viewer or not self.viewer.active:
                return await ws.close(4403)
            return await self.demo.accept(ws)
        if media and self.viewer is None:
            return await ws.close(4403)
        if not media and self.viewer is not None:
            return await ws.close(4409)
        try:
            if media:
                await self.viewer.video(ws)
            else:
                self.viewer = Viewer(ws, Studio(self.studio, self.ca) if self.studio else self.demo)
                await self.viewer.run()
        except Exception as exc:
            if media:
                await ws.close(4403)
            else:
                code = exc.args[0] if isinstance(exc, Failure) else 'connection'
                if isinstance(exc, ConnectionClosed) and exc.rcvd and exc.rcvd.code == 4401:
                    code = 'session'
                with suppress(ConnectionClosed):
                    await ws.send(encode(dict(t='error', code=code)))
        finally:
            if not media:
                if self.demo:
                    await self.demo.close()
                self.viewer = None

    @asynccontextmanager
    async def start(self, port=0):
        # Silence library request dumps; errors returned to the UI are fixed codes.
        log = logging.getLogger('workbench.transport')
        log.setLevel(logging.CRITICAL)
        async with serve(self.handle, HOST, port, process_request=self.http,
                         server_header=None, compression=None, logger=log,
                         max_size=MEDIA_LIMIT, close_timeout=1, max_queue=8,
                         ping_interval=10, ping_timeout=5, start_serving=False) as server:
            self.origin = f'http://{HOST}:{server.sockets[0].getsockname()[1]}'
            await server.start_serving()
            yield self


async def run(args):
    done = asyncio.Event()
    for sig in (signal.SIGINT,signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, done.set)

    demo = Demo() if args.demo else None

    async def host(studio):
        async with Workbench(studio, args.ca, demo, args.agnes).start(args.port) as server:
            print(server.origin+'/', flush=True)
            if args.browse:
                webbrowser.open(server.origin+'/')
            await done.wait()

    await host(args.studio)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument('--studio', type=target, help='3W 的 Studio 地址，例如 http://duck.local:8000')
    options.add_argument('--demo', action='store_true', help='本机回放历史状态与合成画面')
    parser.add_argument('--agnes', action='store_true', help='显示本机 Agnes 入口，宿主须独立启动')
    parser.add_argument('--browse', action='store_true', help='在浏览器中打开本机页面')
    parser.add_argument('--ca', help='信任的 Studio HTTPS CA 文件，仍会校验主机名')
    parser.add_argument('--port', type=int, default=8795)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error('端口无效')
    if args.ca and (not args.studio or not args.studio.startswith('https://') or not Path(args.ca).is_file()):
        parser.error('--ca 需要 HTTPS 地址及有效文件')
    try:
        asyncio.run(run(args))
    except OSError as err:
        raise SystemExit(f'无法启动本地服务 ({err.errno})。端口冲突时可使用 --port 0。') from None
