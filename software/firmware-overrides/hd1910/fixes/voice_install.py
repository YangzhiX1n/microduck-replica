"""On-device installer for new machines. Keep both voice-guard inputs intact."""
from pathlib import Path
import argparse
import hashlib
import os
import subprocess
import time

HERE = Path(__file__).resolve().parent
LIB = Path('/usr/local/lib/microduck-voice-fix')
ETC = Path('/etc/systemd/system')
UNIT = ETC/'microduck-r3.service'
BT = ETC/'bluealsa.service.d/95-microduck-airpods.conf'
MIC = ETC/'duck-echo.service.d/97-duck-mic-fast.conf'
BASE = Path('/opt/microduck/software/releases/2026.12.9/duck-echo')
BINARY = Path('/usr/local/lib/microduck-airpods-50319f71c2f0/bluealsa')
FAST = Path('/run/duck-mic-fast-69.py')
BT_HASH = '50319f71c2f06e132253bb3cf507fd29e6ff6e0b284461ffc905bbc7af647fda'
MIC_HASH = 'b4d377f58dce3771d3ffe53a397a465f9e686b61d65328318f9400dc98042103'


def require(condition, error):
    if not condition:
        raise ValueError(error)


def ctl(*args):
    return subprocess.check_output(['systemctl', *args], text=True, timeout=40).strip()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pause(message):
    print('2 秒后'+message, flush=True)
    time.sleep(2)


def plan(full):
    files = {LIB/'r3.py': (HERE/'r3.py').read_bytes(), UNIT: (HERE/UNIT.name).read_bytes()}
    if full:
        require(digest(BINARY) == BT_HASH and digest(FAST) == MIC_HASH, '试用补丁不匹配')
        pid = ctl('show', 'bluealsa', '-p', 'MainPID', '--value')
        require(digest(Path('/proc', pid, 'exe')) == BT_HASH, '当前蓝牙服务不符')
        files[LIB/'continuous_audio.py'] = FAST.read_bytes()
        files[BT] = f'[Service]\nExecStart=\nExecStart={BINARY} -S -p hfp-ag\n'.encode()
        files[MIC] = f'[Service]\nBindReadOnlyPaths={LIB}/continuous_audio.py:{BASE}/continuous_audio.py\n'.encode()
        for path in [BT, MIC]:
            trial = Path('/run/systemd/system')/path.relative_to(ETC)
            require(trial.read_bytes() == files[path].replace(
                str(LIB/'continuous_audio.py').encode(), str(FAST).encode()), '试用配置不同')
    return files


def install(full):
    require(Path('/opt/microduck/software/current/duck-echo').resolve() == BASE, '仅限 2026.12.9')
    files = plan(full)
    record = LIB/'installed.sha256'
    files[record] = ''.join(hashlib.sha256(data).hexdigest()+' '+str(p)+'\n'
                            for p, data in files.items()).encode()
    for path in [LIB, *files]:
        require(not path.exists() and not path.is_symlink(), '已有配置，未覆盖 '+str(path))
    pause('安装，须保持卸力、关闭监听与自测')
    created = []
    LIB.mkdir(mode=0o755)
    try:
        for path, data in files.items():
            path.parent.mkdir(exist_ok=True, parents=True)
            with path.open('xb') as output:
                created.append(path)
                output.write(data)
            path.chmod(0o644)
        ctl('daemon-reload')
        ctl('enable', '--now', UNIT.name)
        time.sleep(4)
        for name in ['duck-echo', UNIT.name] + (['bluealsa'] if full else []):
            require(ctl('is-active', name) == 'active', name+' 未运行')
        require(ctl('show', UNIT.name, '-p', 'NRestarts', '--value') == '0', 'R3 异常重启')
    except BaseException:
        if UNIT in created:
            subprocess.run(['systemctl', 'disable', '--now', UNIT.name], timeout=30)
        for path in reversed(created):
            path.unlink(missing_ok=True)
        LIB.rmdir()
        ctl('daemon-reload')
        raise
    print('已启用 R3。保留本次试用进程，重启后回读音频服务。')


def remove():
    record = LIB/'installed.sha256'
    require(not LIB.is_symlink() and not record.is_symlink(), '目录异常')
    files = {}
    for row in record.read_text().splitlines():
        checksum, path = row.split(' ', 1)
        files[Path(path)] = checksum
    core = {UNIT, LIB/'r3.py'}
    require(set(files) in (core, core | {MIC, BT, LIB/'continuous_audio.py'}), '安装清单异常')
    for path, checksum in files.items():
        require(not path.is_symlink() and digest(path) == checksum, '配置已改变 '+str(path))
    pause('停用 R3 并撤销本工具写入的文件')
    ctl('disable', '--now', UNIT.name)
    for path in files:
        path.unlink()
    record.unlink()
    ctl('daemon-reload')
    if not any(LIB.iterdir()):
        LIB.rmdir()
    print('常驻配置已撤销，临时音频配置随重启清除。复读偏好可从 Studio 恢复。')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['full', 'r3', 'remove'])
    args = parser.parse_args()
    require(os.geteuid() == 0, '请使用 sudo')
    pause('核对服务和安装记录')
    if args.action == 'remove':
        remove()
    else:
        install(args.action == 'full')
