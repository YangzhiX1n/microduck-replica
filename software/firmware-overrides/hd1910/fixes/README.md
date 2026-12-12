# 按需安装与回退

从仓库根目录进入 `software/firmware-overrides/hd1910`。以下命令在电脑端执行，SSH 别名 `microduck` 由用户在本机配置，指向可使用 sudo 的 radxa 账户。首次连接先核对主机身份。目标机使用 Python 3.11 以上，电脑端使用 Python 3.9 以上。已安装现场版的设备请直接使用[验证工具](../verify/README.md)，不要叠装。

**先卸力、停止策略和语音自测、关闭监听。** 安装会重启相应服务。保持现场有人，验证动作时清空周边，异常立即卸力。安装前记录原选模及服务状态。控制器升级前先撤销本包，升级后重新比较构建和启动参数。

## 1. 身体模式与自动起身

1. 准备[原始 stand 教师目录](https://github.com/kissqy/Microduck-kissqy/tree/087a00e524ef41c5b37c4ac5961a4d1788da8ed8/microduck-hd1910/firmware/policies/stand)或含相同三个根文件的 ZIP。需要实际 ONNX，不能使用 Git LFS 指针。原文件为 policy.onnx、manifest.json、deployment-contract.json。组包只调整显示名称并附加 [runtime](deployment-runtime.json)。用新的输出文件名。
2. 在 Studio 先将**原始教师 ZIP**导入独立站立槽，保留原 Walk，保持卸力。仅需身体姿态而不需要起身及深蹲时，直接选用第二个包即可，跳过技能和转接器。

```sh
(cd stand && zip -j ../teacher.zip policy.onnx manifest.json deployment-contract.json)
python3 fixes/build_stand.py teacher.zip body.zip
ssh microduck 'python3 -u - register' < fixes/start_skill.py
```

3. 记录 register 输出的 DUCK_STAND_ID。它指向登记技能时的原始模型。保留该模型，另将 body.zip 导入并选作独立站立。状态命令需同一标识，否则无法判断已安装转接器是否一致。不要将示例文字当作 ID。

```sh
export DUCK_STAND_ID='替换为上一步的32位小写十六进制标识'
python3 fixes/start_trial.py status
python3 fixes/start_trial.py trial
```

4. trial 仅试用 Start，两次按键分别对应起身和进入 Walk。验证完卸力，再执行 undo 撤下临时版本。正式安装二选一。

```sh
python3 fixes/start_trial.py undo
python3 fixes/start_trial.py squat
```

- `squat` 常驻 Start 加 B 模式下拉深蹲，需要已有匹配的 crouch 技能。保留原技能，另登记 duck_squat_hold 和 duck_squat_rise。
- `persist` 常驻普通 Start，清理本包匹配的蹲起技能。仅需起身时用它替代上面的 squat。
- 本包仅适用于指定的 padd 可执行路径、参数和 control.69，出现冲突应停止。现场版文件与整理版可能字节不同，遇到“未知文件”请用原安装器撤回。
- 回退顺序为卸力后 `python3 fixes/start_trial.py remove`，再执行 `ssh microduck 'python3 -u - undo' < fixes/start_skill.py`，最后在 Studio 恢复原站立槽。不要移除其他人预先登记的同名技能。登记前的 TOML 备份留在目标机用户目录。

## 2. Xbox 轴映射（按需）

仅 Linux 输入正常而转向和扳机异常，且蓝牙手柄 vendor/product/version 逐项为 045e/0b13/0523 时使用。先检查 /sys/class/input/eventN/device/id。已有同名文件时不覆盖。

```sh
scp fixes/95-xbox-0523-test.conf microduck:~/
ssh -t microduck 'echo "2 秒后安装映射，请保持卸力"; sleep 2; d=/etc/systemd/system/padd.service.d; f=$d/95-xbox-0523-test.conf; sudo mkdir -p "$d" && sudo test ! -e "$f" && sudo install -m 644 ~/95-xbox-0523-test.conf "$f" && sudo systemctl daemon-reload && sudo systemctl restart padd'
```

回退时将本次安装的 .conf 改名为 .conf.disabled，再 daemon-reload 并重启 padd。只需要语音时无需安装此文件。

## 3. 蓝牙和监听

两项音频试用与 R3 服务可分开使用。先在 Studio 启用蓝牙录音组件。完整方案适用 arm64 trixie、bluez-alsa-utils 4.3.1-3 和默认 `-S -p hfp-ag`。请先解决连接问题，Connected=no 时试录无效。

**已有实测贡献包**时，在当前目录放置 bluealsa-airpods-fix.zip，不提交它。airpods.py 分别校验包内源码补丁和 ARM64 程序。按顺序执行，任一步失败先停止。

```sh
python3 fixes/airpods.py status
python3 fixes/airpods.py trial
python3 fixes/mic_fast.py trial
python3 verify/airpods_audio_check.py
```

试用中重新连接耳机，检查复读自测和语音口令。再停止自测、关闭监听，保持卸力。不要在试用和 full 之间重启系统。仅复制所需文件到新建的用户目录，以下 mkdir 若提示已存在，先核对之前的文件。

```sh
ssh microduck 'mkdir -m 700 ~/hd1910-voice'
scp fixes/voice_install.py fixes/r3.py fixes/microduck-r3.service microduck:~/hd1910-voice/
ssh -t microduck 'sudo /usr/bin/python3 -IBu ~/hd1910-voice/voice_install.py full'
```

- 只要监听联动时跳过两项 trial，把最后的 full 改为 r3，无需贡献包。保留官方 duck-echo 启动检查。为同步启动偏好，独立服务以 radxa 身份写入 Studio 的 voice-echo.json，初始设为关闭。
- full 要求本次试用的指纹与配置完全一致。安装后先验证 R3，再按正常关机流程重启并回读。不要同时运行旧版临时按键测试程序。
- 回退先关闭监听，再执行 `ssh -t microduck 'sudo /usr/bin/python3 -IBu ~/hd1910-voice/voice_install.py remove'`。若本次仍在试用，依次执行 `python3 fixes/mic_fast.py undo` 和 `python3 fixes/airpods.py undo`。已经重启则在撤销后正常重启恢复系统服务。卸载只处理匹配清单的文件，复读偏好需要时在 Studio 重选。未启用的校验版蓝牙程序可能仍保留在 /usr/local/lib。

### 只有源码时

在 [bluez-alsa v4.3.1](https://github.com/arkq/bluez-alsa/tree/v4.3.1) 干净源码根目录，按上游构建说明装好开发依赖。以下命令手动构建，PATCH 指向本目录的绝对路径。补丁来自贡献包，保留原差分，遵循对应上游许可。自编译产物可能有不同哈希，不能冒充实测二进制运行 full。可独立使用 R3 安装方式。

```sh
patch -p1 --dry-run < "$PATCH"
patch -p1 < "$PATCH"
autoreconf --install
./configure --prefix=/usr --sysconfdir=/etc --localstatedir=/var --enable-msbc
make -j2
```

应先在匹配系统检查 src/bluealsa。部署可将已审查的本机构建安装到独立的 /usr/local/lib 目录，用 bluealsa.service 的单独 drop-in 清空 ExecStart 并指定该绝对路径及原参数。保留 /usr/bin/bluealsa，撤销时仅移走自己的 drop-in，重新加载 systemd 后重启 bluealsa。本文未对自编译产物做硬件验收。
