"""control.69 only. Register or undo a skill without issuing any motion RPC."""
import argparse
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import time
import tomllib

CFG = Path('/etc/robot/feetech-ft5/robotd.toml')
PATH = None
SHA = 'a481d9f211f31d9476ab1a319fe362a21ef0879d9fa59442a122845af598268c'
NAME = 'stand_test'
SPEC = dict(name=NAME, path=PATH, duration=4.0, chain=False, command=[0.,0.,0.],
            unwind=[0.,0.,0.], unwind_s=0., action_scale=1., gain_ratio=1.)
READ = ('robot.busStatus','robot.policies','robot.skills')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rpc(method, params=None):
    require((method in READ and params is None)
            or (method == 'robot.setSkill' and params == SPEC)
            or (method == 'robot.removeSkill' and params == {'name':NAME}), '禁止该请求')
    packet = dict(jsonrpc='2.0', id=1, method=method, params=params or {})
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(8)
        conn.connect('/run/robotd.sock')
        conn.sendall((json.dumps(packet)+'\n').encode())
        with conn.makefile('rb') as f:
            reply = json.loads(f.readline(1 << 20))
    data = reply.get('result')
    require(reply.get('id') == 1 and isinstance(data,dict), str(reply.get('error','回包异常'))[:140])
    if method not in READ:
        require(data.get('accepted') is True, '主程序拒绝 '+str(data.get('reason'))[:140])
    return data


def snapshot():
    skills = rpc('robot.skills')
    pol = rpc('robot.policies')
    bus = rpc('robot.busStatus')
    require(bus['build']=='replica-0232-feetech-control.69', '控制版本变化')
    n = bus['native']
    require(bus['mode']=='motion' and bus['phase']=='control' and pol['enabled'] is True
            and all(x is False for x in (n['torque_enabled'], n['torque_state_confirmed'],
                                         bus['policy_enabled'],bus['home_recovery'])),
            '请先停止策略、卸力并等待主程序确认')
    require(isinstance(skills['skills'],list) and isinstance(pol['skills'],list)
            and isinstance(skills['built_in'],list) and NAME not in skills['built_in']
            and all(isinstance(x,str) for x in pol['skills']), '技能表异常')
    rows = [r for r in skills['skills'] if r['name']==NAME]
    require(len(rows)<=1,'重复登记')
    return bus, pol, rows[0] if rows else None, NAME in pol['skills']


def same(row):
    return (row is not None and row.get('path')==PATH and row.get('duration')==SPEC['duration']
            and all(row.get(k,v)==v for k,v in SPEC.items()))


def check_teacher(bus):
    stand = bus['loaded_models']['stand'] or {}
    require(stand.get('sha256')==SHA and stand.get('path')==PATH,
            '请先在独立站立槽选回原始 standup-teacher，暂不使用增幅包')


def wait_result(add):
    end = time.monotonic()+12
    while True:
        bus, pol, row, loaded = snapshot()
        if add:
            check_teacher(bus)
        ok = same(row) and loaded if add else row is None and not loaded
        if ok and not pol.get('change_error'):
            return
        require(time.monotonic()<end, '回读超时 '+str(pol.get('change_error') or (row,loaded))[:170])
        time.sleep(.5)


def pause(label):
    print('2 秒后'+label+'，保持卸力，不按键',flush=True)
    time.sleep(2)


def main(action):
    global PATH
    pause('核对配置和技能表')
    bus, pol, row, loaded = snapshot()
    print('stand_test  登记',row is not None,' 加载',loaded,flush=True)
    if action=='status':
        if row:
            print('路径',row.get('path'),'时长',row.get('duration'))
        return
    path = (row or bus['loaded_models'].get('stand') or {}).get('path','')
    import re
    require(re.fullmatch(r'/var/lib/microduck-studio/models/[0-9a-f]{32}/policy[.]onnx', path),
            '无效的 Studio 模型路径')
    if row:
        import hashlib
        require(hashlib.sha256(Path(path).read_bytes()).hexdigest()==SHA, '已有技能权重不同')
    PATH = SPEC['path'] = path
    print('DUCK_STAND_ID='+Path(path).parent.name)
    add = action=='register'
    if add and same(row) and loaded and not pol.get('change_error'):
        print('已有相同配置，未修改')
        return
    if not add and row is None and not loaded:
        print('已无该技能，未修改')
        return
    if add:
        check_teacher(bus)
        require(row is None and not loaded and not pol.get('change_error'), '已存在或加载异常，未覆盖')
    else:
        require(same(row), '与本次登记内容不一致，未移除')
    raw = CFG.read_bytes()
    previous = tomllib.loads(raw.decode())['policy'].get('skill',[])
    rows = [r for r in previous if r['name']==NAME]
    require(not rows if add else len(rows)==1 and rows[0].get('path')==PATH,'磁盘与回读不符')
    with tempfile.NamedTemporaryFile(dir=Path.home(), prefix='before-stand-test-',suffix='.toml',delete=False) as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    print('本机配置备份', f.name, flush=True)
    pause(('登记' if add else '移除')+' stand_test 并等候模型重载')
    bus, pol, row, loaded = snapshot()
    require(CFG.read_bytes()==raw, '配置已变化，请重新检查')
    if add:
        check_teacher(bus)
        require(row is None and not loaded and not pol.get('change_error'), '状态变化，取消')
        rpc('robot.setSkill',SPEC)
    else:
        require(same(row),'状态变化，取消')
        rpc('robot.removeSkill',{'name':NAME})
    wait_result(add)
    print('已确认登记并加载 stand_test' if add else '已确认移除 stand_test',
          '。未发送动作，未改 Start。')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',nargs='?',default='status',choices=('status','register','undo'))
    try:
        main(parser.parse_args().action)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,KeyboardInterrupt) as e:
        sys.exit('停止，配置状态请用 status 回读。'+str(e)[:180])
