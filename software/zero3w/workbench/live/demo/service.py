"""Loopback simulation only. No device or fallback to an external Studio."""
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path

from websockets.exceptions import ConnectionClosed
from bridge import HEARTBEAT, READY_CAMERA, Failure, encode, race


class Demo:
    def __init__(self):
        self.source = None
        self.sample = json.loads((Path(__file__).resolve().parents[2]/'validation/state.json').read_text())

    async def accept(self, ws):
        if self.source:
            await ws.close(4409)
            return
        self.source = ws
        try:
            await ws.wait_closed()
        finally:
            self.source = None

    async def close(self):
        if self.source:
            await self.source.close()

    async def relay(self, upstream):
        """Used by the full 12.9 integration fixture only, acting as its mediad."""
        if upstream.request.path != '/' or not self.source:
            return
        async def pipe(a, b):
            async for msg in a:
                await b.send(msg)
        async with self.open('/media-ws') as peer:
            try:
                await race(pipe(upstream,peer),pipe(peer,upstream))
            except ConnectionClosed:
                pass

    async def authenticate(self, local):
        return '2026.12.9'

    async def camera(self):
        return READY_CAMERA

    async def logout(self):
        await self.close()

    async def send(self, msg):
        if msg != HEARTBEAT:
            raise Failure('protocol')

    async def __aiter__(self):
        while True:
            yield encode(dict(self.sample, present=True))
            await asyncio.sleep(.25)

    @asynccontextmanager
    async def open(self, path):
        if path == '/ws':
            yield self
        elif path == '/media-ws' and self.source:
            source = self.source
            try:
                yield source
            finally:
                await source.close()
        else:
            raise Failure('protocol')
