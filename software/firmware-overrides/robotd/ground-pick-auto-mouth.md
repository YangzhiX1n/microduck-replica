# 飞特 HD-1910 捡取动作自动开合嘴

本补丁在 `robotd` 的 `ground_pick` 动作中控制嘴部开合，适用于模型目录 `b14e3a8b56ddbb8d2d831e727774a168` 下的 `policy.onnx`。实体手柄和 Studio 触发同一个技能时共用该逻辑。模型及手柄映射无需修改。

动作先在起始姿态张嘴至 75%，等待 0.30 秒。模型相位到达 0.375 时合嘴，利用低位停顿完成开合。抬头期间保持闭合，动作结束后恢复普通嘴部控制。张嘴幅度和等待时间是待实机核验的初值。[模型清单](https://github.com/kissqy/Microduck-kissqy/blob/main/microduck-hd1910/firmware/policies/ground_pick/manifest.json) · [训练相位定义](https://github.com/pollen-robotics/microduck_rl/blob/8d0db74916a4f833d1d9b95d6a1d7f4d13b9d5ec/src/mjlab_microduck/tasks/microduck_ground_pick_env_cfg.py#L96-L111)

## 源码基线与验证

补丁在公开的 [飞特源码分支](https://github.com/fanhao375/microduck/tree/feetech) 上通过正向和反向应用检查。检查时的原始 Git blob 如下。

| 文件 | Git blob |
| --- | --- |
| `robotd/src/control.rs` | `a02ec53e517bc30e0993b2a68760266d36147043` |
| `robotd/src/main.rs` | `43ac2976bb67dfa59199e63276d6c2c9b71077f5` |

在匹配的控制源码树中运行以下命令。第一步失败时先核对源码版本和应用冲突。

```sh
git apply --check /path/to/ground-pick-auto-mouth.patch
git apply /path/to/ground-pick-auto-mouth.patch
cargo test --locked -p robotd hd1910_pick_opens_at_rest_and_closes_before_lifting
```

本补丁尚未编译、运行单元测试或部署。实机 `replica-imu-verify-control.48` 对应的源码提交当前无法从公开仓库读取，发布前仍需按该构建的源码移植并验证。接回舵机后确认空手动作顺序为先张嘴、再低头、在低位合嘴、最后抬头。
