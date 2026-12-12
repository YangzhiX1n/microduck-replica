# 回归与实机验收

从 software/firmware-overrides/hd1910 执行。修复文件在 [fixes](../fixes/README.md)。本目录不安装服务。实机检查工具只查询状态，操作手柄、说出口令或运行自测会产生真实动作或收音，须有人在场。实时输出仅保留相关字段，分享日志前再核对设备标识。

## 离线测试

```sh
python3 -B verify/run.py
```

使用标准库、临时目录和合成状态，不连接 SSH 或机器人。覆盖教师包校验、Start 状态分流、已有控制的保留、技能登记与撤销、回中起立、输入丢失、按键边界、提示音选择、监听联动、HFP 就绪条件、安装失败回退。测试不包含实际运动、语音识别或声学效果。

## 实机检查

| 项目 | 命令 | 预期 |
| --- | --- | --- |
| 身体与起身配置 | `python3 fixes/start_trial.py status` | 核对模型标识、常驻版本、stand_test、蹲起技能和实际 padd 参数 |
| 起身后 Walk | `ssh microduck 'python3 -u -' < verify/walk_check.py` | 站稳后按提示操作，区分接管、HOME 拒绝和随后跌倒 |
| B 深蹲 | `python3 fixes/start_trial.py guide` | 本地倒计时，先回中再下拉并保持，回中平稳站起，再按 B 恢复行走 |
| Y 头模式 | `ssh microduck 'python3 -u -' < verify/head_check.py` | 四轴目标与反馈跟随，回中恢复 |
| 停步记录 | `python3 fixes/start_trial.py stop` | 原始 JSONL 仅留本机，按时间对照策略与目标变化 |
| 蓝牙扫描 | `ssh microduck 'python3 -u -' < verify/airpods_scan_check.py` | 查看卸力条件、服务和扫描日志 |
| 蓝牙收音 | `python3 verify/airpods_audio_check.py` | 已连接，指定设备出现 HFP source，核对实际进程指纹和 mSBC 日志 |
| R3 联动 | `ssh microduck 'python3 -u -' < verify/observe.py` | 依次测试关闭时长按、开监听、开启复读、关闭两者、重新监听、关闭监听 |

首次验证 Start 应在稳定平面、周围清空且能立即卸力的条件下进行。倒地静止按一次 Start，观察起身和 held。站稳后第二次进入行走。不要为了验收主动摔机。异常时先卸力，Ctrl+C 只停止观察。检查过渡时可用 `python3 fixes/start_trial.py log`。

R3 观察器只核对状态，关闭时忽略长按还需确认实际按键日志。监听时应显示 bluetooth 与 active，板载降级不算耳机通过。另测持续按住不重复、chirp/coo 各一次、普通语句与口令、手柄断连重连、Studio 关闭监听。自测或音乐模式期间不应接管。重启后确认常驻服务、映射与模型仍在，监听和复读均关闭。若使用了原生节点，独立服务会让出按键，不能据其 active 状态判定已接管。

## 证据范围

2026-12-13 操作者确认原现场版本复测通过。整理版回归在电脑端完成。蓝牙差分在 BlueALSA v4.3.1 的 hci.c 和 sco-msbc.c 上通过 dry-run。用原始教师包重建时，最终包内 manifest、contract、runtime 和 ONNX 均与现场包逐字节一致。压缩时间戳不作为比较条件。
