# Phase 1 进展报告：GNU Radio 5G IQ Broker

报告日期：2026-05-13

工作目录：`/home/jenny/USRP`

## 1. 项目目标

本阶段目标是搭建一个分阶段演进的 5G IQ 信道研究平台。Phase 1 的重点是先完成纯软件链路，让 GNU Radio 能够稳定接管 gNB 与 UE 之间的 IQ 流，并在这个 IQ 流上注入可控信道损伤，为后续多 UE、复杂信道、硬件/USRP 阶段打基础。

Phase 1 目标架构如下：

```text
Open5GS 5GC
  |
srsRAN Project gNB
  |
ZMQ IQ
  |
GNU Radio IQ Broker
  |
ZMQ IQ
  |
srsUE
```

Phase 1 的具体目标：

- 验证 GNU Radio 能稳定接管 gNB 和 UE 之间的 IQ 流。
- 支持 DL/UL path loss 控制。
- 支持 DL/UL AWGN 噪声注入。
- 支持 DL/UL sample delay 插入。
- 支持 DL/UL CFO 频偏注入。
- 支持 IQ capture，保存原始/损伤后 IQ 样本。
- 采集 attach、RRC、PDU、ping、SNR、SINR、CRC 等指标。
- 为后续多 UE path-loss asymmetry、复杂信道建模和硬件阶段做准备。

## 2. 当前整体进展

Phase 1 目前已经从“能否 attach”推进到“稳定 baseline + 可控信道损伤 + 自动 sweep + 指标采集 + IQ capture”。

当前 live baseline 状态：

- gNB 正在运行。
- 带 IQ capture 能力的 GNU Radio ZMQ broker 正在运行。
- srsUE 正在运行。
- ZMQ 端口 `2000/2001/2100/2101` 均已建立连接。
- UE 已完成 Random Access、RRC Connected、PDU Session Establishment。
- UE 获得 IP：`10.45.1.2`。
- 最新验证中，UE 在 `ue1` netns 内 ping `10.45.1.1` 为 `0%` 丢包。

最新状态验证文件：`5g_phase1/results/post_iq_capture.csv`

最新验证结果摘要：

```text
label=post-iq-capture
path_loss_db=0
dl_noise_voltage=0
ul_noise_voltage=0
dl_delay_samples=0
ul_delay_samples=0
dl_cfo_hz=0
ul_cfo_hz=0
ping_ok=True
ping_loss_pct=0.0
ue_ip=10.45.1.2
snr_avg=69.646875
crc_bad=0/31
```

## 3. 环境与组件

工作区路径：

```text
/home/jenny/USRP
```

主要代码库：

```text
/home/jenny/USRP/srsRAN_Project
/home/jenny/USRP/srsRAN_4G
```

Open5GS / Docker：

```text
Docker version: 29.1.3
Open5GS container: open5gs_5gc
Open5GS image: docker-5gc
Open5GS IP: 10.53.1.2
Docker network: docker_ran
Docker subnet: 10.53.1.0/24
Docker gateway / gNB bind IP: 10.53.1.1
Docker mirror config: /etc/docker/daemon.json
```

GNU Radio：

```text
GNU Radio: 3.10.9.2
verified modules: gnuradio.gr, gnuradio.blocks, gnuradio.zeromq, gnuradio.analog
verified blocks: noise_source_c, add_cc, add_vcc, multiply_const_cc, delay, rotator_cc, copy, file_sink
```

## 4. 当前稳定 baseline 参数

一开始尝试过 10 MHz / 11.52 Msps / 52 PRB，但 srsUE 只能建立 ZMQ 连接，无法稳定 attach。后续切换到官方 srsUE 兼容的 20 MHz / 23.04 Msps 配置后，baseline 稳定成功。

gNB：

