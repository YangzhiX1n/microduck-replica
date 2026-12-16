# ZERO 3W 只读摄像头

目标为 ZERO 3W + HD-1910 的 Studio 2026.12.9。[入口](index.js) 封装 [CameraLink](camera-link.js)，保留原版 mediad 的信令和 WebRTC 握手。它仅在调用 start 时打开视频，不会启动板端服务或打开机器人控制接口。

~~~js
import {createCamera} from '/camera/index.js'
const camera = createCamera({video, onState})
camera.start(info) // Studio GET /api/camera 的 data 对象
// 离开预览或失去授权时调用 camera.stop()，卸载组件时调用 camera.dispose()
~~~

- 将专用 video 放在具有明确宽高的父容器内，父容器采用 position:relative 和 overflow:hidden。仅在 state 为 playing 时展示。录像、声音、摄像头采集权限和机器人动作均未接入。
- 只允许 power=on、source=camera、service_state=online；拒绝测试源、运行端标记模拟、未识别或多路来源。verified 固定为 false。真实摄像头与场景仍需操作人员查看确认。
- 信令固定走浏览器同源 /media-ws。视频与元数据在浏览器和 mediad 间直连，浏览器需要能通过局域网访问 3W。没有外部 STUN 或 TURN 配置。唯一主动数据通道请求是 media.video。
- width 和 height 表示视频原始宽高。metadata.rotate 由媒体端给出，按顺时针角度 0、90、180、270 对页面显示旋转一次；metadata 为空时暂按原始方向显示。displayWidth 和 displayHeight 反映旋正后的像素尺寸。CSS 变换不会改变原始视频像素，后续图像推理也要按同一几何关系处理。不可凭机型写死 90°。
- 首选浏览器呈现帧回调，缺失时按总帧数减掉丢弃帧判断。纯播放时钟推进不会触发 playing。沿用上游 10 秒视频超时与每秒检查，信令断线、视频结束和超时均清理会话。这个看门狗只适合界面预览，无法作为运动控制的新鲜度判断。

## 复现

在本目录执行以下命令。浏览器测试使用Playwright 及其 Chromium，独立测试不会访问 3W，也不需要摄像头。

~~~sh
node --test tests/camera.test.mjs
node tests/browser.cjs
~~~

[8 项用例](tests/camera.test.mjs)覆盖配置、模拟源、失帧、断线、元数据、只读通道和会话清理等。[浏览器测试](tests/browser.cjs)在同一页面使用两个真实 WebRTC 端点，信令在内存中转发。[测试发送端](tests/producer.js)使用 canvas 合成 320 × 240 图像，验证正常播放、90° 旋转、尺寸变化、音频关闭与停止后清理。该夹具为验证成功路径而模拟普通来源元数据，画面明确标为 SYNTHETIC。模拟源标记的拒绝逻辑另有专门测试。套接字代理、实机编码器、路由可达性和实际安装角度须另行核验。

## 署名与来源

[fanhao375/microduck-replica 的 Studio CameraLink](https://github.com/fanhao375/microduck-replica/blob/722faba834b3aba46ed41e6d17fcd16b2700a310/software/studio/web/camera-link.js) 适用 [Apache License 2.0](LICENSE)。本目录中 camera-link.js 未作改动，与 12.9 解包文件和对应源码逐字节相同。SHA-256 为 ba9652e0b000f01233abc0c76638cddc5092625af1b6e71db15ab20ff74c0789。方向显示和测试源判断参照同版本 [sensors.js](https://github.com/fanhao375/microduck-replica/blob/722faba834b3aba46ed41e6d17fcd16b2700a310/software/studio/web/sensors.js#L216-L294)。控制台由复刻仓维护者开发，与 Pollen Robotics 无隶属关系。
