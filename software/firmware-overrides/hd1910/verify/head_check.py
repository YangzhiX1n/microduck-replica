"""Read-only Y-mode measurement. Run via ssh python3 -u -."""
import json, math, socket, statistics, time
from pathlib import Path

def measure(stream,axis):
    values=[]
    for _ in range(80):
        line=stream.readline(1<<20)
        if not line:
            raise ValueError('状态流已断开')
        packet=json.loads(line)
        if 'error' in packet:
            raise ValueError(str(packet['error'])[:120])
        if packet.get('method')!='robot.state':
            continue
        s=packet['params']
        a=s['safety']
        if any(a[k] for k in ('fallen','limp','picked_up')) or s['policy'] not in ('stand','walk'):
            raise ValueError('请回中，检查站姿和策略 '+str(s['policy']))
        values.append((s['t_ns'],s['policy'],s['targets'][axis],s['joints'][axis]))
        if values[-1][0]-values[0][0]>=900000000:
            break
    if len(values)<6 or values[-1][0]-values[0][0]<900000000:
        raise ValueError('有效帧不足')
    return [math.degrees(statistics.median(r[i] for r in values)) for i in (2,3)],set(r[1] for r in values)

def read(axis):
    with socket.socket(socket.AF_UNIX) as c:
        c.settimeout(2)
        c.connect('/run/robotd.sock')
        c.sendall(b'{"jsonrpc":"2.0","method":"robot.subscribe","params":{"hz":20},"id":1}\n')
        with c.makefile('rb') as f:
            return measure(f,axis)

def main():
    print('只读采样。请先进入 Walk 并站稳，当前应为普通行走模式。异常立即回中、卸力。')
    print('2 秒后检查状态，不要操作')
    time.sleep(2)
    read(5)
    try:
        conf=json.loads(Path('/etc/robot/feetech-ft5/pad-settings.json').read_text())
        print('手柄配置 head_rad',conf.get('head_rad'),'嘴部百分比',conf.get('mouth_percent'))
    except (OSError,ValueError):
        print('未读到手柄配置')
    print('2 秒后按 Y 进入头模式，已经进入则保持')
    time.sleep(2)
    print('🟢 现在进入头模式，摇杆保持回中。先小幅试，确认方向正确后再继续，勿顶住机械限位。')
    time.sleep(3)
    for i,label,stick,dirs in [(7,'转头','左','左右'),(6,'点头','左','上下'),(8,'歪头','右','左右'),(5,'颈部俯仰','右','上下')]:
        pair=[]
        modes=set()
        for direction in dirs:
            prompt=stick+'摇杆向'+direction
            print('2 秒后'+prompt+'，两侧用相同幅度')
            time.sleep(2)
            print('🟢 '+prompt+'，2 秒后回中')
            t=time.monotonic()
            time.sleep(.75)
            data,pol=read(i)
            time.sleep(max(0,t+2-time.monotonic()))
            print('🔵 回中')
            pair.append(data)
            modes.update(pol)
        print(label,'/'.join(sorted(modes)), '目标 / 实际总行程',*(f'{abs(a-b):.1f}°' for a,b in zip(*pair)))
    print('采样结束，仍在头模式。')

if __name__=='__main__':
    try:
        main()
    except (Exception,KeyboardInterrupt) as e:
        print('停止采样，请回中。',str(e)[:125])
