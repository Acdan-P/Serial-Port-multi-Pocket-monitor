# 项目文件结构说明

## 📁 主要文件说明

### 🔧 核心程序文件
- `research_monitor_v33_original.py` - V3.3原始版本（修复版）
- `research_monitor_v31_stable.py` - V3.1稳定版本
- `research_monitor_v33_fixed.py` - V3.3修复版本
- `research_monitor_v33_complete.py` - V3.3完整版本
- `research_monitor_v4_base.py` - V4基础版本
- `backup_v34_20260306_221733/research_monitor_v33.py` - V3.3备份版本

### 📦 打包文件
- `V42_Algorithm_Monitor_V33_Original/` - V3.3原始打包版本
- `V42_Algorithm_Monitor_V33_Fixed/` - V3.3修复打包版本
- `V42_Algorithm_Monitor_Archive_Complete/` - Archive完整打包版本

### 🗂️ 备份文件
- `archive/` - 历史版本存档
- `backup_v34_20260306_221733/` - V3.4备份版本
- `backup_current/` - 当前备份版本
- `backup_v33_20260306_203148/` - V3.3备份版本

### 📋 配置文件
- `requirements.txt` - Python依赖包列表
- `.gitignore` - Git忽略文件配置
- `README.md` - 项目说明文档

## 🎯 版本演进

### v3.1 (稳定版本)
- 基础6窗口布局
- V1/V2/V4.2算法支持
- 简单数据导出功能
- **特点**: 稳定可靠，适合生产环境

### v3.3 (完整版本)
- 同时显示3个算法的报阳时间
- 窗口锁定功能
- 自定义文件名导出
- 动态坐标自适应
- 多种模拟数据模式
- **特点**: 功能完整，界面丰富

### v4.0 (基础版本)
- 基于V4功能重新制作
- 移除可能导致问题的V5+功能
- **特点**: 简化版本，专注核心功能

## 🚀 使用建议

### 生产环境
推荐使用 `research_monitor_v31_stable.py` - 最稳定的版本

### 开发测试
推荐使用 `research_monitor_v33_original.py` - 功能完整的版本

### 功能演示
推荐使用 `research_monitor_v33_complete.py` - 最丰富的版本

## 📊 文件大小对比

| 版本 | 文件大小 | 特点 |
|------|----------|------|
| v3.1 | 24KB | 稳定可靠 |
| v3.3 | 35KB | 功能完整 |
| v4.0 | 29KB | 简化版本 |

## 🔧 开发环境

### Python版本
- Python 3.7+

### 主要依赖
- PyQt5 - GUI框架
- NumPy - 数值计算
- SciPy - 科学计算
- Pandas - 数据处理
- PyQtGraph - 数据可视化
- PySerial - 串口通信

## 📝 注意事项

1. **打包版本**已经包含所有依赖，可以直接运行
2. **源码版本**需要先安装依赖包
3. **备份版本**包含历史代码，可能存在兼容性问题
4. **Archive版本**包含更多调试信息，适合开发调试

## 🎯 选择指南

### 新用户
- 使用 `research_monitor_v31_stable.py`
- 稳定可靠，学习成本低

### 高级用户
- 使用 `research_monitor_v33_original.py`
- 功能完整，满足复杂需求

### 开发者
- 查看 `archive/` 目录下的历史版本
- 了解项目演进过程