```text
binary: /home/jenny/USRP/srsRAN_Project/build/apps/gnb/gnb
config: /home/jenny/USRP/srsRAN_Project/build/apps/gnb/gnb_zmq.yaml
version: srsRAN 5G gNB 25.10.0 (4bf1543936)
band: n3
dl_arfcn: 368500
SSB ARFCN: 368410
bandwidth: 20 MHz
sample rate: 23.04 Msps
common_scs: 15 kHz
coreset0_index: 12
ss0_index: 0
prach_config_index: 1
AMF: 10.53.1.2
bind address: 10.53.1.1
```

srsUE：

```text
binary: /home/jenny/USRP/srsRAN_4G/build/srsue/src/srsue
config: /home/jenny/USRP/srsRAN_4G/build/srsue/src/ue1_zmq.conf
RF plugin: libsrsran_rf_zmq.so
srate: 23.04e6
base_srate: 23.04e6
NR band: 3
max_nof_prb: 106
nof_prb: 106
UE netns: ue1
UE tunnel: tun_srsue
PDU IP: 10.45.1.2
APN: srsapn
IMSI: 001010123456780
```

## 5. ZMQ 端口规划

| 链路 | 说明 | 端口 |
| --- | --- | --- |
| gNB DL IQ | broker 从 gNB TX 读取 | `tcp://127.0.0.1:2000` |
| gNB UL IQ | broker 写入 gNB RX | `tcp://127.0.0.1:2001` |
| UE1 DL IQ | broker 写入 UE1 RX | `tcp://127.0.0.1:2100` |
| UE1 UL IQ | broker 从 UE1 TX 读取 | `tcp://127.0.0.1:2101` |
| UE2 DL IQ | 预留 | `tcp://127.0.0.1:2200` |
| UE2 UL IQ | 预留 | `tcp://127.0.0.1:2201` |
| UE3 DL IQ | 预留 | `tcp://127.0.0.1:2300` |
| UE3 UL IQ | 预留 | `tcp://127.0.0.1:2301` |

broker 使用的 ZMQ 方向模式：

```text
source: zeromq.req_source(..., bind=False)
sink:   zeromq.rep_sink(..., bind=True)
```

## 6. 已经做了什么

### 6.1 Docker / Open5GS 基础环境

已完成：

- 修复 Docker 权限问题。
- 配置 Docker registry mirrors，解决 Docker Hub 拉取超时问题。
- 启动 Open5GS `5gc` 容器。
- 确认 gNB 能连接 AMF `10.53.1.2:38412`。

### 6.2 GNU Radio 环境

已完成：

- 安装 GNU Radio。
- 安装并验证 Python ZMQ/PyQt 相关依赖。
- 验证所需 GNU Radio Python API。
- 确定采用 headless Python flowgraph，而不是 GUI GRC。

### 6.3 20 MHz baseline

已完成：

- 将 gNB/UE 从失败的 10 MHz baseline 迁移到 20 MHz / 23.04 Msps baseline。
- 修复 gNB PRACH/CORESET0 配置。
- 验证 UE attach、RRC、PDU、ping。

成功标志：

```text
Random Access Complete
RRC Connected
PDU Session Establishment successful. IP: 10.45.1.2
ping 10.45.1.1: 0% packet loss
```

### 6.4 GNU Radio ZMQ Broker

核心文件：`phase1_zmq_broker_headless.py`

已实现能力：

- gNB 和 UE 之间的 ZMQ IQ 转发。
- UE1/UE2/UE3 端口预留。
- per-UE DL/UL path loss。
- per-UE DL/UL AWGN。
- per-UE DL/UL sample delay。
- per-UE DL/UL CFO。
- runtime control file，不重启 broker 即可改变信道参数。
- IQ capture taps，可抓取 raw/impair 后的 DL/UL IQ。

当前每个 UE 的信号链：

```text
DL: gNB DL source -> gain -> delay -> CFO -> AWGN add -> UE DL sink
UL: UE UL source -> gain -> delay -> CFO -> AWGN add -> gNB UL sink
```

多 UE 时，UL 分支使用 `blocks.add_vcc` 汇聚后送入 gNB UL sink。

### 6.5 runtime control file

控制文件路径：`5g_phase1/results/broker_control.txt`

当前 clean 状态：

