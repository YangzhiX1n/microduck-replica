"""Observe one Start edge. Only robot.subscribe and robot.busStatus are sent."""
import json
import math
import socket
import subprocess
import sys
import time
from contextlib import contextmanager

IDS = [20,21,22,23,24,30,31,32,33,34,10,11,12,13,14]


def say(*args):
    print(*args, file=sys.stderr, flush=True)


@contextmanager
def query(stream=False):
    method = 'robot.subscribe' if stream else 'robot.busStatus'
    packet = dict(jsonrpc='2.0',id=1,method=method,params={'hz':20} if stream else {})
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(2)
        sock.connect('/run/robotd.sock')
        sock.sendall((json.dumps(packet)+'\n').encode())
        with sock.makefile('rb') as fp:
            yield fp


def read(fp):
    reply=json.loads(fp.readline(1<<20))
    if 'error' in reply:
        raise ValueError(str(reply['error'])[:120])
    return reply


def status():
    with query() as fp:
        b=read(fp)['result']
    n=b['native']
    return dict(enabled=b['policy_enabled'],homed=b['homed'],recovering=b['home_recovery'],
                torque=n['torque_state_confirmed'],guard=b['home_start_guard'],
                refusal=b.get('last_enable_refusal'),model=b.get('active_model'),
                fresh=b['all_joints_fresh'],imu=n['imu_ready'],build=b['build'])


def measure(s):
    a=s['safety']
    x,y,z=a['gravity']
    return dict(policy=s['policy'],fallen=a['fallen'],limp=a['limp'],picked=a['picked_up'],
                tilt=round(math.degrees(math.atan2(math.hypot(x,y),-z)),2),
                pitch=round(math.degrees(math.atan2(x, math.hypot(y,z))),2),
                gyro=round(math.hypot(*s['imu']['gyro']),4),
                target=s['targets'],actual=s['joints'],move=s.get('move'),t_ns=s['t_ns'])


def ready(b,f):
    return (b['enabled'] is False and b['recovering'] is False and b['torque'] is True
            and b['homed'] is True and b['guard'].get('ready') is True
            and b['fresh'] is True and b['imu'] is True and f['policy']=='held'
            and not (f['fallen'] or f['limp'] or f['picked'])
            and f['tilt']<10 and f['gyro']<.15)


def held_error(f):
    # held targets approximate HOME only when the daemon has completed homing.
    delta=[math.degrees(abs(a-b)) for a,b in zip(f['actual'],f['target'])]
    if len(delta)==15:
        idx=max(range(15),key=delta.__getitem__)
        say(f'保持时目标差最大 ID {IDS[idx]}，{delta[idx]:.1f}°（含嘴部）')


def recent():
    try:
        r=subprocess.run(['journalctl','-b','-u','padd','-u','robotd','--since','-5 min',
                          '-n','300','--no-pager','-o','short-monotonic'],
                         capture_output=True,timeout=3,text=True)
        keys=('Start V3','Start refused','R17 policy start refused','正在回 HOME，策略保持关闭',
              'recovery ended','recovery refused','robot.init:')
        for line in [l for l in r.stdout.splitlines() if any(k in l for k in keys)][-8:]:
            say(line[:210])
            print(json.dumps(dict(log=line[:210]),ensure_ascii=False))
    except (OSError, subprocess.TimeoutExpired):
        pass


def main():
    say('2 秒后开始只读观察，摇杆回中，先不要按键')
    time.sleep(2)
    start=next_poll=time.monotonic()
    last=b=cue=None
    seen=False
    peak=0.
    with query(True) as fp:
        while True:
            msg=read(fp)
            if msg.get('method')!='robot.state':
                continue
            f=measure(msg['params'])
            now=time.monotonic()
            if now>=next_poll:
                b=status()
                next_poll=now+.2
            t=now-start
            print(json.dumps(dict(t=round(t,3),bus=b,**f),ensure_ascii=False),flush=True)
            tag=(b['enabled'],b['recovering'],f['policy'],b['guard'].get('ready'),f['fallen'])
            if tag!=last:
                say(f"{t:.1f}s 策略 {f['policy']} 启用 {b['enabled']} 恢复 {b['recovering']} 倾角 {f['tilt']:.1f}° 俯仰 {f['pitch']:+.1f}°")
                if not b['enabled']:
                    g=b['guard']
                    say('HOME',g.get('reason'), '最大误差',g.get('max_joint_error_deg'),'稳定帧',g.get('stable_samples'))
                    if b.get('refusal'):
                        say('最近拒绝记录',str(b['refusal'])[:140])
                last=tag
            if f['limp'] or f['fallen'] or f['picked']:
                say('本次停止提示，请勿按键。已记录当前状态。')
                break
            if b['enabled'] and not b['recovering'] and f['policy'] in ('stand','walk'):
                if not seen:
                    say('策略已开启，保持回中，不再按 Start')
                seen=True
                peak=max(peak,f['tilt'])
            if not seen and cue is None and t<5 and ready(b,f):
                cue=now+2
                say('2 秒后若仍就绪，将提示按一次 Start')
            if not seen and cue is not None and now>=cue:
                if ready(b,f):
                    say('现在按一次 Start，摇杆保持回中，不要重复按')
                else:
                    say('状态已变，请勿按键')
                cue=float('inf')
            if t>=9:
                if seen:
                    say(f'已观察到策略运行，运行期间最大倾角 {peak:.1f}°')
                elif f['policy']=='held' and b['homed']:
                    held_error(f)
                    say('未观察到策略接管，末帧角速度',f['gyro'],'rad/s')
                break


if __name__=='__main__':
    try:
        main()
        recent()
    except (OSError, ValueError, KeyError, TypeError, KeyboardInterrupt) as e:
        sys.exit('记录停止 '+str(e)[:130])
