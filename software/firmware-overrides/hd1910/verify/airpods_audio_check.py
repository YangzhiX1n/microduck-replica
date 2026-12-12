"""Read-only B-card checks. Never opens a recording stream."""
import base64, shlex, subprocess, sys, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"fixes"))
from airpods import SHA, SSH, HOST
import inspect, airpods_scan_check as scan
REMOTE = inspect.getsource(scan.output)+inspect.getsource(scan.logs)+r'''
import sys, json, hashlib, subprocess, re, os
from pathlib import Path
def run(*args):
    try:
        r=subprocess.run(args,timeout=6,capture_output=True,text=True,errors='replace')
        return r.stdout.strip() if r.returncode==0 else None
    except (OSError,subprocess.TimeoutExpired):
        return None
def proc(unit):
    pid=run('systemctl','show',unit,'-p','MainPID','--value')
    if not pid or not pid.isdigit() or pid=='0': return None
    return Path('/proc')/pid
def check():
    print('Studio 最近的连接与配对记录')
    rows=logs(('语音蓝牙连接','语音蓝牙配对','voice-bluetooth connect','voice-bluetooth pair'))
    print(*(rows or ['没有找到连接记录']),sep='\n')
    radio=run('bluetoothctl','show') or ''
    print('适配器',re.findall(r'(?:Powered|Discovering): (?:yes|no)',radio) or '未读到')
    k=run('journalctl','-k','-b','--since','-3 min','--no-pager','-q')
    print('近3分钟 HCI 超时',sum('tx timeout' in l and 'hci' in l.lower() for l in k.splitlines()) if k is not None else '未知')
    b=proc('bluealsa')
    try:
        patch=hashlib.sha256((b/'exe').read_bytes()).hexdigest()==sys.argv[1] if b else None
        print('BlueALSA',('补丁版' if patch else '非此补丁版本') if b else '未运行')
    except OSError: print('无法核对 BlueALSA')
    a=proc('duck-echo')
    tmp=Path('/usr/local/lib/microduck-voice-fix/continuous_audio.py')
    if not tmp.exists(): tmp=Path('/run/duck-mic-fast-69.py')
    try:
        live=a/'root/opt/microduck/software/releases/2026.12.9/duck-echo/continuous_audio.py' if a else None
        print('快速收音覆盖',bool(tmp.is_file() and live and tmp.read_bytes()==live.read_bytes()))
    except OSError: print('无法核对快速收音覆盖')
    try:
        cfg=json.loads(Path('/etc/microduck/bluetooth-microphone.json').read_text())
        addr=cfg['address']
        if not re.fullmatch(r'(?:[A-F0-9]{2}:){5}[A-F0-9]{2}',addr): raise ValueError()
        print('已选设备', 'AirPods' if 'airpods' in str(cfg.get('name')).lower() else '其他或自定义名称')
        bt=run('bluetoothctl','info',addr) or ''
        print('耳机蓝牙状态',' | '.join(re.findall(r'^\s*((?:Paired|Trusted|Bonded|Connected|ServicesResolved): (?:yes|no))',bt,re.M)) or 'BlueZ 未读到这副耳机')
        suffix='/dev_'+addr.replace(':','_')+'/hfpag/source'
        paths=run('bluealsa-cli','list-pcms')
        pcm=next((l.strip() for l in (paths or '').splitlines() if l.strip().startswith('/org/bluealsa/') and l.strip().endswith(suffix)),None)
        print('指定耳机录音通道','查询失败' if paths is None else '已出现' if pcm else '未出现')
        if pcm:
            info=run('bluealsa-cli','info',pcm) or ''
            fields=[l.strip() for l in info.splitlines() if re.match(r'^(Selected codec|Running|Sampling|Rate):',l.strip(),re.I)]
            print('通道信息',' | '.join(fields) or '未读到编码')
    except (OSError,ValueError,KeyError,TypeError): print('未读到已选耳机配置')
    started=run('systemctl','show','bluealsa','-p','ActiveEnterTimestamp','--value')
    stamp=run('date','-d',started,'+%s') if started else None
    import time
    since='@'+str(max(int(time.time())-900,int(stamp))) if stamp and stamp.isdigit() else '-15 min'
    journal=run('journalctl','-b','-u','bluealsa','-u','duck-echo','--since',since,'-o','short-iso','--no-pager','-n','600')
    keep=r'stalled|bluetooth (link settle|capture|voice channel|microphone)|couldn.t send|sco|codec|capture ended|capture unavailable|msbc|transport.*(fail|error)'
    lines=[re.sub(r'(?:[A-F0-9]{2}[:_]){5}[A-F0-9]{2}','[设备]',l,flags=re.I)[:210] for l in (journal or '').splitlines() if re.search(keep,l,re.I)]
    print('本次 BlueALSA 启动后的收音日志（最多 15 分钟）' if since.startswith('@') else '最近 15 分钟收音日志')
    print(*(lines[-14:] or ['未读到匹配日志']),sep='\n')
check()
'''
if __name__=='__main__':
    print('2 秒后只读检查补丁、耳机通道及日志，无需按键，不录音',flush=True)
    time.sleep(2)
    code='import base64;exec(base64.b64decode('+repr(base64.b64encode(REMOTE.encode()))+'))'
    sys.exit(subprocess.call(SSH+['-t',HOST,shlex.join(['sudo','/usr/bin/python3','-IB','-c',code,SHA])]))