```text
iq_capture=0
iq_capture_dir=5g_phase1/results/iq_capture
iq_capture_duration_seconds=0.05
iq_capture_prefix=baseline-0db
iq_capture_streams=ue1_dl_impair,ue1_ul_impair
ue1_dl_cfo_hz=0
ue1_dl_delay_samples=0
ue1_dl_noise_voltage=0
ue1_path_loss_db=0
ue1_ul_cfo_hz=0
ue1_ul_delay_samples=0
ue1_ul_noise_voltage=0
```

已支持控制项：

```text
ue1_path_loss_db
ue1_noise_voltage
ue1_dl_noise_voltage
ue1_ul_noise_voltage
ue1_delay_samples
ue1_dl_delay_samples
ue1_ul_delay_samples
ue1_cfo_hz
ue1_dl_cfo_hz
ue1_ul_cfo_hz
iq_capture
iq_capture_dir
iq_capture_duration_seconds
iq_capture_prefix
iq_capture_streams
```

### 6.6 指标采集

核心文件：`phase1_collect_metrics.py`

已实现：

- 解析 UE log。
- 解析 gNB log。
- 在 UE netns 内执行 ping。
- 输出 CSV。
- 使用 log byte offset 做每个实验点的隔离采样，避免旧日志污染新实验点。
- 记录 path loss、AWGN、delay、CFO 元数据。

主要采集字段：

```text
timestamp_utc, label, path_loss_db, dl_noise_voltage, ul_noise_voltage,
dl_delay_samples, ul_delay_samples, dl_cfo_hz, ul_cfo_hz,
ping_ok, ping_loss_pct, ping_rtt_avg_ms,
random_access_complete, rrc_connected, pdu_success, ue_ip,
snr_count, snr_avg, snr_min, snr_max,
crc_total, crc_bad,
gnb_sinr_count, gnb_sinr_avg, gnb_sinr_min, gnb_sinr_max
```

### 6.7 sweep 自动化脚本

已新增脚本：

```text
phase1_run_path_loss_sweep.py
phase1_run_awgn_sweep.py
phase1_run_delay_sweep.py
phase1_run_cfo_sweep.py
```

这些脚本会：

1. 写入 `5g_phase1/results/broker_control.txt`。
2. 等待信道状态 settle。
3. 记录 UE/gNB log 起始 byte offset。
4. 调用 `phase1_collect_metrics.py`。
5. 写入对应 CSV 结果文件。

重要设计：sweep 脚本会把无关信道旋钮清零，避免前一次实验的 AWGN/delay/CFO 残留影响下一次实验。

### 6.8 IQ capture

已新增脚本：`phase1_capture_iq.py`

IQ capture manifest：`5g_phase1/results/iq_capture_manifest.csv`

支持的 UE1 capture streams：

```text
ue1_dl_raw
ue1_dl_impair
ue1_ul_raw
ue1_ul_impair
```

IQ 文件格式：GNU Radio complex64 `.cfile`

注意：`23.04 Msps` 下单路 complex64 约 `184 MB/s`，因此 capture 被设计成短时触发，并设置默认最大时长，避免写爆磁盘。

## 7. 改了什么

### 7.1 新增/修改的 Phase 1 顶层文件

| 路径 | 作用 |
| --- | --- |
| `phase1_zmq_broker_headless.py` | GNU Radio headless ZMQ IQ broker，支持 path loss、AWGN、delay、CFO、IQ capture。 |
| `phase1_collect_metrics.py` | 采集 UE/gNB/ping 指标，输出 CSV。 |
| `phase1_run_path_loss_sweep.py` | path-loss sweep 自动化。 |
| `phase1_run_awgn_sweep.py` | AWGN sweep 自动化。 |
| `phase1_run_delay_sweep.py` | sample-delay sweep 自动化。 |
| `phase1_run_cfo_sweep.py` | CFO sweep 自动化。 |
| `phase1_capture_iq.py` | 触发短时 IQ capture，并写 manifest。 |
| `PHASE1_ZMQ_RUNBOOK.md` | 运行手册。 |
| `PHASE1_EXPERIMENT_SUMMARY.md` | 实验摘要。 |
| `PHASE1_PROGRESS_REPORT.md` | 本报告。 |

