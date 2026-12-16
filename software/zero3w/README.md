# Radxa ZERO 3W 开发进度

2026-12-16 · 1 GB · 飞特 HD-1910 · Studio 2026.12.9 · control.69（0.23.2）。本分支保存独立开发成果，适用范围为这一套硬件与模型组合。上游基线 b640454。

| 模块 | 本轮成果 | 验证边界 |
| --- | --- | --- |
| [身体模式、Start、蓝牙与 R3](../firmware-overrides/hd1910/README.md) | 独立站立模型适配，倒地起身，蓝牙收音与复读 | 此前操作者已做实机和重启复测 |
| [手柄](padd/) | 组合键释放时阻止误触，修正 L3 头模式右杆方向，降低左杆前后操作时的转头灵敏度 | 已部署，右杆方向已确认。最新角度与手感待实测 |
| [J6 测距](j6/) 和 [Studio 刷新](../studio/docs/tof-band-refresh.md) | C1 扩展板 J6 上的 VL53L5CX，开漏软件 I²C，8×8，目标 5 Hz | Studio 读到真实帧，冷启动恢复待确认 |
| [捡取](pick/) | LT + 十字下和 Studio 共用 ground_pick，按相位自动控制 34 号嘴部关节 | 已部署，15 个关节反馈和 IMU 就绪。实际开度、闭合时机和夹取效果待实测 |
| [只读工作台](workbench/README.md) | 合成 WebRTC、录像分析、橙球定位、纸团候选、Agnes 插件和离线预演 | 在电脑上做过离线联调，尚未部署到 3W，不执行自动捡取 |

## 运行逻辑

- 手柄使用组合键时，释放修饰键后仍抑制第二个键的单键动作，直到该键释放。仅在头模式将左杆转头限制为 ±60°，水平死区随前后偏量从 15% 增至 25%。剩余行程归一为 u 后按 0.4u + 0.6u² 映射。两路俯仰合计最多 30°。歪头指令最大 ±20°，现有 Walk 和 Stand 模型仍限于 ±0.31 rad（约 ±17.8°）。这些是指令上限。
- 捡取移植自 A7Z dev7.2 的相位逻辑，保留 3W 串口、标定、模型和手动张嘴幅度。飞特 Walk 模式配合匹配的 14 路模型时，先站立 0.30 秒平滑张嘴至 75%，保持到 1.80 秒，在最低点用 0.20 秒合嘴，闭嘴抬头，约 3.10 秒后交还手动控制。按控制帧接管嘴部，避免手柄反复发送的零值覆盖。卸力、停止、复位会中止。保留 control.69 兼容标识供 Start 和 Studio 识别，部署版 revision 为 3w-control69-pick1-1a58e4a753eb。
- 测距程序仅适用已确认的 C1 J6、gpiochip3 线 20 和 11、地址 0x29。通过 systemd OpenFile 传入芯片描述符。[服务示例](j6/tofd.conf.example)使用示例路径。其他扩展板、内核和跳线须单独确认。J6 版不能替换其他接线的默认 tofd。

## 源码准备

需另备与主仓 [Studio 控制包](https://github.com/fanhao375/microduck-replica/blob/722faba834b3aba46ed41e6d17fcd16b2700a310/software/studio/deploy/controller_bundle.py) 对应的飞特 control.69 源码（79e1cb804a18683d3c34d9648b591c65b9d5aa72）、Python 3.11+、patch、Rust 与配套依赖。原始源码、ONNX 权重、设备私有文件和预编译程序不随补丁发布。保留各自许可。

在本目录执行下列命令。脚本在临时副本应用补丁，仅打印新源码目录。3w.json 是按键回归夹具。以 Linux ARM64 原生构建为例，其他平台请按运行时的交叉编译说明配置。

~~~sh
src=$(sh prepare.sh /path/to/control.69) && cd "$src" || exit 1
DUCK_REVISION=3w-control69-combo1-head2 cargo build --locked --release -p padd --bin padd-feetech
DUCK_REVISION=3w-control69-pick1-1a58e4a753eb cargo build --locked --release -p robotd --bin robotd
DUCK_REVISION=3w-j6-1 cargo build --locked --release -p tof --bin tofd
~~~

既有开发记录中手柄回归通过 131 项。捡取在模拟传感器和飞特接口下按 50 Hz 回放 155 帧，与同样站立等待时长的原技能对照，其他 14 路目标差小于 0.00001 rad。复现捡取专测需配置 ORT_DYLIB_PATH、ZERO3W_WALK、ZERO3W_STAND 和 ZERO3W_PICK，后面三项分别指向对应的 policy.onnx 文件。捡取模型 SHA-256 为 b14e3a8b56ddbb8d2d831e727774a168c8f5b00194e3e431ae7593a840498c69，周期 4.0 秒，结束相位 0.7。

~~~sh
cargo test --locked -p padd --bin padd-feetech
cargo test --locked -p robotd --bin robotd -- zero3w_pick --include-ignored --test-threads=1
~~~

本目录没有自动部署入口。实机维护先支稳机身、确认卸力和手柄回中，备份原程序及配置。切换主控时先暂停手柄服务，待主控就绪再恢复。保留现场标定，不直接套用其他设备的键表。下一步为手动捡取验收、手机只读观测台和实拍识别评估。
