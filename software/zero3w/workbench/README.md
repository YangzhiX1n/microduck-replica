# ZERO 3W 只读工作台

可直接用浏览器打开 [index.html](index.html) 体验固定场景预演。合成视频和本地录像使用下面的本机服务。需要 Python 3.11+，建议使用桌面 Chrome。

~~~sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -IB live/server.py --demo --port 0 --browse
~~~

点「启动回放」→「打开预览」→「识别纸团」，也可切换「定位橙球」。断开后可以播放本地录像。按 Control+C 退出。合成画面配的是历史 control.43 测试样本，无法反映当前实机状态。详见[纸团回放](live/纸团回放.md)和[摄像头来源与许可](live/camera/README.md)。

本机服务只监听回环地址。只读 Studio 模式用 `--studio http://duck.local:8000` 代替 `--demo`，请换成自己的局域网地址。只在可信网络使用。该路径已用本地 Studio 2026.12.9 夹具联调，实际摄像头、网络和测距对齐待验收。工作台没有动作发送接口。

[Agnes 插件](microduck-3w/) 需要支持其 package.json 所列 API 和依赖的宿主。宿主另行安装并加载插件后，可用 `--agnes` 显示入口。由观测台打开本机 14177 端口的 Agnes 页面，向面板单向发送回放候选与过期状态，不转发视频或登录信息。独立回放无需 Agnes。

离线检查使用 Python 虚拟环境和 Node.js 24。浏览器附加测试另需 Playwright 与 Chromium。

~~~sh
python -IB live/tests/test_bridge.py
node --test live/tests/*.test.mjs validation/*.test.mjs live/camera/tests/camera.test.mjs
~~~
