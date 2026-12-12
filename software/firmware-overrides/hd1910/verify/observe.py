"""Read status only. No microphone samples, motion RPCs or configuration writes."""
import json
import socket
import subprocess
import time


def status():
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(2)
        client.connect('/run/duck-echo/control.sock')
        client.sendall(b'{"method":"status"}\n')
        with client.makefile('rb') as fp:
            reply = json.loads(fp.readline(65536))
        if not reply.get('ok'):
            raise ValueError('语音服务不可用')
        return reply['status']


def check():
    print('2 秒后只读检查，手柄已连接，先关闭监听与自测')
    time.sleep(2)
    for name in ['padd','robotd','bluetooth','bluealsa','duck-echo','microduck-r3']:
        def query(action):
            return subprocess.run(['systemctl',action,name],capture_output=True,
                                  text=True,timeout=5).stdout.strip()
        print(name,query('is-active'),query('is-enabled'))
    if any(status().get(k) for k in ['self_test','music','listening']):
        raise ValueError('请先退出自测、音乐和监听')
    steps = [('长按 1 秒后松开',False,False), ('短按开启监听',True,False),
             ('长按 1 秒开启复读',True,True), ('短按关闭监听',False,False),
             ('短按重新监听',True,False), ('短按关闭监听',False,False)]
    for hint, listening, echo in steps:
        print('2 秒后'+hint)
        time.sleep(2)
        print('🟢 '+hint)
        start = time.monotonic()
        while True:
            d = status()
            ready = not listening or d.get('capture_state') == 'active'
            match = (d['listening'],d['echo']) == (listening, echo)
            elapsed = time.monotonic()-start
            if (match and ready and elapsed >= 3) or elapsed > 20:
                break
            time.sleep(.25)
        print('状态符合' if match and ready else '未达预期', '监听',d['listening'],
              '复读',d['echo'],'来源',d.get('microphone_source'),'收音',d.get('capture_state'))
        if not (match and ready):
            break


if __name__ == '__main__':
    try:
        check()
    finally:
        print('采样结束。若监听仍开启，请在 Studio 关闭。')