### 7.2 修改的配置文件

| 路径 | 改动 |
| --- | --- |
| `srsRAN_Project/build/apps/gnb/gnb_zmq.yaml` | 调整为稳定 20 MHz / 23.04 Msps ZMQ gNB baseline。 |
| `srsRAN_4G/build/srsue/src/ue1_zmq.conf` | 调整为 23.04 Msps / band 3 / 106 PRB 的 srsUE ZMQ baseline。 |
| `5g_phase1/results/broker_control.txt` | runtime 信道控制文件。 |

### 7.3 结果文件和数据文件

| 路径 | 内容 |
| --- | --- |
| `5g_phase1/results/path_loss_sweep_clean.csv` | clean path-loss sweep 结果。 |
| `5g_phase1/results/awgn_sweep_isolated.csv` | DL AWGN sensitivity 结果。 |
| `5g_phase1/results/delay_sweep_clean.csv` | DL sample-delay sweep 结果。 |
| `5g_phase1/results/cfo_sweep_clean.csv` | DL CFO sweep 结果。 |
| `5g_phase1/results/restored_baseline.csv` | 高噪声后恢复 baseline 的验证结果。 |
| `5g_phase1/results/updated_broker_baseline.csv` | delay/CFO broker 更新后的 baseline 验证。 |
| `5g_phase1/results/restored_after_delay.csv` | 大 delay 触发 release 后恢复 baseline 的验证结果。 |
| `5g_phase1/results/post_cfo_reset.csv` | CFO sweep 后清零恢复验证。 |
| `5g_phase1/results/capture_broker_baseline.csv` | capture-capable broker 启动后的 baseline 验证。 |
| `5g_phase1/results/post_iq_capture.csv` | IQ capture 后 baseline 验证。 |
| `5g_phase1/results/iq_capture_manifest.csv` | IQ capture 文件清单。 |
| `5g_phase1/results/iq_capture/20260513T075743Z_baseline-0db_ue1_dl_impair.cfile` | baseline DL impaired IQ capture。 |
| `5g_phase1/results/iq_capture/20260513T075743Z_baseline-0db_ue1_ul_impair.cfile` | baseline UL impaired IQ capture。 |

## 8. 实验结果

### 8.1 baseline attach / PDU / ping

结果：成功。

| 指标 | 数值 |
| --- | --- |
| 结果文件 | `5g_phase1/results/post_iq_capture.csv` |
| UE IP | `10.45.1.2` |
| ping loss | `0%` |
| ping RTT avg | `78.077 ms` |
| UE SNR avg | `69.646875 dB` |
| CRC bad | `0/31` |
| gNB SINR avg | `11.159774 dB` |

### 8.2 path-loss sweep

结果文件：`5g_phase1/results/path_loss_sweep_clean.csv`

测试点：`0, 5, 10, 15, 20, 25, 30 dB`

结果：

- 所有点 attach 稳定。
- 所有点 PDU 成功。
- 所有点 ping `0%` loss。
- UE SNR 仍在 `69.6..69.7 dB` 附近。

结论：纯 gain path loss 在当前软件环路里不会显著降低 UE SNR；要做灵敏度曲线，需要 AWGN。

### 8.3 DL AWGN sweep

结果文件：`5g_phase1/results/awgn_sweep_isolated.csv`

| DL noise voltage | UE SNR avg | CRC bad | ping |
| --- | --- | --- | --- |
| `0` | `69.70 dB` | `0/4` | 0% loss |
| `0.01` | `31.50 dB` | `0/5` | 0% loss |
| `0.03` | `22.57 dB` | `6/12` | 0% loss |
| `0.1` | `12.33 dB` | `12/16` | 0% loss，RTT 变高 |
| `0.2` | `5.82 dB` | `48/48` | 100% loss |
| `0.3` | 无可解码样本 | 无样本 | 100% loss |

结论：`0.03` 左右开始出现明显 CRC 错误，`0.2` 左右用户面 ping 中断，高噪声会触发 RLF / RRC Release。

