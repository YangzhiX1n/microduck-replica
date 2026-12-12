"""Shared control.69 preflight and read-only state helpers."""

import json
import math
import socket
import sys
import time
from contextlib import contextmanager

MODEL = '/var/lib/microduck-studio/models/STAND_MODEL_ID/policy.onnx'
SHA = 'a481d9f211f31d9476ab1a319fe362a21ef0879d9fa59442a122845af598268c'
CALLS = {'robot.health':{}, 'robot.busStatus':{}, 'robot.skills':{}, 'robot.policies':{},
         'robot.subscribe':{'hz':10}, 'robot.do':{'skill':'stand_test'}}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


@contextmanager
def request(method):
    msg = dict(jsonrpc='2.0', id=1, method=method, params=CALLS[method])
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(1.5)
        sock.connect('/run/robotd.sock')
        sock.sendall((json.dumps(msg)+'\n').encode())
        with sock.makefile('rb') as fp:
            yield fp


def rpc(method):
    with request(method) as fp:
        r = json.loads(fp.readline(1<<20))
        check(r.get('id')==1 and isinstance(r.get('result'),dict), str(r.get('error','响应异常')))
        return r['result']


def idle(b, *, prepared=False, require_stand=True):
    n = b['native']
    check(b['build']=='replica-0232-feetech-control.69' and b['phase']=='control'
          and b['mode']=='motion','程序版本或模式不符')
    check(b['policy_enabled'] is False and b['home_recovery'] is False
          and all(x is prepared for x in (b['homed'], n['torque_enabled'], n['torque_state_confirmed'])),
          '需要先完成 HOME 并确认上力' if prepared else '需要冷启动卸力状态')
    check(all(x is True for x in (n['imu_mount_verified'],n['imu_ready'],b['all_joints_fresh'])),
          'IMU 或关节反馈未就绪')
    check(not any(b.get(k) for k in ('torque_off_pending','power_pending','motion','policy_motion_enabled')),
          '正在切换状态')
    if require_stand:
        m = b['loaded_models']['stand']
        check(m['path']==MODEL and m['sha256']==SHA,'站立模型已改变')


def preflight(*, prepared=False, require_stand=True):
    health = rpc('robot.health')
    check(health.get('healthy') is True, '健康状态异常 '+str(health.get('reason')))
    p = rpc('robot.policies')
    check(p['enabled'] is True and p['mode']=='walk' and p['sitting'] is False
          and 'stand_test' in p['skills'] and not p.get('change_error'),'技能或行走模式未就绪')
    rows = [r for r in rpc('robot.skills')['skills'] if r['name']=='stand_test']
    check(len(rows)==1 and rows[0]['path']==MODEL and rows[0]['duration']==4.0,
          '起身技能路径或时长不符')
    r = rows[0]
    check(not r.get('chain') and not any(r.get('command') or [])
          and not any(r.get('unwind') or []) and not r.get('unwind_s')
          and r.get('action_scale')==1 and r.get('gain_ratio')==1,'起身参数不符')
    idle(rpc('robot.busStatus'), prepared=prepared, require_stand=require_stand)


def frames(fp):
    last = None
    while True:
        msg = json.loads(fp.readline(1<<20))
        check('error' not in msg, str(msg.get('error')))
        if msg.get('method')!='robot.state':
            check(msg.get('id')==1, '订阅异常')
            continue
        s = msg['params']
        if last is not None:
            check(0<s['t_ns']-last<400000000,'状态流时间异常')
        last = s['t_ns']
        yield s


def posture(s):
    g = s['safety']['gravity']
    norm = math.hypot(*g)
    check(len(g)==3 and .98<norm<1.02,'重力数据异常')
    return math.degrees(math.acos(max(-1,min(1,-g[2]/norm))))
