# Pocket CT v3.3 (修复版) - 文件结构说明

## 📁 目录结构

```
d:/pocket 串口软件/
├── 📄 research_monitor_v33_fixed.py     # 主程序文件 (当前版本)
├── 📄 algorithm_engine.py               # 算法引擎核心
├── 📄 requirements.txt                   # 依赖库列表
├── 📄 README.md                         # 项目说明文档
├── � FILE_STRUCTURE.md                 # 文件结构说明
├── 📄 start.py                          # Python启动脚本
├── 📄 启动.bat                          # 批处理启动脚本
├── 📄 清理.bat                          # 清理脚本
├── �📁 backup_current/                   # 当前版本备份
│   ├── research_monitor_v33_fixed.py
│   ├── algorithm_engine.py
│   ├── requirements.txt
│   └── README.md
├── 📁 core_files/                       # 核心文件副本
│   ├── research_monitor.py              # 主程序副本
│   ├── research_monitor_v33_fixed.py
│   ├── algorithm_engine.py              # 算法引擎副本
│   ├── requirements.txt                 # 依赖库副本
│   └── README.md                        # 说明文档副本
├── 📁 test_files/                       # 测试文件
│   ├── test_*.py                        # 各种测试脚本 (12个)
│   ├── debug_*.py                       # 调试脚本 (4个)
│   ├── demo_*.py                        # 演示脚本 (1个)
│   ├── anti_crash_start.py              # 防崩溃启动脚本
│   └── diagnose.py                      # 诊断脚本
├── 📁 archive/                          # 归档文件 (29个)
│   ├── research_monitor_v32.py          # v3.2版本
│   ├── research_monitor_v33.py          # v3.3版本
│   ├── research_monitor.py              # 早期版本
│   ├── main_application.py              # 旧版本主程序
│   ├── minimal_working.py               # 最小工作版本
│   ├── working_gui.py                   # GUI测试版本
│   ├── [各种启动脚本]                    # run.py, stable_start.py等
│   ├── [各种监控脚本]                    # multi_port_monitor.py等
│   ├── [日志文件]                        # *.log 文件
│   └── [Excel数据文件]                   # 测试数据文件
└── 📁 [其他目录和文件]                   # 驱动、XCOM等
    ├── Driver download link             # 串口驱动建议从芯片厂商官网下载
    └── XCOM/                            # 串口调试工具
```

## 🎯 当前版本特性

### ✅ 已实现功能
- **Excel数据导入**: 支持逗号分隔格式 `(左孔,右孔,温度,传感器1,传感器2)`
- **双模式支持**: DEMO模式(可调速度) + 正常模式(6秒间隔)
- **时间轴正确**: 10个数据点 = 1分钟，按时间正确展开
- **算法运行**: V1/V2/V4.2算法同时运行
- **动态锁定**: 首次收到数据自动锁定窗口
- **速度控制**: 100ms-30000ms可调(仅DEMO模式)

### 📊 数据格式
- **Excel文件**: 第一列逗号分隔字符串格式
- **数据解析**: 自动提取前两个值作为左右孔荧光值
- **时间序列**: 按6秒间隔生成时间序列
- **数据完整性**: 按顺序读取，不跳过任何数据点

### 🔧 使用方法
1. **快速启动**: 双击 `启动.bat` (推荐)
2. **Python启动**: `python start.py`
3. **直接运行**: `python research_monitor_v33_fixed.py`
4. **清理缓存**: 双击 `清理.bat`

## 📋 核心文件说明

### research_monitor_v33_fixed.py (92KB)
- **主程序**: GUI界面和主要逻辑
- **Excel导入**: 支持逗号分隔数据格式
- **双模式**: DEMO模式和正常模式
- **算法集成**: V1/V2/V4.2算法同时运行

### algorithm_engine.py (10KB)
- **算法核心**: V1、V2、V4.2算法实现
- **数据处理**: 荧光数据处理和分析
- **结果输出**: 阳性判断和调试信息

## 🗂️ 文件关联关系

```
主程序 (research_monitor_v33_fixed.py)
├── 导入算法引擎 (algorithm_engine.py)
├── Excel数据解析 (pandas)
├── GUI界面 (PyQt5)
├── 绘图功能 (pyqtgraph)
└── 串口通信 (pyserial)

算法引擎 (algorithm_engine.py)
├── V1算法 (时间窗口判断)
├── V2算法 (8min严格模式)
├── V4.2算法 (线性回归)
└── 数据处理 (numpy, scipy)
```

## 📦 依赖库

```
PyQt5>=5.15.0
pyqtgraph>=0.12.0
pyserial>=3.5
numpy>=1.19.0
scipy>=1.6.0
pandas>=1.2.0
openpyxl>=3.0.0
```

## 🔄 版本历史

- **v3.3_fixed**: 当前版本，修复Excel导入和时间轴问题
- **v3.3**: 之前版本，存在时间轴显示问题
- **v3.2**: 历史版本，基础功能实现

## 💡 使用建议

1. **开发测试**: 使用core_files目录中的副本
2. **版本回滚**: 使用backup_current目录中的备份
3. **历史参考**: 查看archive目录中的旧版本
4. **功能测试**: 使用test_files目录中的测试脚本

## 🧹 维护说明

### 主目录文件 (必须保留)
- `research_monitor_v33_fixed.py` - 主程序
- `algorithm_engine.py` - 算法引擎
- `requirements.txt` - 依赖列表
- `README.md` - 项目说明
- `FILE_STRUCTURE.md` - 文件结构说明
- `start.py` - Python启动脚本
- `启动.bat` - 批处理启动脚本
- `清理.bat` - 清理脚本

### 目录说明
- **backup_current/**: 当前版本完整备份
- **core_files/**: 核心文件工作副本
- **test_files/**: 所有测试和调试脚本
- **archive/**: 历史版本和无关文件归档

### 清理策略
- 运行 `清理.bat` 清理缓存文件
- 定期检查archive目录，清理不需要的旧版本
- 保持主目录简洁，只保留核心文件

---
*生成时间: 2026-03-07*
*版本: v3.3_fixed*
*状态: 文件结构已完全整理*