### 8.4 DL sample-delay sweep

结果文件：`5g_phase1/results/delay_sweep_clean.csv`

| DL delay samples | UE SNR avg | gNB SINR avg | ping |
| --- | --- | --- | --- |
| `0` | `69.70 dB` | `10.16 dB` | 0% loss |
| `16` | `69.70 dB` | `10.15 dB` | 0% loss |
| `64` | `69.70 dB` | `10.20 dB` | 0% loss |
| `256` | 无 UE SNR 样本 | `-24.44 dB` | 100% loss |
| `1024` | 稀疏 `69.70 dB` 样本 | `-17.58 dB` | 100% loss，随后 RRC Release |

结论：当前 20 MHz / 23.04 Msps baseline 下，用户面对 DL delay 的容忍阈值大约在 `64` 到 `256` samples 之间。

### 8.5 DL CFO sweep

结果文件：`5g_phase1/results/cfo_sweep_clean.csv`

| DL CFO | UE SNR avg | CRC bad | ping |
| --- | --- | --- | --- |
| `0 Hz` | `69.70 dB` | `0/5` | 0% loss |
| `50 Hz` | `69.70 dB` | `0/4` | 0% loss |
| `100 Hz` | `69.70 dB` | `0/6` | 0% loss |
| `250 Hz` | `69.70 dB` | `0/5` | 0% loss |

结论：短时测试中，DL CFO 到 `250 Hz` 没有影响 attach、PDU、CRC 和 ping。更高 CFO 还没有测试。

### 8.6 baseline IQ capture

manifest：`5g_phase1/results/iq_capture_manifest.csv`

| Stream | 路径 | 大小 |
| --- | --- | --- |
| `ue1_dl_impair` | `5g_phase1/results/iq_capture/20260513T075743Z_baseline-0db_ue1_dl_impair.cfile` | `3702272` bytes |
| `ue1_ul_impair` | `5g_phase1/results/iq_capture/20260513T075743Z_baseline-0db_ue1_ul_impair.cfile` | `3588096` bytes |

采集参数：

```text
label: baseline-0db
duration: 0.05 s
streams: ue1_dl_impair, ue1_ul_impair
format: GNU Radio complex64 .cfile
```

采集后状态：UE 仍保持 attach，PDU 仍成功，ping 仍为 `0%` loss。

## 9. 当前运行命令

启动 Open5GS：

```bash
cd /home/jenny/USRP/srsRAN_Project/docker
sg docker -c 'docker compose up -d 5gc'
```

启动 gNB：

```bash
cd /home/jenny/USRP/srsRAN_Project/build/apps/gnb
sudo ./gnb -c gnb_zmq.yaml
```

启动 broker：

```bash
cd /home/jenny/USRP
./5g_phase1/scripts/phase1_zmq_broker_headless.py --ue-count 1 --ue1-path-loss-db 0 --samp-rate 23.04e6 --slow-down-ratio 1 --control-file 5g_phase1/results/broker_control.txt
```

启动 UE：

```bash
sudo ip netns add ue1 2>/dev/null || true
cd /home/jenny/USRP/srsRAN_4G/build/srsue/src
sudo ./srsue ue1_zmq.conf
```

baseline 验证：

```bash
cd /home/jenny/USRP
./5g_phase1/scripts/phase1_collect_metrics.py --label baseline-check --path-loss-db 0 --dl-noise-voltage 0 --ul-noise-voltage 0 --dl-delay-samples 0 --ul-delay-samples 0 --dl-cfo-hz 0 --ul-cfo-hz 0 --output 5g_phase1/results/baseline_check.csv
```

触发短时 IQ capture：

```bash
cd /home/jenny/USRP
./5g_phase1/scripts/phase1_capture_iq.py --label baseline-0db --duration-seconds 0.05 --streams ue1_dl_impair,ue1_ul_impair --capture-dir 5g_phase1/results/iq_capture --manifest 5g_phase1/results/iq_capture_manifest.csv
```

