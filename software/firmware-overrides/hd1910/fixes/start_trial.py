"""Run on Mac. SSH runs the temporary installer with a tty for sudo."""
from pathlib import Path
import base64
import os
import sys
import zlib

root=Path(__file__).resolve().parent
common=(root/'start_once.py').read_text()+'\n'
# Embed a validated Studio identifier into the bridge without copying device data.
import re
model_id = os.environ.get('DUCK_STAND_ID', '0'*32)
if not re.fullmatch('[0-9a-f]{32}', model_id):
    raise ValueError('DUCK_STAND_ID 格式错误')
common=common.replace('STAND_MODEL_ID',model_id)
bridge=common+(root/'start_bridge.py').read_text()
extension=(root/'body_crouch.py').read_text()
marker="if __name__=='__main__':"
assert bridge.count(marker)==1
squat_bridge=bridge.replace(marker,'original_outgoing = outgoing\n'+extension+'\n'+marker)
action = sys.argv[1] if len(sys.argv)==2 and sys.argv[1] in ('status','persist','squat','remove','trial','undo') else 'status'
install=common+'ACTION='+repr(action)+'\n'+'''
import subprocess
import hashlib
import os
from pathlib import Path

''' + extension.split('def squat_ready')[0] + (root/'crouch_skills.py').read_text() + '''
BASE = '''+repr(bridge)+'''
SQUAT = '''+repr(squat_bridge)+'''
CODE = SQUAT if ACTION=='squat' else BASE
temporary=Path('/run/duck-start-trial.py')
temp_conf=Path('/run/systemd/system/padd.service.d/zzzzzz-start-trial.conf')
permanent=Path('/usr/local/lib/microduck-start-v3.py')
perm_conf=Path('/etc/systemd/system/padd.service.d/zzzzzz-start-v3.conf')
persistent=ACTION in ('persist','squat','remove')
dest,conf=(permanent,perm_conf) if persistent else (temporary,temp_conf)
kind='常驻版' if persistent else '临时版'
pad='/opt/robot/feetech-ft5-r5/padd'
real='/run/robotd.sock'
local='/run/padd/start-bridge.sock'
expected=[pad,'--socket',real,'--config','/etc/robot/feetech-ft5/robotd.toml','--max-head','2.5','--input-settings','/etc/robot/feetech-ft5/pad-settings.json']
content='[Service]\\nExecStart=\\nExecStart=/usr/bin/python3 -IB '+str(dest)+' '+' '.join(expected)+'\\n'

def system(*args):
    return subprocess.check_output(['systemctl',*args],timeout=18,text=True).strip()

def args():
    pid=system('show','padd','-p','MainPID','--value')
    return Path('/proc',pid,'cmdline').read_bytes().decode().strip('\\0').split('\\0')

def restart():
    system('daemon-reload')
    system('restart','padd')

def known():
    return dest.is_file() and not dest.is_symlink() and (
        dest.read_text() in (BASE,SQUAT) or hashlib.sha256(dest.read_bytes()).hexdigest() in (
        '546a146f967c6efaa2d4cb57de1a70b2e482e714104c4b9a3e45ed53dfb71a38',
        'cc2a0c51689bcb2c476f7aa1549526622be57489f9896599f9ef6e694b116eab',
        'f6e57d42f6781b45c5f51ef7dbba9293b973e1b6523807ad529197265bcd68f1'))

def report():
    print('2 秒后只读核对 Start、模型和技能，不发送动作',flush=True)
    time.sleep(2)
    try:
        argv=args()
        if argv==expected:
            label='原厂 Start'
        elif argv==expected[:2]+[local]+expected[3:] and Path(local).is_socket():
            label='Start 转接运行中'
        else:
            label='启动参数异常'
    except OSError:
        label='无法读取进程参数'
    print('手柄',label)
    for title,script,drop in [('临时',temporary,temp_conf),('常驻',permanent,perm_conf)]:
        if not drop.exists() and not script.exists():
            print(title,'未安装')
        elif (script.is_file() and drop.is_file() and script.read_text() in (BASE,SQUAT)
              and drop.read_text()==content.replace(str(dest),str(script))):
            print(title,'V3 配置完整','含身体深蹲' if script.read_text()==SQUAT else '标准版')
        else:
            print(title,'版本不同或文件不全')
    print('padd 自启',subprocess.run(['systemctl','is-enabled','padd'],capture_output=True,text=True).stdout.strip())
    b=rpc('robot.busStatus')
    print('主程序',b['build'],'策略启用',b['policy_enabled'],'HOME 就绪',b['home_start_guard'].get('ready'))
    for slot in ('walk','stand'):
        model=b['loaded_models'].get(slot) or {}
        print(slot,model.get('path') or '未加载','教师权重' if model.get('sha256')==SHA else '')
    rows=[r for r in rpc('robot.skills')['skills'] if r['name']=='stand_test']
    print('蹲起技能已加载', [x for x in rpc('robot.policies')['skills'] if x in ('crouch',HOLD,RISE)])
    print('stand_test 登记',bool(rows),'加载','stand_test' in rpc('robot.policies')['skills'],
          '路径匹配',len(rows)==1 and rows[0].get('path')==MODEL)

def undo():
    if conf.exists():
        check(conf.read_text()==content,'已有其他配置，未覆盖')
        conf.unlink()
    restart()
    if known():
        dest.unlink()
    print('已撤销',kind,'padd',system('is-active','padd'))

def main(action):
    if action=='status':
        return report()
    print('2 秒后检查卸力状态，请勿碰手柄',flush=True)
    time.sleep(2)
    if action in ('undo','remove'):
        check(not conf.is_symlink() and not dest.is_symlink() and (not dest.exists() or known()),'未知文件，未撤销')
        n=rpc('robot.busStatus')['native']
        check(n['torque_enabled'] is False and n['torque_state_confirmed'] is False,'请先卸力')
        if not conf.exists() and not dest.exists():
            print(kind,'未安装')
            return
        print('2 秒后撤销'+kind+'并重启手柄服务',flush=True)
        time.sleep(2)
        check(rpc('robot.busStatus')['native']['torque_state_confirmed'] is False,'请先卸力')
        undo()
        return
    if persistent:
        check(not temp_conf.exists() and not temporary.exists(),'已有临时版，请先运行 undo')
        check(system('is-enabled','padd')=='enabled','padd 未配置开机自启，暂停安装')
    else:
        check(not perm_conf.exists() and not permanent.exists(),'已有常驻版，请用 status 查询')
    check(not dest.is_symlink() and not conf.is_symlink(),'路径异常')
    previous = None
    if conf.exists() or dest.exists():
        check(conf.is_file() and conf.read_text()==content and known(),'未知临时版本，未覆盖')
        check(args()==expected[:2]+[local]+expected[3:], '临时服务运行参数不同')
        previous=dest.read_text()
        if previous==CODE:
            if action=='squat': configure_pair(True)
            print('V3',kind,'已安装')
            return
    else:
        check(args()==expected, '运行参数与记录不同，未改动')
    preflight(require_stand=False)
    if action=='squat':
        configure_pair(True)
        print('深蹲模型与参数匹配')
    compile(CODE,str(dest),'exec')
    print('2 秒后安装 V3 '+kind+'并重启手柄服务，不会发送动作',flush=True)
    time.sleep(2)
    preflight(require_stand=False)
    conf.parent.mkdir(parents=True,exist_ok=True)
    dest.parent.mkdir(parents=True,exist_ok=True)
    def write_code(code):
        import tempfile
        with tempfile.NamedTemporaryFile(dir=dest.parent,mode='w',delete=False) as tmp:
            tmp.write(code)
        os.chmod(tmp.name,0o644)
        os.replace(tmp.name,dest)
    write_code(CODE)
    try:
        if previous is None:
            with conf.open('x') as f:
                f.write(content)
        restart()
        time.sleep(2)
        check(system('is-active','padd')=='active' and Path(local).is_socket()
              and args()==expected[:2]+[local]+expected[3:], '手柄服务未就绪')
        if action=='squat': print('已启用 B 模式左摇杆深蹲')
        print('V3 两步常驻版已启动，已配置开机加载。' if persistent else 'V3 两步临时版已启动，重启机器后自动撤销。')
    except BaseException:
        print('安装失败，正在恢复手柄服务')
        if previous is not None:
            write_code(previous)
            restart()
        else:
            undo()
        raise

try:
    main(ACTION)
    if ACTION in ('persist','remove') and any(r['name'] in (HOLD,RISE) for r in rpc('robot.skills')['skills']):
        configure_pair(False)
except Exception as e:
    if ACTION=='squat':
        print('若已新增专用技能，可用 persist 恢复普通 V3 并清理')
    sys.exit('停止 '+str(e)[:180])
'''
if __name__=='__main__':
    host=['ssh','microduck']
    if sys.argv[1:]==['guide']:
        import time
        print('仅计时，不连接机器。先进入 Walk，站稳并留出空间，异常立即卸力。')
        input('确认当前是行走模式，摇杆回中后按回车 ')
        for hint,wait in [('按一次 B，保持摇杆回中',2),
                          ('左摇杆向下拉一半，右摇杆回中，保持到回中提示',2),
                          ('松手回中，观察是否自动站回',4)]:
            print('2 秒后'+hint,flush=True)
            time.sleep(2)
            print('🟢 '+hint,flush=True)
            time.sleep(wait)
        sys.exit(0)
    if sys.argv[1:]==['stop']:
        import subprocess
        import time
        path=Path.cwd()/time.strftime('stop_%Y%m%d_%H%M%S.jsonl')
        with (root.parent/'verify/stop_watch.py').open('rb') as monitor, path.open('xb') as log:
            result=subprocess.run(host+['python3 -u -'],stdin=monitor,stdout=log)
        print('记录',path.name)
        sys.exit(result.returncode)
    if sys.argv[1:]==['log']:
        import time
        print('2 秒后只读查询 Start 判断和主程序反馈',flush=True)
        time.sleep(2)
        os.execvp('ssh',host+["journalctl -b -u padd -u robotd --since '-10 min' --no-pager -o cat | grep -Ei 'Body crouch|Start V3|Start refused|recovery (refused|started|ended)|robot.init:|LB 起身|enable refused' | tail -18"])
    if len(sys.argv)!=2 or sys.argv[1] not in ('trial','undo','status','persist','squat','remove'):
        sys.exit('python3 start_trial.py status / squat / guide / persist / remove / trial / undo / stop / log')
    if model_id=='0'*32 and action!='status':
        sys.exit('请用 DUCK_STAND_ID 指定 stand_test 的原始教师模型标识')
    compile(install,'installer','exec')
    payload=base64.b64encode(zlib.compress(install.encode())).decode()
    cmd=("" if action=="status" else "sudo ") + "/usr/bin/python3 -IB -c 'import base64,zlib;exec(zlib.decompress(base64.b64decode(\""+payload+"\")))'"
    os.execvp('ssh',['ssh','-t','microduck',cmd])
