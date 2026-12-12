"""Mac helper. No action on import. No robot commands."""
import hashlib, pathlib, shlex, subprocess, sys, time, zipfile
SHA='50319f71c2f06e132253bb3cf507fd29e6ff6e0b284461ffc905bbc7af647fda'
PATCH='1e22015a186e3ee0d7e9bd23bc453886e0c1fff4b05adf141c1c55a916d98dc4'
SSH=['ssh']
HOST='microduck'
REMOTE=r'''
import sys, time, hashlib, subprocess, platform, os
from pathlib import Path
action,digest,upload=sys.argv[1:]
unit='bluealsa.service'
drop=Path('/run/systemd/system/bluealsa.service.d/95-microduck-airpods.conf')
legacy=Path('/run/microduck-airpods/bluealsa')
binary=Path('/usr/local/lib/microduck-airpods-50319f71c2f0/bluealsa')
content=f'[Service]\nExecStart=\nExecStart={binary} -S -p hfp-ag\n'
def cmd(*args):
    return subprocess.check_output(args,text=True,timeout=20,stderr=subprocess.STDOUT).strip()
def require(ok,reason):
    if not ok: raise ValueError(reason)
def warn(msg):
    print('2 秒后'+msg,flush=True)
    time.sleep(2)
def running():
    pid=cmd('systemctl','show',unit,'-p','MainPID','--value')
    if not pid.isdigit() or pid=='0': return []
    return Path('/proc',pid,'cmdline').read_bytes().decode().strip('\0').split('\0')
def verify_process():
    pid=cmd('systemctl','show',unit,'-p','MainPID','--value')
    require(pid.isdigit() and pid!='0','BlueALSA 未启动')
    actual=hashlib.sha256(Path('/proc',pid,'exe').read_bytes()).hexdigest()
    require(actual==digest,'运行进程与修复包指纹不符')
    require(pid==cmd('systemctl','show',unit,'-p','MainPID','--value'),'校验过程中服务重启')
    print('已核实 BlueALSA 补丁进程',pid,'SHA256',actual[:12],flush=True)
def diagnostics(since=None):
    try:
        opts=['--since','@'+str(since)] if since else []
        out=cmd('journalctl','-b','-u',unit,'--no-pager','-o','short-iso','-n','200',*opts)
        import re
        lines=[re.sub(r'(?:[0-9a-f]{2}[:_]){5}[0-9a-f]{2}','[设备]',l,flags=re.I)
               for l in out.splitlines() if re.search(r'203/EXEC|failed at step|failed to (execute|locate|start)|permission denied|error while loading|symbol lookup|not found|invalid option|status=|failed with result|microduck-airpods/bluealsa|cannot execute',l,re.I)]
        for line in lines[-6:]: print(line[:230])
    except Exception as e:
        print('未读到启动日志',str(e)[:80])
def noexec(path):
    return bool(os.statvfs(path).f_flag & os.ST_NOEXEC)
def reload_audio():
    cmd('systemctl','daemon-reload')
    cmd('systemctl','restart',unit)
    time.sleep(1)
    require(cmd('systemctl','is-active',unit)=='active','音频服务未就绪')
def undo():
    if drop.exists():
        require(not drop.is_symlink() and drop.read_text() in (content,content.replace(str(binary),str(legacy))),'已有不同配置，未撤销')
        drop.unlink()
    reload_audio()
    require(running()[:1]==['/usr/bin/bluealsa'],'请检查原服务启动参数')
    for path in (binary,legacy):
        if path.is_file() and not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest()==digest:
            path.unlink()
    print('已恢复系统 BlueALSA')
def main():
    if action=='undo':
        if not drop.exists():
            if binary.is_file() and not binary.is_symlink() and not binary.parent.is_symlink() and running()[:1]==['/usr/bin/bluealsa'] and hashlib.sha256(binary.read_bytes()).hexdigest()==digest:
                warn('删除未启用的试用文件')
                binary.unlink()
            print('没有临时配置')
            return
        warn('恢复原蓝牙音频服务')
        undo()
        return
    arch=platform.machine()
    osver=platform.freedesktop_os_release()
    print('系统',arch,osver.get('PRETTY_NAME'))
    try:
        version=cmd('dpkg-query','-W','-f='+'$'+'{Status} '+'$'+'{Version}','bluez-alsa-utils')
    except subprocess.CalledProcessError:
        raise ValueError('请先到 Studio 麦克风页安装蓝牙录音组件')
    args=running()
    print('BlueALSA',version,'启动参数',' '.join(args) or '未运行')
    print('/run 禁止执行',noexec('/run'))
    diagnostics()
    if action=='status':
        r=subprocess.run(['bluealsa-cli','list-pcms'],capture_output=True,text=True,timeout=5)
        print('SCO 录音通道',('已出现' if '/hfpag/source' in r.stdout.lower() else '未出现') if not r.returncode else '查询失败')
        return
    require(arch=='aarch64' and osver.get('VERSION_CODENAME')=='trixie'
            and version=='install ok installed 4.3.1-3','与本机补丁适配条件不符')
    if drop.exists() and drop.read_text()==content and args[:1]==[str(binary)]:
        verify_process()
        print('临时补丁已运行')
        return
    require(args==['/usr/bin/bluealsa','-S','-p','hfp-ag'],'需先在 Studio 启用标准蓝牙录音组件')
    require(not drop.is_symlink() and not drop.exists() and not binary.is_symlink()
            and not binary.parent.is_symlink(),'已有其他配置，未覆盖')
    with open(upload,'rb') as f:
        data=f.read(800000)
    require(hashlib.sha256(data).hexdigest()==digest,'传输校验失败')
    warn('临时切换蓝牙音频服务，请保持卸力、关闭监听')
    drop.parent.mkdir(parents=True,exist_ok=True)
    binary.parent.mkdir(mode=0o755,parents=True,exist_ok=True)
    st=binary.parent.stat()
    require(st.st_uid==0 and not st.st_mode & 0o022,'试用目录权限异常')
    require(not noexec(binary.parent),'试用目录禁止执行，未改动服务')
    if not binary.exists():
        with binary.open('xb') as f: f.write(data)
    require(binary.is_file() and binary.stat().st_uid==0 and not binary.stat().st_mode & 0o022
            and hashlib.sha256(binary.read_bytes()).hexdigest()==digest,'已有其他程序，未覆盖')
    binary.chmod(0o755)
    started=int(time.time())
    try:
        with drop.open('x') as f: f.write(content)
        reload_audio()
        require(running()==[str(binary),'-S','-p','hfp-ag'],'程序路径不符')
        verify_process()
        print('临时补丁重启后撤销。已配对耳机可直接重新连接并复读自测。')
    except BaseException as exc:
        if isinstance(exc,subprocess.CalledProcessError):
            print('服务错误',str(exc.output or '')[:300])
        diagnostics(started)
        print('启动失败，尝试恢复原服务')
        if drop.exists() and drop.read_text()==content:
            undo()
        raise
try:
    main()
except Exception as e:
    sys.exit('停止 '+str(e)[:150])
'''
def payload():
    path=pathlib.Path('bluealsa-airpods-fix.zip')
    with zipfile.ZipFile(path) as z:
        for name,sha in [('bluealsa-4.3.1-airpods.patch',PATCH),('bluealsa',SHA)]:
            data=z.read('bluealsa-airpods-fix/'+name)
            if hashlib.sha256(data).hexdigest()!=sha: sys.exit('包校验失败 '+name)
    return data

def main(action):
    upload=''
    print('2 秒后'+('校验并上传试用文件' if action=='trial' else '连接机器鸭检查音频服务'),flush=True)
    time.sleep(2)
    if action=='trial':
        upload=subprocess.check_output(SSH+[HOST,'p=$(mktemp /tmp/duck-airpods.XXXXXXXX) && cat > "$p" && echo "$p"'],input=payload()).decode().strip()
        import re
        if not re.fullmatch(r'/tmp/duck-airpods\.[A-Za-z0-9]{8}',upload): sys.exit('上传路径异常')
    args=['sudo']+['/usr/bin/python3','-IB','-c',REMOTE,action,SHA,upload]
    command=shlex.join(args)
    if upload:
        command="trap 'unlink "+upload+"' EXIT; "+command
    return subprocess.call(SSH+['-t',HOST,command])

if __name__=='__main__':
    if len(sys.argv)!=2 or sys.argv[1] not in ('trial','status','undo'):
        sys.exit('python3 airpods.py status | trial | undo')
    sys.exit(main(sys.argv[1]))