## 10. 恢复流程

高 AWGN 或大 delay 可能导致 UE 进入 RLF / RRC Release。稳定恢复流程如下：

1. 将 `5g_phase1/results/broker_control.txt` 中所有信道损伤清零。
2. 停止 UE、gNB、broker。
3. 重建 UE netns：

```bash
sudo ip netns delete ue1 2>/dev/null || true
sudo ip netns add ue1
```

4. 按顺序启动：

```text
gNB -> broker -> UE
```

5. 确认：

```text
Random Access Complete
RRC Connected
PDU Session Establishment successful. IP: 10.45.1.2
ping 10.45.1.1: 0% packet loss
```

## 11. 已知问题与经验

- 10 MHz / 11.52 Msps baseline 不稳定，srsUE 无法可靠 attach。
- 20 MHz / 23.04 Msps 是当前验证通过的稳定 baseline。
- 纯 path-loss gain 不会显著降低软件环路里的 UE SNR。
- AWGN 才能形成有效 SNR/CRC 灵敏度曲线。
- 高 AWGN 和大 delay 会触发 RLF / RRC Release。
- sweep 采集必须使用 log byte offset，否则 tail 旧日志会污染实验点。
- IQ capture 数据率很高，需要短时采集或提前规划磁盘空间。
- CFO 目前只验证到 `250 Hz`，更高频偏仍待测试。

## 12. Git / 工作区状态

Phase 1 初始版本已经提交并推送到 GitHub。

当前状态：

- 根仓库远端为 `git@github.com:wycyll/GNU.git`。
- 初始提交为 `c688909 phase1`，已推送到 `origin/master`。
- Phase 1 文件已整理到 `/home/jenny/USRP/5g_phase1/`。
- `/home/jenny/USRP/srsRAN_Project` 和 `/home/jenny/USRP/srsRAN_4G` 之前已同步过，上游代码是最新状态。
- 两个 srsRAN 子仓库内的 `build/` 是本地构建产物。
- `5g_phase1/results/` 中包含实验 CSV 和 IQ capture manifest；原始 `.cfile` IQ capture 保持本地忽略。

重要本地文件：

```text
5g_phase1/docs/PHASE1_PROGRESS_REPORT.md
5g_phase1/docs/PHASE1_ZMQ_RUNBOOK.md
5g_phase1/docs/PHASE1_EXPERIMENT_SUMMARY.md
5g_phase1/scripts/phase1_zmq_broker_headless.py
5g_phase1/scripts/phase1_collect_metrics.py
5g_phase1/scripts/phase1_run_path_loss_sweep.py
5g_phase1/scripts/phase1_run_awgn_sweep.py
5g_phase1/scripts/phase1_run_delay_sweep.py
5g_phase1/scripts/phase1_run_cfo_sweep.py
5g_phase1/scripts/phase1_capture_iq.py
5g_phase1/results/
```

## 13. 下一步建议

建议后续按以下顺序推进：

1. 给 AWGN/delay/CFO sweep 增加自动 IQ capture 选项。
2. 增加 UE2、UE3 配置，使用端口 `2200/2201` 和 `2300/2301`。
3. 在 Open5GS 中增加 UE2、UE3 subscriber。
4. 开始 multi-UE path-loss asymmetry 实验。
5. 谨慎扩展 CFO 到 `500 Hz`、`1000 Hz` 等更高点，并加自动恢复保护。
6. 给 IQ capture 加磁盘预算检查、样本数估计和更完整 metadata。
7. 决定哪些脚本/文档提交到 git，哪些大型结果和 IQ 数据保持本地。

## 14. 总结

Phase 1 已经完成稳定纯软件 5G ZMQ IQ 闭环：Open5GS、srsRAN Project gNB、GNU Radio broker、srsUE 可以稳定工作。当前 broker 已支持 path loss、AWGN、sample delay、CFO、指标采集和 IQ capture，并且已经通过 path-loss、AWGN、delay、CFO 和 baseline IQ capture 实验验证。下一阶段可以在这个基础上推进多 UE 和更复杂的信道实验。