# PocketMon v4.3 Feature Update | 功能更新说明

## 中文版

### 版本定位

**PocketMon v4.3 Secure** 是基于 v4.1 稳定版继续整理的外发生产版本。  
本版本保留 v4.1 的多串口监测、实时双通道曲线、`V1 / V2 / V4.2` 多算法判断、批量操作和 Excel 导入导出能力，同时重点增强了窗口调度、历史数据管理、异常断连提示、样本信息记录和算法封装。

v4.3 更适合用于正式外发、现场测试和多轮次实验管理。

### 主要更新

#### 1. 全局窗口调度与 Page 看板

- 左侧新增 Page 看板，用于集中显示所有窗口的全局状态。
- 每个 Page 以按钮形式呈现，每页最多显示 6 个窗口编号。
- 窗口编号使用紧凑色块显示，便于快速判断当前页面内的窗口状态。
- 支持跨 Page 拖拽调整窗口顺序，方便按实验轮次、实验人员或样本批次进行分组管理。
- 支持 Page 锁定。锁定页面后，该页内已锁定窗口顺序保持稳定，自动扫描和导入不会随意插入打乱页面布局。

#### 2. 更清晰的窗口状态体系

v4.3 对窗口状态做了重新整理，区分“连接/激活状态”和“数据状态”：

- **白色背景**：窗口处于可用或激活状态。
- **灰色背景**：窗口当前不可用或未激活。
- **橙色边框**：实时数据正在采集。
- **绿色边框**：历史数据或已结束的采集数据。
- **红色边框**：采集过程中检测到端口异常断连。
- **蓝色边框**：数据已导出归档。

该状态体系同时同步到单个窗口和左侧 Page 看板，便于多窗口运行时快速定位异常、历史数据和已归档结果。

#### 3. 断连异常保护

- 实时采集中如检测到端口异常断连，窗口会进入红色异常状态。
- 红色状态下，即使端口重新连接，也不会自动继续追加曲线，避免产生不连续数据。
- 红色状态只能通过最终转为历史状态、导出归档或用户手动解锁/清除来处理。
- 异常期间时间轴可继续推进，缺失数据以空点形式记录，便于复核断连发生位置。

#### 4. 导入流程优化

- `Import to` 从下拉选择改为输入框，支持输入 `4`、`COM4` 等形式。
- 留空导入时，软件会自动选择当前空闲窗口。
- 单文件导入和批量导入均使用固定回放速度，不再保留 DEMO/Normal 模式选择。
- 批量导入时会自动新增空闲窗口，不占用已有激活窗口或已锁定窗口。
- 导入后的历史数据窗口以绿色状态显示，并保留原始文件名。

#### 5. 文件名与导出优化

- 默认文件名调整为“日期-时间-COM口”的顺序，便于按时间和端口追踪。
- 文件名输入框加宽，减少长文件名显示不全的问题。
- `Clear All` 会同步清空对应窗口文件名。
- 导出 Excel 时会同时嵌入当前 plot 图片，便于结果复核和报告留存。

#### 6. 样本信息记录

每个窗口新增 `Info` 按钮，可记录三项样本信息：

- `Sample`
- `Reagent`
- `Program`

样本信息会显示在 plot 右上角，采用浅灰标签和较低干扰的显示样式。  
导出 Excel 时，样本信息写入：

- `N2`: Sample
- `N3`: Reagent
- `N4`: Program

Plot 图片从 `O5` 开始插入，避免遮挡样本信息区域。

#### 7. 报阳曲线显示与荧光值显示优化

- 调整实时曲线荧光值显示位置，减少与曲线重叠。
- 实验结束后显示的荧光变化值按最大值减最小值逻辑复核。
- plot 缩放或平移时，样本信息显示位置会保持在当前视图右上角。

#### 8. 自动连接逻辑调整

- 软件框内解锁或手动 disconnect 后，不再自动重新 connect。
- 后续连接需要用户手动点击 Connect 或 Connect All。
- 该调整降低了误重连和误采集风险，更适合正式实验流程。

#### 9. 生产版算法封装与清理

- v4.3 生产包使用受保护的 algorithm payload 加载报阳算法。
- 打包时排除明文 `algorithm_engine.py`。
- 主程序中已移除旧明文兼容算法类和历史 mock 数据生成类。
- 算法 provider 不再 fallback 到明文算法模块，protected payload 加载失败时不会绕过保护。
- 外发建议只发布 `PocketMon_v43.zip`，不要发布完整源码工程目录。

### 使用建议

