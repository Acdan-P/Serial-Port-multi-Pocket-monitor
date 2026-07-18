# PocketMon v4.2 功能介绍 | Feature Overview

## 中文介绍

### 版本定位

PocketMon v4.2 是基于 v4.1 可靠性版本继续演进的动态布局版本。  
它保留了串口采集、Pocket 格式识别、自动锁定、算法判定和数据导出能力，并重点增强了多窗口调度、界面交互和显示体验。

### 核心功能

- 动态窗口布局：支持 `1 / 2 / 4 / 6 / 12 / 16 / 20 / 24` 个窗口显示。
- 磁贴拖拽换位：窗口卡片可直接拖拽交换顺序。
- 串口扫描与激活：启动时已接入串口自动激活，新串口需手动扫描后激活。
- Pocket 格式识别：连接后仅对符合 Pocket 协议的数据进入正式采集。
- 自动锁定机制：收到有效数据后窗口自动锁定，防止误断开和误清除。
- 一键操作：支持批量连接、批量断开、批量解锁、批量清除和批量导出。
- 时间轴修正：采集时间从 `0.1 min` 开始，报阳时间对齐到更直观的分钟点。
- 数据保存优化：运行期采用缓冲式保存策略，降低界面卡顿风险。
- 窗口数量记忆：程序重启后自动恢复上次关闭时的布局数量。

### 界面特点

- 统一的浅色专业风格界面。
- 卡片式端口窗口设计，状态清晰。
- 支持紧凑布局，小窗口下自动压缩控件尺寸。
- 支持主窗口缩放后自动重排。

### 适用场景

- 多端口 Pocket 设备并行监测。
- 不同实验规模下的快速窗口切换。
- 需要边采集边观察趋势和算法结果的现场应用。

## English Introduction

### Product Positioning

PocketMon v4.2 is the dynamic-layout release built on top of the reliability improvements introduced in v4.1.  
It keeps the core capabilities of serial acquisition, Pocket-format validation, automatic locking, algorithm judgment, and data export, while adding a more flexible multi-window workflow and a more polished UI.

### Key Features

- Dynamic tile layout with `1 / 2 / 4 / 6 / 12 / 16 / 20 / 24` visible windows.
- Drag-and-drop tile reordering for fast visual arrangement.
- Serial port scan and activation workflow for both startup ports and newly attached ports.
- Pocket protocol validation before a port enters formal acquisition.
- Automatic locking after valid data is received, preventing accidental disconnect or clear actions.
- Batch actions including connect all, disconnect all, unlock all, clear all, and export all.
- Time axis aligned from `0.1 min` for cleaner positive-time reporting.
- Buffered runtime data saving to reduce UI stalls during long runs.
- Window-count persistence so the app reopens with the last used layout.

### UI Highlights

- Clean light-theme interface with a more consistent visual hierarchy.
- Card-based port widgets with clear state indicators.
- Compact layout behavior for dense multi-window views.
- Responsive tile resizing when the main window changes size.

### Typical Use Cases

- Parallel monitoring of multiple Pocket devices.
- Quick switching between compact and detailed layouts.
- On-site testing workflows that require live trend viewing and algorithm feedback.
