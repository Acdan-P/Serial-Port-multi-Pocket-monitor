#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pocket CT 研发监控系统 v3.3
- 同时显示3个算法(V1/V2/V4.2)的报阳时间
- 数据格式：(1078,1276,43.0,520,456) 取前2个数作图
- 动态坐标自适应
"""

import sys
import time
import os
import random
import math
from datetime import datetime
from collections import deque
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                            QHBoxLayout, QLabel, QPushButton, QComboBox,
                            QGroupBox, QGridLayout, QFileDialog, QMessageBox,
                            QFrame, QCheckBox, QLineEdit)
from PyQt5.QtCore import QTimer, Qt, pyqtSignal, QThread
from PyQt5.QtGui import QFont
import pyqtgraph as pg
from pyqtgraph import InfiniteLine
import serial
import serial.tools.list_ports
import numpy as np
from scipy import stats
import pandas as pd

# ============== 算法引擎 ==============
class AlgorithmEngine:
    def __init__(self, algorithm='V4.2'):
        self.algorithm = algorithm
        self.reset()
    
    def reset(self):
        self.data_buffer = deque(maxlen=20)
        self.positive_count = 0
        self.positive_time = None
        self.history = []
    
    def process(self, t, value):
        self.data_buffer.append((t, value))
        result = {'time': t, 'value': value, 'delta': None, 'slope': None, 
                 'correl': None, 'conv': None, 'positive': False, 'positive_time': self.positive_time}
        
        if len(self.data_buffer) < 10:
            return result
        
        window_data = list(self.data_buffer)[-10:]
        times = [d[0] for d in window_data]
        values = [d[1] for d in window_data]
        result['delta'] = value - window_data[0][1]
        
        # 计算斜率
        if len(times) > 1:
            slope, intercept, r_value, p_value, std_err = stats.linregress(times, values)
            result['slope'] = slope
            result['correl'] = r_value
        
        # 算法判定
        if self.algorithm == 'V1':
            result['positive'] = self._v1_algorithm(values)
        elif self.algorithm == 'V2':
            result['positive'] = self._v2_algorithm(values)
        elif self.algorithm == 'V4.2':
            result['positive'] = self._v42_algorithm(values)
        
        # 记录报阳时间
        if result['positive'] and self.positive_time is None:
            self.positive_time = t
        
        self.history.append(result)
        return result
    
    def _v1_algorithm(self, values):
        """V1算法：简单阈值判定"""
        return values[-1] > 800
    
    def _v2_algorithm(self, values):
        """V2算法：动态阈值判定"""
        if len(values) < 5:
            return False
        
        recent_avg = np.mean(values[-5:])
        recent_std = np.std(values[-5:])
        threshold = recent_avg + 2 * recent_std
        
        return values[-1] > threshold
    
    def _v42_algorithm(self, values):
        """V4.2算法：趋势分析判定"""
        if len(values) < 10:
            return False
        
        # 计算趋势
        times = np.arange(len(values))
        slope, _, _, _, _ = stats.linregress(times, values)
        
        # 计算动态阈值
        recent_avg = np.mean(values[-5:])
        threshold = max(1200, recent_avg + slope * 5)
        
        return values[-1] > threshold and slope > 0

# ============== 模拟数据线程 ==============
class MockDataThread(QThread):
    data_ready = pyqtSignal(str, float, float)
    
    def __init__(self, port_name, pattern='mixed'):
        super().__init__()
        self.port_name = port_name
        self.pattern = pattern
        self._is_running = False
        self.base_v1 = random.randint(800, 1200)
        self.base_v2 = random.randint(800, 1200)
    
    def run(self):
        self._is_running = True
        t = 0
        last_emit_time = 0
        
        while self._is_running:
            try:
                t += 0.1
                
                # 每6秒发送一次数据
                if t - last_emit_time >= 6.0:
                    if self.pattern == 'sine':
                        v1 = self.base_v1 + 100 * math.sin(t * 0.5) + random.uniform(-20, 20)
                        v2 = self.base_v2 + 150 * math.sin(t * 0.3 + 1) + random.uniform(-30, 30)
                    elif self.pattern == 'ramp':
                        ramp = min(t * 2, 500)
                        v1 = self.base_v1 + ramp + random.uniform(-10, 10)
                        v2 = self.base_v2 + ramp * 0.8 + random.uniform(-15, 15)
                    elif self.pattern == 'mixed':
                        if t < 60:
                            v1 = self.base_v1 + random.uniform(-30, 30)
                            v2 = self.base_v2 + random.uniform(-40, 40)
                        else:
                            ramp = (t - 60) * 3
                            v1 = self.base_v1 + ramp + random.uniform(-20, 20)
                            v2 = self.base_v2 + ramp * 0.7 + random.uniform(-25, 25)
                    elif self.pattern == 'step':
                        step = int(t / 30) * 100
                        v1 = self.base_v1 + step + random.uniform(-15, 15)
                        v2 = self.base_v2 + step * 0.9 + random.uniform(-20, 20)
                    elif self.pattern == 'noise':
                        v1 = self.base_v1 + random.uniform(-50, 50)
                        v2 = self.base_v2 + random.uniform(-60, 60)
                    else:
                        v1 = self.base_v1 + random.uniform(-10, 10)
                        v2 = self.base_v2 + random.uniform(-15, 15)
                    
                    if self._is_running:
                        self.data_ready.emit(self.port_name, v1, v2)
                    last_emit_time = t
                
                # 使用小间隔sleep，便于及时响应停止请求
                time.sleep(0.1)
                
            except Exception as e:
                print(f"模拟数据生成错误 {self.port_name}: {e}")
                break
    
    def stop(self):
        """安全停止线程"""
        self._is_running = False
        self.quit()
        if not self.wait(500):  # 等待500ms
            print(f"警告: {self.port_name} 线程未能正常停止，强制终止")
            self.terminate()
            self.wait(100)

# ============== 真实串口读取线程（修复资源泄漏）=============
class SerialReaderThread(QThread):
    data_received = pyqtSignal(str, float, float)
    
    def __init__(self, port, baudrate=115200):
        super().__init__()
        self.port = port
        self.baudrate = baudrate
        self._is_running = False
        self.ser = None
    
    def run(self):
        self._is_running = True
        try:
            self.ser = serial.Serial(port=self.port, baudrate=self.baudrate, timeout=0.5)
            while self._is_running and self.ser.is_open:
                try:
                    if self.ser.in_waiting > 0:
                        data = self.ser.readline().decode('utf-8', errors='ignore').strip()
                        if data:
                            parts = data.strip('()').split(',')
                            if len(parts) >= 2:
                                try:
                                    v1 = float(parts[0].strip())
                                    v2 = float(parts[1].strip())
                                    if self._is_running:
                                        self.data_received.emit(self.port, v1, v2)
                                except ValueError:
                                    pass
                except Exception as e:
                    if self._is_running:
                        print(f"串口 {self.port} 读取错误: {e}")
                
                # 减少CPU占用
                time.sleep(0.05)
                
        except Exception as e:
            print(f"串口 {self.port} 打开失败: {e}")
        finally:
            if self.ser and self.ser.is_open:
                try:
                    self.ser.close()
                except:
                    pass
    
    def stop(self):
        """安全停止线程"""
        self._is_running = False
        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
            except:
                pass
        self.wait()

# ============== 端口绘图组件 ==============
class PortPlotWidget(QFrame):
    def __init__(self, port_name):
        super().__init__()
        self.port_name = port_name
        self.is_connected = False
        self.is_locked = False
        
        # 数据存储
        self.data1 = deque(maxlen=100)
        self.data2 = deque(maxlen=100)
        
        # 算法引擎
        self.engines = {
            'V1': {'L': AlgorithmEngine('V1'), 'R': AlgorithmEngine('V1')},
            'V2': {'L': AlgorithmEngine('V2'), 'R': AlgorithmEngine('V2')},
            'V4.2': {'L': AlgorithmEngine('V4.2'), 'R': AlgorithmEngine('V4.2')}
        }
        
        # 报阳时间线
        self.positive_lines = {
            'V1': {'L': None, 'R': None},
            'V2': {'L': None, 'R': None},
            'V4.2': {'L': None, 'R': None}
        }
        
        # UI组件
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        layout.setSpacing(4)
        layout.setContentsMargins(6, 6, 6, 6)
        
        # 标题行
        title_layout = QHBoxLayout()
        self.title_label = QLabel(f"{self.port_name}")
        self.title_label.setStyleSheet("font-weight: bold; color: #333;")
        self.status_label = QLabel("○")
        self.status_label.setStyleSheet("color: gray;")
        title_layout.addWidget(self.title_label)
        title_layout.addStretch()
        title_layout.addWidget(self.status_label)
        layout.addLayout(title_layout)
        
        # 绘图区域
        self.plot = pg.PlotWidget()
        self.plot.setBackground('w')
        self.plot.setLabel('left', '荧光值')
        self.plot.setLabel('bottom', '时间 (min)')
        self.plot.showGrid(x=True, y=True, alpha=0.3)
        self.plot.setMaximumHeight(200)
        
        # 创建两条曲线
        self.curve1 = self.plot.plot(pen=pg.mkPen('b', width=2), name='L')
        self.curve2 = self.plot.plot(pen=pg.mkPen('r', width=2), name='R')
        
        # 添加图例
        self.plot.addLegend()
        
        # 添加差值文本
        self.delta_text1 = pg.TextItem("ΔL=0", color='b')
        self.delta_text2 = pg.TextItem("ΔR=0", color='r')
        self.plot.addItem(self.delta_text1)
        self.plot.addItem(self.delta_text2)
        
        layout.addWidget(self.plot)
        
        # 算法结果区域
        algo_layout = QGridLayout()
        algo_layout.setSpacing(2)
        algo_layout.setContentsMargins(0, 0, 0, 0)
        
        self.algo_labels = {}
        algorithms = ['V1', 'V2', 'V4.2']
        channels = ['L', 'R']
        
        for i, algo_name in enumerate(algorithms):
            for j, channel in enumerate(channels):
                label = QLabel(f"{algo_name}-{channel}: --")
                label.setStyleSheet("font-size: 8px; color: gray;")
                self.algo_labels[algo_name] = {channel: label}
                algo_layout.addWidget(label, i, j)
        
        layout.addLayout(algo_layout)
        
        # 控制按钮
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(4)
        
        self.connect_btn = QPushButton("连接")
        self.connect_btn.clicked.connect(self.toggle_connection)
        self.connect_btn.setStyleSheet("background-color: #4CAF50; color: white;")
        
        self.lock_btn = QPushButton("🔓")
        self.lock_btn.clicked.connect(self.toggle_lock)
        self.lock_btn.setToolTip("点击锁定窗口，防止批量操作清除")
        self.lock_btn.setStyleSheet("background-color: #FF9800; color: white;")
        
        self.export_btn = QPushButton("导出")
        self.export_btn.clicked.connect(self.export_data)
        self.export_btn.setStyleSheet("background-color: #2196F3; color: white;")
        
        self.clear_btn = QPushButton("清除")
        self.clear_btn.clicked.connect(self.clear_data)
        self.clear_btn.setStyleSheet("background-color: #f44336; color: white;")
        
        btn_layout.addWidget(self.connect_btn)
        btn_layout.addWidget(self.lock_btn)
        btn_layout.addWidget(self.export_btn)
        btn_layout.addWidget(self.clear_btn)
        
        layout.addLayout(btn_layout)
        
        # 文件名输入
        filename_layout = QHBoxLayout()
        self.filename_input = QLineEdit()
        self.filename_input.setPlaceholderText("自定义文件名（可选）")
        filename_layout.addWidget(QLabel("文件名:"))
        filename_layout.addWidget(self.filename_input)
        layout.addLayout(filename_layout)
        
        self.setLayout(layout)
        
        # 设置样式
        self.setFrameStyle(QFrame.StyledPanel | QFrame.Sunken)
        self.setMinimumSize(480, 400)
    
    def toggle_connection(self):
        """切换连接状态"""
        if self.is_connected:
            self.set_connected(False)
            self.connect_btn.setText("连接")
            self.connect_btn.setStyleSheet("background-color: #4CAF50; color: white;")
        else:
            self.set_connected(True)
            self.connect_btn.setText("断开")
            self.connect_btn.setStyleSheet("background-color: #f44336; color: white;")
    
    def toggle_lock(self):
        """切换锁定状态"""
        self.is_locked = not self.is_locked
        if self.is_locked:
            self.lock_btn.setText("🔒")
            self.filename_input.setText(f"{self.port_name}-{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        else:
            self.lock_btn.setText("🔓")
            self.filename_input.setText("")
    
    def set_connected(self, connected):
        """设置连接状态"""
        self.is_connected = connected
        if connected:
            self.status_label.setText("●")
            self.status_label.setStyleSheet("color: green;")
        else:
            self.status_label.setText("○")
            self.status_label.setStyleSheet("color: gray;")
    
    def add_data(self, value1, value2):
        """添加数据点"""
        current_time = time.time()
        
        # 如果是第一个数据点，记录开始时间
        if not hasattr(self, 'start_time'):
            self.start_time = current_time
        
        # 计算相对时间（分钟）
        relative_time = (current_time - self.start_time) / 60.0
        
        # 添加数据
        self.data1.append((relative_time, value1))
        self.data2.append((relative_time, value2))
        
        # 更新曲线
        x1, y1 = [d[0] for d in self.data1], [d[1] for d in self.data1]
        x2, y2 = [d[0] for d in self.data2], [d[1] for d in self.data2]
        self.curve1.setData(x1, y1)
        self.curve2.setData(x2, y2)
        
        # 动态调整Y轴
        if y1 and y2:
            all_values = y1 + y2
            y_min, y_max = min(all_values), max(all_values)
            y_range = max(y_max - y_min, 100)
            y_margin = y_range * 0.1
            self.plot.setYRange(y_min - y_margin, y_max + y_margin)
            
            x_max = max(max(x1) if x1 else 0, max(x2) if x2 else 0)
            if x_max <= 30:
                self.plot.setXRange(0, 30)
            else:
                self.plot.setXRange(0, x_max + 2)
        
        # 更新差值显示
        if y1:
            delta1 = value1 - min(y1)
            self.delta_text1.setText(f"ΔL={delta1:.0f}")
            self.delta_text1.setPos(relative_time, value1)
        if y2:
            delta2 = value2 - min(y2)
            self.delta_text2.setText(f"ΔR={delta2:.0f}")
            self.delta_text2.setPos(relative_time, value2)
        
        self._update_display()
    
    def _check_positive(self, algo_name, channel, result):
        if result['positive'] and result['positive_time']:
            pt = result['positive_time']
            line_key = 'L' if channel == 'L' else 'R'
            
            if self.positive_lines[algo_name][line_key] is None:
                color = (0, 0, 255) if channel == 'L' else (255, 0, 0)
                line = InfiniteLine(pos=pt, angle=90, 
                                   pen=pg.mkPen(color=color, width=1.5, style=Qt.DashLine))
                self.plot.addItem(line)
                self.positive_lines[algo_name][line_key] = line
    
    def _update_display(self):
        """更新3个算法的显示"""
        for algo_name in ['V1', 'V2', 'V4.2']:
            t1 = self.engines[algo_name]['L'].positive_time
            t2 = self.engines[algo_name]['R'].positive_time
            
            l_text = f"L:{t1:.1f}" if t1 else "L:--"
            r_text = f"R:{t2:.1f}" if t2 else "R:--"
            
            # 如果阳性，加粗显示
            if t1:
                self.algo_labels[algo_name]['L'].setText(f"<b>{l_text}</b>")
            else:
                self.algo_labels[algo_name]['L'].setText(l_text)
            
            if t2:
                self.algo_labels[algo_name]['R'].setText(f"<b>{r_text}</b>")
            else:
                self.algo_labels[algo_name]['R'].setText(r_text)
    
    def export_data(self, default_folder=None):
        """导出数据，使用自定义文件名+日期戳"""
        if not self.data1:
            QMessageBox.warning(self, "警告", "没有数据")
            return None
        
        # 获取自定义文件名（如果没有则使用串口名）
        custom_name = self.filename_input.text().strip()
        base_name = custom_name if custom_name else self.port_name
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        default_filename = f"{base_name}_{ts}.xlsx"
        
        if default_folder:
            # 批量导出模式
            filename = f"{default_folder}/{default_filename}"
        else:
            # 单独导出模式
            filename, _ = QFileDialog.getSaveFileName(self, "导出", 
                                                      default_filename,
                                                      "Excel (*.xlsx)")
        
        if filename:
            try:
                data = {'Time(min)': [d[0] for d in self.data1], 
                       'Value_L': [d[1] for d in self.data1], 
                       'Value_R': [d[1] for d in self.data2]}
                
                # 导出3个算法的数据
                for algo_name in ['V1', 'V2', 'V4.2']:
                    prefix = algo_name.replace('.', '')
                    if self.engines[algo_name]['L'].history:
                        for k in ['Delta', 'Slope', 'Correl', 'Conv']:
                            key = f"{prefix}_L_{k}"
                            data[key] = [h.get(k.lower()) for h in self.engines[algo_name]['L'].history]
                    if self.engines[algo_name]['R'].history:
                        for k in ['Delta', 'Slope', 'Correl', 'Conv']:
                            key = f"{prefix}_R_{k}"
                            data[key] = [h.get(k.lower()) for h in self.engines[algo_name]['R'].history]
                
                df = pd.DataFrame(data)
                df.to_excel(filename, index=False)
                
                if not default_folder:
                    QMessageBox.information(self, "成功", f"数据已导出到:\n{filename}")
                
                return filename
                
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败:\n{e}")
                return None
    
    def clear_data(self):
        """清除数据"""
        if self.is_locked:
            QMessageBox.warning(self, "警告", "窗口已锁定，无法清除数据")
            return
        
        self.data1.clear()
        self.data2.clear()
        
        # 清除曲线
        self.curve1.setData([], [])
        self.curve2.setData([], [])
        
        # 重置算法引擎
        for algo_name in self.engines:
            for channel in self.engines[algo_name]:
                self.engines[algo_name][channel].reset()
        
        # 清除报阳时间线
        for algo_name in self.positive_lines:
            for channel in self.positive_lines[algo_name]:
                if self.positive_lines[algo_name][channel]:
                    self.plot.removeItem(self.positive_lines[algo_name][channel])
                    self.positive_lines[algo_name][channel] = None
        
        # 重置标签
        for algo_name in self.algo_labels:
            for channel in self.algo_labels[algo_name]:
                self.algo_labels[algo_name][channel].setText(f"{algo_name}-{channel}: --")
        
        # 重置开始时间
        if hasattr(self, 'start_time'):
            delattr(self, 'start_time')

# ============== 主窗口 ==============
class ResearchMonitor(QMainWindow):
    def __init__(self):
        super().__init__()
        self.serial_threads = {}
        self.mock_threads = {}
        self.port_widgets = {}
        self.baudrate = 115200
        self.current_page = 0
        self.available_ports = []
        self.is_mock_mode = False
        self.all_ports = [f"COM{i}" for i in range(1, 20)]
        self.page_ports = [[]]
        
        self.setup_ui()
        self.show_default_grid()
        QTimer.singleShot(500, self.scan_ports_async)
    
    def setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout()
        main_layout.setSpacing(8)
        
        # 左侧面板
        left = QWidget()
        left.setMaximumWidth(280)
        ll = QVBoxLayout()
        
        # 工作模式
        mode_group = QGroupBox("工作模式")
        mode_layout = QVBoxLayout()
        self.mock_checkbox = QCheckBox("启用模拟模式 (无需真实串口)")
        self.mock_checkbox.stateChanged.connect(self.toggle_mock_mode)
        mode_layout.addWidget(self.mock_checkbox)
        mode_desc = QLabel("模拟模式生成6路虚拟数据")
        mode_desc.setWordWrap(True)
        mode_desc.setStyleSheet("color: gray; font-size: 9px;")
        mode_layout.addWidget(mode_desc)
        mode_group.setLayout(mode_layout)
        ll.addWidget(mode_group)
        
        # 全局设置
        sg = QGroupBox("全局设置")
        sl = QVBoxLayout()
        
        bl = QHBoxLayout()
        bl.addWidget(QLabel("波特率:"))
        self.baud_combo = QComboBox()
        self.baud_combo.addItems(['9600', '19200', '38400', '57600', '115200'])
        self.baud_combo.setCurrentText('115200')
        bl.addWidget(self.baud_combo)
        sl.addLayout(bl)
        
        algo_info = QLabel("<b>算法:</b> V1/V2/V4.2 同时运行")
        algo_info.setWordWrap(True)
        sl.addWidget(algo_info)
        
        self.scan_btn = QPushButton("扫描串口")
        self.scan_btn.clicked.connect(self.scan_ports)
        sl.addWidget(self.scan_btn)
        sg.setLayout(sl)
        ll.addWidget(sg)
        
        # 批处理
        bg = QGroupBox("批处理")
        bl2 = QVBoxLayout()
        self.conn_all = QPushButton("一键连接所有")
        self.conn_all.setStyleSheet("background-color: #4CAF50; color: white;")
        self.conn_all.clicked.connect(self.connect_all)
        self.disconn_all = QPushButton("一键断开所有")
        self.disconn_all.setStyleSheet("background-color: #f44336; color: white;")
        self.disconn_all.clicked.connect(self.disconnect_all)
        self.exp_all = QPushButton("一键导出所有")
        self.exp_all.setStyleSheet("background-color: #2196F3; color: white;")
        self.exp_all.clicked.connect(self.export_all)
        self.clr_all = QPushButton("一键清除所有")
        self.clr_all.clicked.connect(self.clear_all)
        bl2.addWidget(self.conn_all)
        bl2.addWidget(self.disconn_all)
        bl2.addWidget(self.exp_all)
        bl2.addWidget(self.clr_all)
        bg.setLayout(bl2)
        ll.addWidget(bg)
        
        # 页面导航
        pg = QGroupBox("页面 (6串口/页)")
        pl = QVBoxLayout()
        self.page_lbl = QLabel("第 1 / 1 页")
        self.page_lbl.setAlignment(Qt.AlignCenter)
        self.page_lbl.setFont(QFont("Arial", 11, QFont.Bold))
        nl = QHBoxLayout()
        self.prev_btn = QPushButton("◀")
        self.prev_btn.setMaximumWidth(40)
        self.prev_btn.clicked.connect(self.prev_page)
        self.next_btn = QPushButton("▶")
        self.next_btn.setMaximumWidth(40)
        self.next_btn.clicked.connect(self.next_page)
        nl.addWidget(self.prev_btn)
        nl.addWidget(self.page_lbl)
        nl.addWidget(self.next_btn)
        pl.addLayout(nl)
        pg.setLayout(pl)
        ll.addWidget(pg)
        
        # 可用串口
        ag = QGroupBox("已扫描到的串口")
        al2 = QVBoxLayout()
        self.avail_lbl = QLabel("正在扫描...")
        self.avail_lbl.setWordWrap(True)
        al2.addWidget(self.avail_lbl)
        ag.setLayout(al2)
        ll.addWidget(ag)
        
        # 统计
        stg = QGroupBox("状态")
        stl = QVBoxLayout()
        self.stat_lbl = QLabel("已连接: 0\n模拟: 0\n可用: 0")
        self.stat_lbl.setAlignment(Qt.AlignCenter)
        stl.addWidget(self.stat_lbl)
        stg.setLayout(stl)
        ll.addWidget(stg)
        
        ll.addStretch()
        left.setLayout(ll)
        
        # 右侧网格
        right = QWidget()
        self.grid = QGridLayout()
        self.grid.setSpacing(8)
        right.setLayout(self.grid)
        main_layout.addWidget(right)
        
        central.setLayout(main_layout)
        
        # 设置窗口属性
        self.setWindowTitle("V42 Algorithm Monitor - 多路串口监控系统")
        self.setGeometry(100, 100, 1400, 900)
        
        # 设置样式
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f0f0f0;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #cccccc;
                border-radius: 8px;
                margin-top: 1ex;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
            QPushButton {
                padding: 8px 16px;
                border: 1px solid #ccc;
                border-radius: 4px;
                background-color: #fff;
            }
            QPushButton:hover {
                background-color: #e6f3ff;
            }
            QPushButton:pressed {
                background-color: #cce6ff;
            }
        """)
    
    def show_default_grid(self):
        """显示默认的6个窗口"""
        default_ports = ['COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9']
        
        for i, port in enumerate(default_ports):
            w = PortPlotWidget(port)
            self.port_widgets[port] = w
            row, col = i // 3, i % 3
            self.grid.addWidget(w, row, col)
        
        self.update_nav_buttons()
    
    def toggle_mock_mode(self, state):
        """切换模拟模式"""
        self.is_mock_mode = state == Qt.Checked
        if self.is_mock_mode:
            self.disconnect_all()
            self.avail_lbl.setText("模拟模式：生成6路虚拟数据")
        else:
            self.scan_ports_async()
    
    def scan_ports_async(self):
        """异步扫描串口"""
        try:
            ports = [port.device for port in serial.tools.list_ports.comports()]
            self.available_ports = ports
            self.avail_lbl.setText(f"可用端口: {', '.join(ports) if ports else '无'}")
            
            # 创建分页
            self.page_ports = []
            for i in range(0, len(ports), 6):
                self.page_ports.append(ports[i:i+6])
            
            if not self.page_ports:
                self.page_ports = [[]]
            
            self.update_grid()
            self.update_stats()
            
        except Exception as e:
            print(f"扫描串口出错: {e}")
    
    def scan_ports(self):
        """扫描串口"""
        self.scan_ports_async()
    
    def update_grid(self):
        """更新网格显示"""
        # 清除现有窗口
        for i in reversed(range(self.grid.count())):
            item = self.grid.itemAt(i)
            if item and item.widget():
                item.widget().hide()
                self.grid.removeItem(item)
        
        # 显示当前页面的窗口
        if self.current_page < len(self.page_ports):
            current_ports = self.page_ports[self.current_page]
        else:
            current_ports = []
        
        for i, port in enumerate(current_ports[:6]):
            row, col = i // 3, i % 3
            
            if port not in self.port_widgets:
                w = PortPlotWidget(port)
                self.port_widgets[port] = w
            
            w = self.port_widgets[port]
            w.show()
            self.grid.addWidget(w, row, col)
        
        self.update_nav_buttons()
    
    def update_nav_buttons(self):
        """更新导航按钮"""
        self.prev_btn.setEnabled(self.current_page > 0)
        self.next_btn.setEnabled(self.current_page < len(self.page_ports) - 1)
        self.page_lbl.setText(f"第 {self.current_page + 1} / {len(self.page_ports)} 页")
    
    def prev_page(self):
        if self.current_page > 0:
            self.current_page -= 1
            self.update_grid()
    
    def next_page(self):
        if self.current_page < len(self.page_ports) - 1:
            self.current_page += 1
            self.update_grid()
    
    def connect_all(self):
        """连接所有端口"""
        if self.is_mock_mode:
            # 启动所有模拟线程
            patterns = ['sine', 'ramp', 'mixed', 'step', 'noise', 'mixed']
            for i, port in enumerate(self.port_widgets):
                if port not in self.mock_threads:
                    pattern = patterns[i % len(patterns)]
                    thread = MockDataThread(port, pattern)
                    thread.data_ready.connect(self.on_data_received)
                    self.mock_threads[port] = thread
                    thread.start()
                    self.port_widgets[port].set_connected(True)
        else:
            # 连接真实串口
            for port in self.available_ports:
                if port not in self.serial_threads:
                    try:
                        thread = SerialReaderThread(port, self.baudrate)
                        thread.data_received.connect(self.on_data_received)
                        self.serial_threads[port] = thread
                        thread.start()
                        self.port_widgets[port].set_connected(True)
                    except Exception as e:
                        print(f"连接 {port} 失败: {e}")
        
        self.update_stats()
    
    def disconnect_all(self):
        """断开所有连接"""
        # 停止串口线程
        for port, thread in list(self.serial_threads.items()):
            thread.stop()
            del self.serial_threads[port]
            if port in self.port_widgets:
                self.port_widgets[port].set_connected(False)
        
        # 停止模拟线程
        for port, thread in list(self.mock_threads.items()):
            thread.stop()
            del self.mock_threads[port]
            if port in self.port_widgets:
                self.port_widgets[port].set_connected(False)
        
        self.update_stats()
    
    def export_all(self):
        """导出所有数据"""
        # 创建导出文件夹
        export_folder = f"export_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        os.makedirs(export_folder, exist_ok=True)
        
        exported = 0
        for port, widget in self.port_widgets.items():
            if widget.data1:
                filename = widget.export_data(export_folder)
                if filename:
                    exported += 1
        
        if exported > 0:
            QMessageBox.information(self, "完成", f"已导出 {exported} 个端口的数据到:\n{export_folder}")
        else:
            QMessageBox.warning(self, "警告", "没有数据可导出")
    
    def clear_all(self):
        """清除所有数据"""
        cleared = 0
        skipped = 0
        
        for port, w in self.port_widgets.items():
            if w.is_locked:
                skipped += 1
                print(f"跳过锁定窗口 {port}")
            else:
                w.clear_data()
                cleared += 1
        
        msg = f"已清除 {cleared} 个窗口"
        if skipped > 0:
            msg += f"\n跳过 {skipped} 个锁定窗口"
        QMessageBox.information(self, "完成", msg)
    
    def prev_page(self):
        if self.current_page > 0:
            self.current_page -= 1
            self.update_grid()
    
    def next_page(self):
        if self.current_page < len(self.page_ports) - 1:
            self.current_page += 1
            self.update_grid()
    
    def update_stats(self):
        real = len(self.serial_threads)
        mock = sum(1 for w in self.port_widgets.values() if w.is_connected and self.is_mock_mode)
        avail = len(self.available_ports)
        locked = sum(1 for w in self.port_widgets.values() if w.is_locked)
        self.stat_lbl.setText(f"已连接: {real}\n模拟: {mock}\n可用: {avail}\n锁定: {locked}")
    
    def closeEvent(self, event):
        """确保所有线程和资源正确关闭"""
        print("正在关闭程序，停止所有线程...")
        
        # 停止模拟模式
        self.is_mock_mode = False
        
        # 停止所有串口线程
        for port, thread in list(self.serial_threads.items()):
            print(f"停止串口线程 {port}...")
            thread.stop()
        self.serial_threads.clear()
        
        # 停止所有模拟线程
        for port, thread in list(self.mock_threads.items()):
            print(f"停止模拟线程 {port}...")
            thread.stop()
        self.mock_threads.clear()
        
        print("所有线程已停止，程序关闭")
        event.accept()

def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    w = ResearchMonitor()
    w.show()
    print("="*60)
    print("🔬 Pocket CT v3.3 已启动")
    print("新特性:")
    print("• 3算法同时显示: V1/V2/V4.2")
    print("• L=蓝色, R=红色")
    print("• 动态坐标自适应")
    print("="*60)
    sys.exit(app.exec_())

if __name__ == '__main__':
    main()
