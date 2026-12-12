"""Optional padd bridge extension. Uses the existing HD1910 crouch skill."""
import hashlib

CROUCH_SHA = 'a5bcb51c82fd21737ba1dce3cb7e93c78d98b0909ae6926f57708fcde2fb4cfe'


def check_crouch():
    rows = [s for s in rpc('robot.skills')['skills'] if s['name']=='crouch']
    check(len(rows)==1, '未找到唯一的 crouch')
    path=rows[0]['path']
    check(hashlib.sha256(Path(path).read_bytes()).hexdigest()==CROUCH_SHA,'深蹲权重不同')
    return path


HOLD='duck_squat_hold'
RISE='duck_squat_rise'


def pair_specs(path):
    # A positive unwind takes priority over chaining. Use a separate chainable
    # stand command so that centering can preempt the current short window.
    return [dict(name=name,path=path,duration=duration,chain=True,command=[v,0.,0.],
                 unwind=[0.,0.,0.],unwind_s=0.,action_scale=1.,gain_ratio=1.)
            for name,duration,v in [(HOLD,.50,1.),(RISE,1.5,0.)]]


def matches(row,spec):
    return bool(row) and all(row.get(k)==v for k,v in spec.items())


def verify_pair(specs):
    rows={r['name']:r for r in rpc('robot.skills')['skills']}
    pol=rpc('robot.policies')
    check(pol['sitting'] is False and not pol.get('change_error') and
          all(r['name'] in pol['skills'] and matches(rows.get(r['name']),r) for r in specs),
          '摇杆蹲起技能未就绪')


def squat_ready():
    rows=rpc('robot.skills')['skills']
    path=next(r['path'] for r in rows if r['name']=='crouch')
    verify_pair(pair_specs(path))
    b = rpc('robot.busStatus')
    check(b['build']=='replica-0232-feetech-control.69' and b['policy_enabled'] is True
          and b['home_recovery'] is False and b['native']['torque_state_confirmed'] is True
          and b['all_joints_fresh'] is True and b['native']['imu_ready'] is True,'等待策略启用')
    with request('robot.subscribe') as fp:
        s = next(frames(fp))
    a = s['safety']
    check(s['policy'] in ('stand','walk') and posture(s)<12 and
          all(a[k] is False for k in ('limp','fallen','picked_up')), '等待站稳')


class DeepSquat:
    def __init__(self):
        self.last = self.until = 0
        self.pending = None
        self.armed = self.down = False

    def reset(self):
        self.down = self.armed = False
        if self.pending and not self.pending.done():
            self.pending.cancel()

    def feed(self,msg,now):
        method=msg.get('method')
        p=msg.get('params') or {}
        if method=='robot.move' and not any(p.get(k,0) for k in ('vx','vy','vyaw')):
            return
        if method!='robot.pose':
            if method in ('robot.move','robot.do','robot.init','robot.enable','robot.relax','robot.stop'):
                self.reset()
            return
        if now-self.last>.30:
            self.reset()
        self.last=now
        if p.get('active') is not True:
            self.down=self.armed=False
            return
        z,roll,pitch=(p.get(k) for k in ('z','roll','pitch'))
        if not all(type(v) in (int,float) and math.isfinite(v) for v in (z,roll,pitch)):
            self.reset()
            return
        if now<self.until:
            return
        if z>=-.003:
            self.down=False
            self.armed=abs(z)<=.003
        elif self.armed and -.0251<=z<=-.008 and max(abs(roll),abs(pitch))<.05:
            if self.pending and not self.pending.done():
                return
            self.armed=False
            self.down=True
            self.pending=asyncio.create_task(self.dispatch())

    async def dispatch(self):
        if self.down:
            await self.trigger()

    async def trigger(self):
        writer=None
        try:
            await asyncio.wait_for(asyncio.to_thread(squat_ready),.6)
            if not self.down: return
            reader,writer=await asyncio.wait_for(asyncio.open_unix_connection(REAL),.15)
            async def send(name):
                writer.write(encode(dict(jsonrpc='2.0',id=1,method='robot.do',params={'skill':name})))
                await writer.drain()
                reply=json.loads(await asyncio.wait_for(reader.readline(),.25))
                result=reply.get('result') or {}
                check(result.get('accepted') is True,str(result.get('reason') or reply.get('error')))
            if not self.down or time.monotonic()-self.last>.25: return
            await send(HOLD)
            print('Body crouch 下蹲',flush=True)
            # Follow current robotd state. Never restart a skill after interruption.
            sr,sw=await asyncio.wait_for(asyncio.open_unix_connection(REAL),.15)
            try:
                sw.write(encode(dict(jsonrpc='2.0',id=2,method='robot.subscribe',params={'hz':25})))
                await sw.drain()
                began=time.monotonic()
                seen=False
                while True:
                    packet=json.loads(await asyncio.wait_for(sr.readline(),.18))
                    if packet.get('method')!='robot.state':
                        check('error' not in packet,'订阅失败')
                        continue
                    state=packet['params']
                    now=time.monotonic()
                    if state['policy']!=HOLD:
                        if not seen and now-began<.20 and state['policy'] in ('walk','stand'):
                            continue
                        raise ValueError('策略已切换 '+str(state['policy']))
                    seen=True
                    if any(state['safety'][k] for k in ('limp','fallen','picked_up')):
                        return
                    if not self.down or now-self.last>.25:
                        self.until=now+1.6
                        await send(RISE)
                        print('Body crouch 回站',flush=True)
                        return
                    # Same notification form as padd's held X. No queued RPC replies.
                    writer.write(encode(dict(jsonrpc='2.0',method='robot.do',params={'skill':HOLD})))
                    await writer.drain()
            finally:
                sw.close()
        except Exception as e:
            print('Body crouch 停止',str(e)[:120] or '超时',flush=True)
        finally:
            if writer: writer.close()
            self.down=False


async def outgoing(reader, remote, local, decide):
    gesture = DeepSquat()
    class Tap:
        async def readline(self):
            line = await reader.readline()
            if line:
                try:
                    gesture.feed(json.loads(line),time.monotonic())
                except Exception:
                    gesture.reset()
            return line

        def at_eof(self):
            return reader.at_eof()
    try:
        await original_outgoing(Tap(),remote,local,decide)
    finally:
        gesture.reset()
