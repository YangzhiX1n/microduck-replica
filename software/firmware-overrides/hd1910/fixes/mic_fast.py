"""Mac installer, temporary service-local overlay on the 2026.12.9 image."""
import sys,shlex,subprocess,time
EXTRA="""
# A gamepad can keep adapter-wide ACL counters busy indefinitely.
def _watch_headset():
    from microphone_inputs import bluetooth_ready
    previous = None
    while True:
        try:
            address = bluetooth_ready()['address']
        except Exception:
            address = None
        current = time.monotonic()
        if not previous or previous[0] != address or current-previous[2] > 3:
            since = current
        else:
            since = previous[1]
        previous = (address,since,current)
        _hfp_sample[0] = previous
        time.sleep(1.5)

_hfp_sample = [None]
def _mature(now):
    sample = _hfp_sample[0]
    return (sample and sample[0] and 0 <= now-sample[2] < 2.5
            and sample[2]-sample[1] >= 8)

"""
REMOTE=r'''
import subprocess,hashlib,time,sys,os
from pathlib import Path
unit='duck-echo.service'
drop=Path('/run/systemd/system/duck-echo.service.d/97-duck-mic-fast.conf')
copy=Path('/run/duck-mic-fast-69.py')
source=Path('/opt/microduck/software/releases/2026.12.9/duck-echo/continuous_audio.py')
conf=f'[Service]\nBindReadOnlyPaths={copy}:{source}\n'
sha='5f9a09e90bc5438f4796a59f32c913b0b1e086c001df05ee011f4acc57dfff04'
def patched(raw):
    if hashlib.sha256(raw).hexdigest()!=sha: raise ValueError('语音版本不匹配')
    text=raw.decode().replace('def bt_link_wait(',EXTRA+'def bt_link_wait(')
    text=text.replace('        value = quiet_for()',"""        if _mature(clock()): return 'hfp-ready', clock() - start
        value = quiet_for()""")
    text=text.replace('    def _capture_loop(self):',"""    def _capture_loop(self):
        threading.Thread(target=_watch_headset,daemon=True).start()""")
    compile(text,str(source),'exec')
    return text.encode()
def ctl(*args):
    return subprocess.check_output(['systemctl',*args],timeout=25,text=True).strip()
def live():
    pid=ctl('show',unit,'-p','MainPID','--value')
    if not pid.isdigit() or pid=='0': raise ValueError('语音服务未运行')
    cmd=Path('/proc',pid,'cmdline').read_bytes().decode().split(chr(0))
    if not any(Path(a).name=='duck_echo.py' and Path(a).resolve().parent==source.parent for a in cmd):
        raise ValueError('语音服务路径与镜像不一致')
    return Path('/proc',pid,'root',str(source).lstrip('/')).read_bytes()
def restart():
    ctl('daemon-reload')
    ctl('restart',unit)
    time.sleep(3)
    if ctl('is-active',unit)!='active': raise ValueError('语音服务未启动')
def main(action):
    if action=='status':
        print('运行中快速收音配置',copy.is_file() and live()==copy.read_bytes())
        log=subprocess.run(['journalctl','-b','-u',unit,'-n','200','--no-pager','-o','cat'],capture_output=True,text=True)
        for l in [l for l in log.stdout.splitlines() if 'Bluetooth link settle before capture:' in l][-4:]:
            print(l[-110:])
        return
    if drop.is_symlink() or copy.is_symlink() or (drop.exists() and drop.read_text()!=conf):
        raise ValueError('存在不同配置')
    if action=='undo':
        if not drop.exists(): return
        drop.unlink()
        restart()
        copy.unlink(missing_ok=True)
        print('已撤销快速收音')
        return
    raw=source.read_bytes()
    new=patched(raw)
    if drop.exists() and live()==new:
        print('已启用')
        return
    if live()!=raw or drop.exists() or copy.exists(): raise ValueError('已有覆盖，停止')
    drop.parent.mkdir(parents=True,exist_ok=True)
    with copy.open('xb') as f: f.write(new)
    copy.chmod(0o644)
    with drop.open('x') as f: f.write(conf)
    try:
        restart()
        if live()!=new: raise ValueError('覆盖未生效')
        print('快速收音试用已启动，重启后撤销')
    except BaseException:
        main('undo')
        raise
try:
    main(sys.argv[1])
except Exception as e:
    sys.exit('停止 '+str(e)[:160])
'''
if __name__=='__main__':
    if len(sys.argv)!=2 or sys.argv[1] not in ('trial','undo','status'):
        sys.exit('python3 mic_fast.py trial | status | undo')
    print('2 秒后'+('只读检查收音日志' if sys.argv[1]=='status' else '切换语音配置并重启语音服务，请先关闭监听、保持卸力'),flush=True)
    time.sleep(2)
    args=['sudo','/usr/bin/python3','-IB','-c','EXTRA='+repr(EXTRA)+'\n'+REMOTE,sys.argv[1]]
    sys.exit(subprocess.call(['ssh','-t','microduck',shlex.join(args)]))
