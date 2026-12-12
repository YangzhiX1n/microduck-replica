"""Read-only 50 Hz stop capture. stdout is JSONL. Short prompts use stderr."""
import json
import math
import socket
import sys
import time


def say(*args):
    print(*args, file=sys.stderr, flush=True)


def samples():
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(3)
        s.connect('/run/robotd.sock')
        req=dict(jsonrpc='2.0', id=1, method='robot.subscribe', params={'hz':50})
        s.sendall((json.dumps(req)+'\n').encode())
        with s.makefile('rb') as f:
            while True:
                msg=json.loads(f.readline(1<<20))
                if 'error' in msg:
                    raise ValueError(str(msg['error']))
                if msg.get('method')!='robot.state':
                    continue
                r=msg['params']
                a=r['safety']
                yield dict(t=r['t_ns']/1e9,policy=r['policy'],requested=r['move']['requested'],
                           applied=r['move']['applied'],gyro=r['imu']['gyro'],gravity=a['gravity'],
                           targets=r['targets'],joints=r['joints'],fallen=a['fallen'],limp=a['limp'])


def summary(rows):
    if len(rows)<2:
        say('未收齐状态帧')
        return
    start=None
    stop=None
    for i,r in enumerate(rows):
        v=math.hypot(*r['requested'])
        if v>.055 and r['policy']=='walk':
            if start is None:
                start=i
        elif v<.01 and start is not None:
            if r['t']-rows[start]['t']>.3:
                stop=i
                break
            start=None
    if stop is None:
        say('没有捕获 walk 行走后摇杆回中的事件')
        return
    t0=rows[stop]['t']
    segment=[r for r in rows if -.5<=r['t']-t0<=1.5]
    changes=[]
    jumps=[]
    for i,r in enumerate(segment):
        if not i or r['policy']!=segment[i-1]['policy']:
            changes.append(f"{r['t']-t0:+.2f}s {r['policy']}")
        if i and 0<r['t']-segment[i-1]['t']<.06:
            prev=segment[i-1]
            delta=max(abs(r['targets'][j]-prev['targets'][j]) for j in (*range(5),*range(10,15)))
            jumps.append((math.degrees(delta),r['t']-t0))
    say('回中为 0 秒，策略',' → '.join(changes))
    if jumps:
        j,t=max(jumps)
        say(f'最大相邻帧腿部目标变化 {j:.1f}°，时间 {t:+.2f}s')
    peak=max((r for r in segment if r['t']>=t0),key=lambda r:math.hypot(*r['gyro']))
    say(f"回中后角速度峰值 {math.hypot(*peak['gyro']):.2f} rad/s，时间 {peak['t']-t0:+.2f}s")
    if segment[-1]['t']<t0+1 or any(b['t']-a['t']>.06 for a,b in zip(segment,segment[1:])):
        say('窗口不完整或有丢帧，需结合原始记录判断')


def main():
    say('2 秒后只读采样。先进入行走模式，保持回中，确保前方空旷。')
    time.sleep(2)
    rows=[]
    cue=0
    for r in samples():
        print(json.dumps(r,separators=(',',':')),flush=True)
        rows.append(r)
        dt=r['t']-rows[0]['t']
        if r['fallen'] or r['limp'] or r['policy'] not in ('walk','stand'):
            say('请回中，当前策略或状态不适合测停步',r['policy'])
            return
        if cue==0:
            say('2 秒后小幅前推左杆，暂时保持回中')
            cue=1
        elif cue==1 and dt>=2:
            say('现在小幅前推左杆，2 秒后回中，异常立即回中')
            cue=2
        elif cue==2 and dt>=4:
            say('现在回中，保持静止')
            cue=3
        elif dt>=6.5:
            break
    summary(rows)


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,KeyError,TypeError,IndexError,KeyboardInterrupt) as err:
        sys.exit('立即回中。采样停止 '+str(err)[:100])
