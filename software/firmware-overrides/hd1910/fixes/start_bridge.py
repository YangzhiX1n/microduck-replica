"""Start control.69 adapter. The installer prepends the start_once checks."""
import asyncio
import os
import struct
from pathlib import Path

REAL = '/run/robotd.sock'
LOCAL = '/run/padd/start-bridge.sock'
PAD = '/opt/robot/feetech-ft5-r5/padd'


def pose_class(s):
    a = s['safety']
    check(a['picked_up'] is False,'已被提起')
    check(type(a['fallen']) is bool,'缺少倒地判断')
    check(len(s['imu']['gyro'])==3 and math.hypot(*s['imu']['gyro'])<.15,
          '请等待机身静止')
    check(len(s['joints'])==15 and all(map(math.isfinite,s['joints'])),'反馈不完整')
    angle = posture(s)
    if not a['fallen']:
        return 'upright' if angle < 10 else 'inclined'
    # Direction is diagnostic only. The recovery network uses the full IMU.
    x,y,z = a['gravity']
    if z > max(abs(x),abs(y)):
        return 'inverted'
    if abs(y)>abs(x):
        return 'side'
    return 'back' if x<0 else 'front'


def route(method):
    bus = rpc('robot.busStatus')
    if method=='robot.enable' and (bus['policy_enabled'] is True or bus['home_recovery'] is True):
        return method  # preserve native stop/cancel
    check(bus['policy_enabled'] is False and bus['home_recovery'] is False,'动作正在进行')
    n = bus['native']
    cold = n['torque_enabled'] is False and n['torque_state_confirmed'] is False
    with request('robot.subscribe') as fp:
        stream = frames(fp)
        first = next(stream)
        pose = pose_class(first)
        print('Start V3',pose,round(posture(first),1),first['policy'],flush=True)
        if pose in ('upright','inclined'):
            # A cold toggle can follow Studio relax with padd still believing it is up.
            if method=='robot.init' or cold:
                return 'robot.init'
            check(pose=='upright' and first['policy']=='held' and bus['homed'] is True
                  and n['torque_state_confirmed'] is True,'等待站稳')
            return 'robot.enable'  # keep robotd HOME checks
        check(first['policy']=='held' and first['safety']['limp'] is cold,'等待姿态稳定')
        preflight(prepared=not cold, require_stand=False)
        second = next(stream)
        check(pose_class(second) not in ('upright','inclined')
              and second['policy']=='held' and second['safety']['limp'] is cold,
              '倒地状态发生变化')
        check(0 < second['t_ns']-first['t_ns'] < 350000000,'状态过期')
        return 'robot.do'


def encode(payload):
    return json.dumps(payload,separators=(',',':')).encode()+b'\n'


async def outgoing(reader, remote, local, decide):
    while line := await reader.readline():
        if b'robot.init' in line or b'robot.enable' in line:
            msg = json.loads(line)
            original = msg.get('method')
            params = msg.get('params') or {}
            if original=='robot.init' or (original=='robot.enable' and params.get('toggle') is True):
                try:
                    check('id' in msg and (original!='robot.init' or not params),'未知请求格式')
                    method = await asyncio.wait_for(asyncio.to_thread(decide,original), .55)
                    if reader.at_eof() or local.is_closing():
                        return
                    if method=='robot.do':
                        msg.update(method='robot.do',params={'skill':'stand_test'})
                        line=encode(msg)
                    elif method=='robot.init' and original=='robot.enable':
                        msg.update(method='robot.init',params={})
                        line=encode(msg)
                    else:
                        check(method==original,'未知分支')
                    print('Start V3',original,'->',method,flush=True)
                except Exception as exc:
                    why = str(exc)[:120] or '状态超时'
                    print('Start refused',why,flush=True)
                    if 'id' in msg:
                        local.write(encode(dict(jsonrpc='2.0', id=msg['id'],
                                                result=dict(accepted=False,reason=why))))
                        await local.drain()
                    continue
        remote.write(line)
        await remote.drain()


async def replies(reader, writer):
    while chunk := await reader.read(65536):
        writer.write(chunk)
        await writer.drain()


async def relay(reader, writer, pid):
    upstream = None
    jobs = []
    try:
        peer = writer.get_extra_info('socket').getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12)
        if struct.unpack('3i',peer)[0]!=pid:
            return
        source,upstream = await asyncio.open_unix_connection(REAL)
        jobs = [asyncio.create_task(outgoing(reader,upstream,writer,route)),
                asyncio.create_task(replies(source,writer))]
        await asyncio.wait(jobs,return_when=asyncio.FIRST_COMPLETED)
    except OSError as exc:
        print('bridge connection',exc,flush=True)
    finally:
        for job in jobs:
            job.cancel()
        if upstream:
            upstream.close()
        writer.close()
        await asyncio.gather(*jobs,return_exceptions=True)


async def serve(sock,pid):
    server = await asyncio.start_unix_server(lambda r,w:relay(r,w,pid),sock=sock)
    async with server:
        while os.getppid()==pid:
            await asyncio.sleep(.5)


def launch(args):
    check(args[:3]==[PAD,'--socket',REAL], 'padd 参数不符')
    with socket.socket(socket.AF_UNIX) as sock:
        Path(LOCAL).unlink(missing_ok=True)
        sock.bind(LOCAL)
        os.chmod(LOCAL,0o600)
        sock.listen(8)
        pid=os.getpid()
        if os.fork()==0:
            try:
                asyncio.run(serve(sock,pid))
            finally:
                os._exit(0)
    args[2]=LOCAL
    os.execv(PAD,args)


if __name__=='__main__':
    launch(sys.argv[1:])
