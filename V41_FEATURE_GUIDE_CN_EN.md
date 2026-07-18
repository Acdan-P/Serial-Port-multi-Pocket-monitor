# PocketMon v4.1 Feature Guide | 功能说明书

## 中文版

### 产品概述

**PocketMon v4.1** 是面向实际检测流程的稳定版多串口监测软件。  
软件用于 Pocket 设备的数据接收、实时曲线展示、结果判断和数据导出，适合日常测试、现场运行、批量观察和结果归档。

与早期版本相比，v4.1 更强调运行稳定性、操作一致性和连续使用体验。  
它保留了多算法同步判断能力，同时对连接流程、时间轴显示、数据清除重置、批量操作和导出流程做了整理，便于在真实使用场景中长期运行。

### 核心功能

- **多串口监测**
  支持同时识别和管理多个串口设备，适合并行检测和集中观察。

- **多算法同步判断**
  同时运行 `V1`、`V2` 和 `V4.2` 三套判断逻辑，实时显示左右通道结果和报阳时间。

- **实时双通道曲线显示**
  每个窗口同时显示左右通道荧光曲线，便于观察趋势、比较通道差异和识别异常变化。

- **Pocket 数据识别**
  串口连接后，软件会判断输入是否符合目标数据格式。识别为目标数据后才进入正式采集。

- **自动锁定机制**
  窗口接收到有效数据后会自动锁定，避免采集中被误断开或误清除。

- **批量操作能力**
  支持扫描串口、全部连接、全部断开、全部解锁、全部清除和全部导出，适合多设备操作。

- **数据导出**
  支持单窗口导出和批量导出，便于后续分析、复核和留档。

- **Excel 数据导入**
  支持导入历史数据或演示数据进行回放，用于验证、教学和离线分析。

### 系统能力说明

#### 1. 串口扫描与激活

- 软件启动后，会识别当前已经接入的串口设备。
- 启动时已存在的串口会被优先显示。
- 软件运行期间新接入的串口，不会自动进入激活列表，需要手动点击“扫描串口”后更新。
- 默认连接优先使用 `115200` 波特率。

#### 2. 连接与数据接收

- 串口进入可用状态后，仍需要执行“连接”操作才会开始接收数据。
- 支持单个窗口独立连接，也支持“一键连接所有”。
- 连接后，软件会等待输入数据并进行格式判断。
- 识别为目标数据后，窗口进入正式采集状态，并开始实时显示和算法判断。
- 非目标格式数据不会进入正式采集流程。

#### 3. 窗口锁定与保护

- 窗口接收到有效数据后会自动锁定。
- 锁定状态下，断开、清除等高风险操作不会被执行。
- 如需手动管理该窗口，可先执行“解锁”，再进行断开或清除。
- 批量操作会自动跳过锁定窗口，减少误操作风险。

#### 4. 清除与重新开始

- 清除数据后，窗口会被视为一个新的采集会话。
- 曲线缓存、算法缓存和状态显示会同步重置。
- 时间轴会重新从 `0.1 min` 开始，便于结果对齐和重新判读。

### 显示与结果特点

- **时间轴从 `0.1 min` 开始**
  显示节奏与采样逻辑一致，报阳时间更直观。

- **报阳时间清晰显示**
  三种算法分别显示左右通道结果，便于快速比对。

- **连续运行更稳定**
  实时显示、缓存更新和导出流程经过整理，更适合较长时间持续运行。

- **批量观察更方便**
  多窗口界面适合同时查看多个设备的运行状态和结果变化。

### 典型应用场景

- 多设备并行检测
- Pocket 设备现场运行监测
- 实验过程趋势观察
- 历史数据回放与结果复核
- 批量结果导出与归档

### 使用建议

1. 启动软件后先执行串口扫描，确认目标设备已进入可用列表。
2. 对目标窗口执行连接，或使用“一键连接所有”开始采集。
3. 观察实时曲线和 `V1 / V2 / V4.2` 结果区域。
4. 如需停止某个窗口的采集，先解锁，再进行断开或清除。
5. 完成检测后导出数据，用于保存和后续分析。

---

## English Version

### Product Overview

**PocketMon v4.1** is a stable multi-port monitoring application designed for practical Pocket testing workflows.  
It is built for serial data acquisition, real-time plotting, result judgment, and data export in daily operation, on-site observation, batch testing, and result archiving.

Compared with earlier builds, v4.1 places more emphasis on operational stability, consistent workflow behavior, and long-run usability.  
It keeps the multi-algorithm analysis capability while improving connection flow, time-axis handling, reset behavior, batch actions, and export consistency.

### Key Features

- **Multi-port monitoring**
  Detects and manages multiple serial devices in parallel for centralized observation.

- **Triple-algorithm analysis**
  Runs `V1`, `V2`, and `V4.2` simultaneously and displays positive-time outputs for both left and right channels.

- **Real-time dual-channel plotting**
  Each window shows live fluorescence curves for two channels, making trend comparison and abnormal pattern detection easier.

- **Pocket data recognition**
  After a port is connected, incoming frames are checked before the window enters formal acquisition.

- **Automatic window locking**
  Once valid data is received, the window is locked automatically to prevent accidental interruption.

- **Batch operations**
  Supports port scan, connect all, disconnect all, unlock all, clear all, and export all.

- **Data export**
  Supports both single-window and batch export for review, reporting, and record keeping.

- **Excel data import**
  Historical or demonstration data can be imported for playback, offline review, and training use.

### Workflow Logic

#### 1. Port Scanning and Activation

- Ports already connected when the software starts are detected automatically.
- Existing ports are shown with higher priority.
- Newly attached ports are not activated automatically during runtime and require a manual scan.
- The default preferred baud rate is `115200`.

#### 2. Connection and Data Acquisition

- Activation alone does not start acquisition; the port still needs to be connected.
- Users can connect ports one by one or use the connect-all workflow.
- After connection, the software waits for incoming frames and checks whether the data matches the expected target format.
- Once valid Pocket data is recognized, the window enters formal acquisition, plotting, and algorithm processing.
- Non-target data will not enter the formal acquisition path.

#### 3. Locking and Protection

- A window is locked automatically after valid data is received.
- While locked, high-risk actions such as disconnect and clear are blocked.
- To manage the window manually, unlock it first.
- Batch operations automatically skip locked windows to reduce accidental interruption.

#### 4. Clear and Restart

- After clearing, the window starts as a new acquisition session.
- Plot buffers, algorithm caches, and result states are reset together.
- The time axis restarts from `0.1 min` for clearer alignment and easier interpretation.

### Display and Result Characteristics

- **Time axis starts from `0.1 min`**
  This keeps the display aligned with the sampling rhythm and makes positive-time output easier to read.

- **Clear result presentation**
  All three algorithms display left/right outputs in parallel for quick comparison.

- **Improved long-run behavior**
  Plotting, buffering, and export flow are organized for more stable continuous use.

- **Better multi-device visibility**
  The interface is designed for side-by-side observation of multiple devices during the same run.

### Typical Applications

- Parallel testing of multiple devices
- On-site Pocket device monitoring
- Experimental trend observation
- Historical data playback and review
- Batch export and result archiving

### Recommended Usage

1. Start the software and scan ports to confirm the target devices are available.
2. Connect the required windows or use the connect-all action.
3. Observe the live plots and the `V1 / V2 / V4.2` result area.
4. If a running window needs to be stopped, unlock it first, then disconnect or clear it.
5. Export the data after the run for record keeping and further analysis.
