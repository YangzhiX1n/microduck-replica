"""Read-only Studio scan diagnosis. Run on B card via ssh python3 -u -."""
import json, os, re, shutil, socket, subprocess, time
from pathlib import Path

def output(*args):
    try:
        return subprocess.run(args,capture_output=True,text=True,timeout=4).stdout.strip()
    except (OSError,subprocess.TimeoutExpired):
        return ''

def logs(keys=('语音蓝牙搜索','voice-bluetooth scan')):
    roots=[Path('/var/log/microduck-studio'),Path('/var/lib/microduck-studio/logs'),Path('/opt/microduck/software/releases/2026.12.9/studio/logs')]
    pid=output('systemctl','show','microduck-studio','-p','MainPID','--value')
    try:
        args=Path('/proc',pid,'cmdline').read_bytes().decode().split(chr(0))
        for i,a in enumerate(args):
            if a=='--log-dir' or a.startswith('--log-dir='):
                root=Path(a.split('=',1)[1] if '=' in a else args[i+1])
                roots.append(root if root.is_absolute() else Path('/proc',pid,'cwd')/root)
    except (IndexError,OSError): pass
    rows=[]
    for root in set(roots):
        try:
            for p in sorted(root.glob('studio-*.log'))[-2:]:
                with p.open('rb') as f:
                    f.seek(max(0,os.fstat(f.fileno()).st_size-512000))
                    rows.extend(f.read().decode(errors='replace').splitlines())
        except OSError: pass
    rows.extend(output('journalctl','-b','-u','microduck-studio','-n','180','--no-pager','-o','cat').splitlines())
    return [re.sub(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}','[设备]',r)[:320] for r in rows if any(key in r for key in keys)][-5:]

def query(path,msg):
    with socket.socket(socket.AF_UNIX) as c:
        c.settimeout(2)
        c.connect(path)
        c.sendall(json.dumps(msg).encode()+b'\n')
        with c.makefile('rb') as f: return json.loads(f.readline(1<<20))

def main():
    print('2 秒后只读检查最近搜索记录，无需按键或重新搜索')
    time.sleep(2)
    for u in ['microduck-studio','duck-echo','bluetooth','bluealsa']:
        print(u,output('systemctl','is-active',u) or '未知')
    print('bluealsa-cli',bool(shutil.which('bluealsa-cli')))
    try:
        r=query('/run/duck-echo/control.sock',{'method':'status'})
        print('语音接口',r.get('ok'),str(r.get('error',''))[:90])
    except Exception as e: print('语音接口异常',str(e)[:85])
    try:
        b=query('/run/robotd.sock',dict(jsonrpc='2.0',id=1,method='robot.busStatus',params={}))['result']
        print('当前策略启用',b['policy_enabled'],'上力',b['native']['torque_enabled'])
    except Exception as e: print('状态未知',str(e)[:85])
    print('适配器',re.findall(r'(?:Powered|Discovering): (?:yes|no)',output('bluetoothctl','show')) or '未读到')
    print('近 3 分钟蓝牙命令超时数',sum('tx timeout' in l and 'hci' in l.lower() for l in output('journalctl','-k','--since','-3 min','-q','--no-pager').splitlines()))
    print('最近搜索记录')
    print(*logs() or ['没有读到搜索记录，请截取 Studio 页面提示'],sep='\n')

if __name__=='__main__': main()