1. 启动软件后先执行 Scan，确认目标端口状态。
2. 对需要采集的窗口执行 Connect，或使用 Connect All。
3. 使用左侧 Page 看板管理不同实验轮次和窗口顺序。
4. 采集过程中关注橙色、红色、绿色和蓝色状态变化。
5. 如发生红色断连状态，应复核设备连接和数据连续性后再决定清除或导出。
6. 导出前可通过 Info 补充 Sample、Reagent、Program 信息。
7. 完成实验后导出 Excel，归档原始数据、算法结果、样本信息和 plot 图片。

---

## English Version

### Version Positioning

**PocketMon v4.3 Secure** is a production-oriented release built on the v4.1 stable workflow.  
It keeps the core v4.1 capabilities, including multi-port monitoring, real-time dual-channel plotting, `V1 / V2 / V4.2` algorithm judgment, batch operations, and Excel import/export, while improving global window scheduling, historical data handling, disconnect warnings, sample metadata recording, and algorithm protection.

v4.3 is intended for external release, field testing, and multi-round experiment management.

### Key Updates

#### 1. Global Page Board and Window Scheduling

- A global Page board is added on the left side for centralized window status monitoring.
- Each Page is shown as a button and can contain up to 6 compact window indicators.
- Window indicators use color-coded square markers for quick status recognition.
- Windows can be dragged across Pages to support grouping by experiment round, operator, or sample batch.
- Page lock is supported. Once a Page is locked, locked windows on that Page keep their order, and scan/import actions will not disrupt the manually arranged layout.

#### 2. Clearer Window State System

v4.3 separates connection/activation state from data state:

- **White background**: available or active window.
- **Gray background**: unavailable or inactive window.
- **Orange border**: live acquisition in progress.
- **Green border**: historical or completed acquisition data.
- **Red border**: abnormal port disconnect during acquisition.
- **Blue border**: exported archive data.

The same visual logic is synchronized between individual windows and the global Page board.

#### 3. Disconnect Protection

- If an abnormal port disconnect occurs during live acquisition, the window enters a red error state.
- Reconnection will not automatically continue plotting in the red state, preventing discontinuous curves from being silently appended.
- The red state can only be resolved by final historical transition, export archive, or manual unlock/clear.
- During the abnormal period, the time axis can continue and missing data is recorded as blank points for later review.

#### 4. Import Workflow Improvements

- `Import to` is changed from a dropdown to a text input. Values such as `4` or `COM4` are accepted.
- If left empty, the software automatically selects an idle window.
- Single import and batch import now use a fixed playback speed. The previous DEMO/Normal selector is removed.
- Batch import automatically creates idle windows and does not occupy active or locked windows.
- Imported historical data is shown in green state and keeps the original file name.

#### 5. File Name and Export Improvements

- Default file naming now follows date-time-COM order for easier tracking.
- The file name input is widened to better display long names.
- `Clear All` also clears file names where applicable.
- Exported Excel files now include the current plot image for easier review and reporting.

#### 6. Sample Information

Each window now provides an `Info` button for three metadata fields:

- `Sample`
- `Reagent`
- `Program`

The metadata is shown in the upper-right area of the plot using a low-distraction visual style.  
When exported to Excel, the metadata is written to:

- `N2`: Sample
- `N3`: Reagent
- `N4`: Program

The plot image starts from `O5`, leaving the metadata area unobstructed.

#### 7. Plot and Fluorescence Display Improvements

- The fluorescence delta display position is adjusted to reduce overlap with curves.
- End-of-run fluorescence delta display is reviewed against the max-minus-min logic.
- During plot zooming or panning, sample information remains anchored to the upper-right area of the current view.

#### 8. Auto-Reconnect Behavior Adjustment

- After manual unlock or disconnect, the software no longer reconnects automatically.
- Reconnection requires explicit user action through Connect or Connect All.
- This reduces unintended reconnection and accidental acquisition during formal experiments.

#### 9. Production Algorithm Protection and Cleanup

- v4.3 production build loads judgment algorithms through the protected algorithm payload.
- Plain `algorithm_engine.py` is excluded from the build.
- Legacy plaintext compatibility algorithm code and old mock data generator code are removed from the main program.
- The algorithm provider no longer falls back to plaintext algorithm modules.
- For external release, distribute only `PocketMon_v43.zip`, not the full source project directory.

### Recommended Usage

1. Start the software and run Scan to confirm target ports.
2. Connect required windows individually or use Connect All.
3. Use the Page board to organize windows by experiment round or workflow group.
4. Monitor orange, red, green, and blue state changes during operation.
5. If a red disconnect state appears, review device connection and data continuity before clearing or exporting.
6. Use Info to record Sample, Reagent, and Program before export.
7. Export Excel files after the run to archive raw data, algorithm results, sample metadata, and plot images.
