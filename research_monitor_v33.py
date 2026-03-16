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
                            QFrame, QCheckBox)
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
        
        if self.algorithm == 'V1':
            result['positive'] = result['delta'] > 3.33
        elif self.algorithm == 'V2':
            threshold = 3.33 if t <= 12 else 1.67
            result['positive'] = result['delta'] > threshold
        elif self.algorithm == 'V4.2':
            slope, intercept, r_value, p_value, std_err = stats.linregress(times, values)
            correl = abs(r_value) if r_value else 0
            conv = 1 - (np.std(values) / np.mean(values)) if np.mean(values) != 0 else 0
            criterion = (slope >= 3.0) and (correl > 0.7) and (conv > 0.7)
            if criterion:
                self.positive_count += 1
            else:
                self.positive_count = 0
            result.update({'slope': slope, 'correl': correl, 'conv': conv, 
                          'positive': self.positive_count >= 3})
        
        if result['positive'] and self.positive_time is None:
            self.positive_time = t
        
        result['positive_time'] = self.positive_time
        self.history.append(result)
        return result

# ============== 模拟数据生成器（修复资源泄漏）=============
class MockDataGenerator(QThread):
    data_ready = pyqtSignal(str, float, float)
    
    def __init__(self, port_name, base_v1=1200, base_v2=1800, pattern='sine'):
        super().__init__()
        self.port_name = port_name
        self.base_v1 = base_v1
        self.base_v2 = base_v2
        self.pattern = pattern
        self._is_running = False
        self.start_time = time.time()
    
    def run(self):
        self._is_running = True
        last_emit_time = 0
        
        while self._is_running:
            try:
                t = time.time() - self.start_time
                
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
        self.quit()
        if not self.wait(500):
            print(f"警告: {self.port} 线程未能正常停止，强制终止")
            self.terminate()
            self.wait(100)

# ============== 单个串口绘图窗口 - 显示3算法 ==============
class PortPlotWidget(QFrame):
    def __init__(self, port_name, parent=None):
        super().__init__(parent)
        self.port_name = port_name
        self.start_time = time.time()
        self.is_connected = False
        self.has_data = False
        self.is_locked = False  # 窗口锁定状态
        
        self.data1, self.data2 = [], []
        
        # 3个算法引擎（L和R各一套）
        self.engines = {
            'V1': {'L': AlgorithmEngine('V1'), 'R': AlgorithmEngine('V1')},
            'V2': {'L': AlgorithmEngine('V2'), 'R': AlgorithmEngine('V2')},
            'V4.2': {'L': AlgorithmEngine('V4.2'), 'R': AlgorithmEngine('V4.2')}
        }
        
        self.positive_lines = {'V1': {'L': None, 'R': None},
                               'V2': {'L': None, 'R': None},
                               'V4.2': {'L': None, 'R': None}}
        
        self.setFrameStyle(QFrame.StyledPanel | QFrame.Sunken)
        self.setMinimumSize(480, 400)
        self.setup_ui()
        # 默认显示，不隐藏
    
    def setup_ui(self):
        layout = QVBoxLayout()
        layout.setSpacing(4)
        layout.setContentsMargins(6, 6, 6, 6)
        
        # === 标题行 ===
        title_layout = QHBoxLayout()
        self.title_label = QLabel(f"<b>{self.port_name}</b>")
        self.title_label.setFont(QFont("Arial", 12, QFont.Bold))
        
        self.status_label = QLabel("●")
        self.status_label.setStyleSheet("color: gray;")
        
        title_layout.addWidget(self.title_label)
        title_layout.addStretch()
        title_layout.addWidget(self.status_label)
        layout.addLayout(title_layout)
        
        # === 3个算法结果显示 - 单行紧凑显示 ===
        algo_layout = QHBoxLayout()
        algo_layout.setSpacing(10)
        
        self.algo_labels = {}
        for algo_name in ['V1', 'V2', 'V4.2']:
            # 每个算法一个小区域
            algo_box = QVBoxLayout()
            algo_box.setSpacing(0)
            
            # 算法名称
            name_lbl = QLabel(f"<b>{algo_name}</b>")
            name_lbl.setFont(QFont("Arial", 8))
            name_lbl.setAlignment(Qt.AlignCenter)
            
            # L/R结果
            lr_layout = QHBoxLayout()
            lr_layout.setSpacing(3)
            
            l_lbl = QLabel("L:--")
            l_lbl.setFont(QFont("Arial", 8))
            l_lbl.setStyleSheet("color: blue;")
            
            r_lbl = QLabel("R:--")
            r_lbl.setFont(QFont("Arial", 8))
            r_lbl.setStyleSheet("color: red;")
            
            lr_layout.addWidget(l_lbl)
            lr_layout.addWidget(r_lbl)
            
            algo_box.addWidget(name_lbl)
            algo_box.addLayout(lr_layout)
            
            algo_layout.addLayout(algo_box)
            self.algo_labels[algo_name] = {'L': l_lbl, 'R': r_lbl}
        
        algo_layout.addStretch()
        layout.addLayout(algo_layout)
        
        # === 文件名输入框 ===
        filename_layout = QHBoxLayout()
        filename_layout.addWidget(QLabel("文件名:"))
        self.filename_input = QLineEdit()
        self.filename_input.setPlaceholderText(f"默认: {self.port_name}")
        self.filename_input.setMaximumWidth(150)
        filename_layout.addWidget(self.filename_input)
        filename_layout.addStretch()
        layout.addLayout(filename_layout)
        
        # === 绘图区域 ===
        self.plot = pg.PlotWidget()
        self.plot.setBackground('w')
        self.plot.showGrid(x=True, y=True, alpha=0.3)
        self.plot.setLabel('left', 'Value', fontsize=8)
        self.plot.setLabel('bottom', 'Time(min)', fontsize=8)
        self.plot.setMinimumHeight(180)
        self.plot.getAxis('bottom').setTickFont(QFont("Arial", 8))
        self.plot.getAxis('left').setTickFont(QFont("Arial", 8))
        
        self.curve1 = self.plot.plot(pen=pg.mkPen(color=(0, 0, 255), width=1.5), name='L')
        self.curve2 = self.plot.plot(pen=pg.mkPen(color=(255, 0, 0), width=1.5), name='R')
        
        self.delta_text1 = pg.TextItem(text="ΔL=--", anchor=(1, 0), color=(0, 0, 255))
        self.delta_text2 = pg.TextItem(text="ΔR=--", anchor=(1, 1), color=(255, 0, 0))
        self.plot.addItem(self.delta_text1)
        self.plot.addItem(self.delta_text2)
        
        layout.addWidget(self.plot, 1)
        
        # === 按钮 ===
        btn_layout = QHBoxLayout()
        
        self.connect_btn = QPushButton("连接")
        self.connect_btn.setMaximumWidth(50)
        self.connect_btn.clicked.connect(self.toggle_connection)
        
        self.export_btn = QPushButton("导出")
        self.export_btn.setMaximumWidth(50)
        self.export_btn.clicked.connect(self.export_data)
        
        self.clear_btn = QPushButton("清除")
        self.clear_btn.setMaximumWidth(50)
        self.clear_btn.clicked.connect(self.clear_data)
        
        # 锁定按钮
        self.lock_btn = QPushButton("🔓")
        self.lock_btn.setMaximumWidth(40)
        self.lock_btn.setToolTip("点击锁定窗口，防止批量操作清除")
        self.lock_btn.clicked.connect(self.toggle_lock)
        
        btn_layout.addWidget(self.connect_btn)
        btn_layout.addWidget(self.export_btn)
        btn_layout.addWidget(self.clear_btn)
        btn_layout.addWidget(self.lock_btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)
        
        self.setLayout(layout)
    
    def toggle_connection(self):
        main = self.window()
        if main and hasattr(main, 'toggle_port_connection'):
            main.toggle_port_connection(self.port_name)
    
    def set_connected(self, connected, is_real=True):
        self.is_connected = connected
        if connected:
            color = "green" if is_real else "blue"
            text = "●" if is_real else "◆"
            self.status_label.setText(text)
            self.status_label.setStyleSheet(f"color: {color};")
            self.connect_btn.setText("断开")
        else:
            self.status_label.setText("●")
            self.status_label.setStyleSheet("color: gray;")
            self.connect_btn.setText("连接")
    
    def add_data(self, value1, value2):
        t = (time.time() - self.start_time) / 60.0
        
        # 首次接收到数据时自动锁定窗口
        if not self.has_data and not self.is_locked:
            self.is_locked = True
            self.lock_btn.setText("🔒")
            self.lock_btn.setStyleSheet("background-color: #ff9800; color: white;")
            self.lock_btn.setToolTip("窗口已锁定（首次收到数据），批量操作将跳过此窗口")
            self.setStyleSheet("QFrame { border: 2px solid #ff9800; }")
            print(f"{self.port_name}: 首次收到数据，自动锁定窗口")
        
        self.has_data = True
        
        self.data1.append((t, value1))
        self.data2.append((t, value2))
        
        if len(self.data1) > 3000:
            self.data1, self.data2 = self.data1[-2000:], self.data2[-2000:]
        
        # 处理3个算法
        for algo_name in ['V1', 'V2', 'V4.2']:
            r1 = self.engines[algo_name]['L'].process(t, value1)
            r2 = self.engines[algo_name]['R'].process(t, value2)
            self._check_positive(algo_name, 'L', r1)
            self._check_positive(algo_name, 'R', r2)
        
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
            self.delta_text1.setPos(t, value1)
        if y2:
            delta2 = value2 - min(y2)
            self.delta_text2.setText(f"ΔR={delta2:.0f}")
            self.delta_text2.setPos(t, value2)
        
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
                
                pd.DataFrame(data).to_excel(filename, index=False)
                
                if not default_folder:
                    QMessageBox.information(self, "成功", f"已导出:\n{filename}")
                
                print(f"导出成功: {filename}")
                return filename
                
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败:\n{e}")
                return None
        return None
    
    def clear_data(self, force=False):
        """清除数据，如果force=True则忽略锁定"""
        if self.is_locked and not force:
            print(f"{self.port_name}: 窗口已锁定，跳过清除")
            return False
        
        self.data1, self.data2 = []
        
        # 重置所有算法引擎
        for algo in ['V1', 'V2', 'V4.2']:
            self.engines[algo]['L'].reset()
            self.engines[algo]['R'].reset()
        
        self.curve1.setData([], [])
        self.curve2.setData([], [])
        
        # 清除所有标记线
        for algo_name in ['V1', 'V2', 'V4.2']:
            for ch in ['L', 'R']:
                if self.positive_lines[algo_name][ch]:
                    self.plot.removeItem(self.positive_lines[algo_name][ch])
                    self.positive_lines[algo_name][ch] = None
        
        self.delta_text1.setText("ΔL=--")
        self.delta_text2.setText("ΔR=--")
        
        # 重置显示
        for algo_name in ['V1', 'V2', 'V4.2']:
            self.algo_labels[algo_name]['L'].setText("L:--")
            self.algo_labels[algo_name]['R'].setText("R:--")
        
        self.start_time = time.time()
        self.has_data = False
        return True

    def toggle_lock(self):
        """切换锁定状态"""
        self.is_locked = not self.is_locked
        if self.is_locked:
            self.lock_btn.setText("🔒")
            self.lock_btn.setStyleSheet("background-color: #ff9800; color: white;")
            self.lock_btn.setToolTip("窗口已锁定，批量操作将跳过此窗口")
            # 视觉反馈：边框变色
            self.setStyleSheet("QFrame { border: 2px solid #ff9800; }")
        else:
            self.lock_btn.setText("🔓")
            self.lock_btn.setStyleSheet("")
            self.lock_btn.setToolTip("点击锁定窗口，防止批量操作清除")
            self.setStyleSheet("")
        print(f"{self.port_name}: {'锁定' if self.is_locked else '解锁'}")
        return True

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
        self.setup_ui()
        # 延迟扫描，避免启动卡死
        QTimer.singleShot(100, self.delayed_init)
    
    def delayed_init(self):
        """延迟初始化，避免启动时卡死"""
        print("正在初始化...")
        # 显示默认的6个模拟端口位置（灰色未激活状态）
        self.show_default_grid()
        # 后台扫描真实串口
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
        rl = QVBoxLayout()
        self.grid_container = QWidget()
        self.grid = QGridLayout()
        self.grid.setSpacing(8)
        self.grid_container.setLayout(self.grid)
        rl.addWidget(self.grid_container)
        right.setLayout(rl)
        
        main_layout.addWidget(left)
        main_layout.addWidget(right, 1)
        central.setLayout(main_layout)
        
        self.setWindowTitle("Pocket CT v3.3 (3算法同时显示)")
        self.resize(1600, 1000)
    
    def toggle_mock_mode(self, state):
        self.is_mock_mode = (state == Qt.Checked)
        if self.is_mock_mode:
            self.start_mock_data()
        else:
            self.stop_mock_data()
        self.scan_ports()
    
    def start_mock_data(self):
        print("启动模拟模式...")
        configs = [
            ('COM4', 1200, 1800, 'sine'),
            ('COM5', 1500, 1600, 'ramp'),
            ('COM6', 1300, 1900, 'mixed'),
            ('COM7', 1400, 1700, 'step'),
            ('COM8', 1100, 2000, 'noise'),
            ('COM9', 1250, 1750, 'sine')
        ]
        for port, b1, b2, pat in configs:
            t = MockDataGenerator(port, b1, b2, pat)
            t.data_ready.connect(self.on_mock_data)
            self.mock_threads[port] = t
            t.start()
        print("6路模拟数据已启动")
    
    def stop_mock_data(self):
        for t in self.mock_threads.values():
            t.stop()
        self.mock_threads.clear()
        print("模拟数据已停止")
    
    def on_mock_data(self, port, v1, v2):
        if port in self.port_widgets and self.port_widgets[port].is_connected:
            self.port_widgets[port].add_data(v1, v2)
    
    def show_default_grid(self):
        """显示默认的6个占位窗口（未激活状态）"""
        # 默认显示COM4-COM9的占位符
        default_ports = ['COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9']
        for i, port in enumerate(default_ports):
            row, col = i // 3, i % 3
            if port not in self.port_widgets:
                w = PortPlotWidget(port)
                self.port_widgets[port] = w
            w = self.port_widgets[port]
            w.show()
            self.grid.addWidget(w, row, col)
        self.page_lbl.setText("第 1 / 1 页")
    
    def scan_ports_async(self):
        """异步扫描串口，避免阻塞UI"""
        print("正在扫描串口...")
        self.available_ports = []
        
        if not self.is_mock_mode:
            try:
                # 使用较短的超时，避免阻塞
                ports = list(serial.tools.list_ports.comports())
                for p in ports:
                    self.available_ports.append(p.device)
            except Exception as e:
                print(f"扫描串口出错: {e}")
        else:
            self.available_ports = ['COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9']
        
        print(f"扫描完成: {self.available_ports}")
        
        # 更新可用端口显示
        if self.available_ports:
            self.avail_lbl.setText(f"{', '.join(self.available_ports)}")
        else:
            self.avail_lbl.setText("无真实串口，请启用模拟模式")
        
        self.update_stats()
    
    def scan_ports(self):
        """手动扫描按钮调用"""
        self.scan_ports_async()
        QMessageBox.information(self, "扫描完成", f"发现 {len(self.available_ports)} 个串口")
    
    def update_grid(self):
        for i in reversed(range(self.grid.count())):
            item = self.grid.itemAt(i)
            if item and item.widget():
                item.widget().hide()
                self.grid.removeItem(item)
        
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
        
        self.prev_btn.setEnabled(self.current_page > 0)
        self.next_btn.setEnabled(self.current_page < len(self.page_ports) - 1)
        self.page_lbl.setText(f"第 {self.current_page + 1} / {len(self.page_ports)} 页")
    
    def toggle_port_connection(self, port):
        if self.is_mock_mode:
            if port in self.port_widgets:
                w = self.port_widgets[port]
                if w.is_connected:
                    w.set_connected(False, False)
                else:
                    w.set_connected(True, False)
                    w.start_time = time.time()
        else:
            if port in self.serial_threads and self.serial_threads[port].isRunning():
                self.disconnect_port(port)
            else:
                self.connect_port(port)
        self.update_stats()
    
    def connect_port(self, port):
        if port in self.serial_threads:
            return
        try:
            try:
                test = serial.Serial(port=port, baudrate=int(self.baud_combo.currentText()), timeout=1)
                test.close()
            except:
                if port in self.port_widgets:
                    self.port_widgets[port].status_label.setText("✗")
                    self.port_widgets[port].status_label.setStyleSheet("color: orange;")
                return
            
            t = SerialReaderThread(port, int(self.baud_combo.currentText()))
            t.data_received.connect(self.on_real_data)
            self.serial_threads[port] = t
            t.start()
            
            if port in self.port_widgets:
                self.port_widgets[port].set_connected(True, True)
            self.update_stats()
        except Exception as e:
            print(f"连接失败 {port}: {e}")
    
    def disconnect_port(self, port):
        if port in self.serial_threads:
            self.serial_threads[port].stop()
            del self.serial_threads[port]
        if port in self.port_widgets:
            self.port_widgets[port].set_connected(False)
        self.update_stats()
    
    def on_real_data(self, port, v1, v2):
        if port in self.port_widgets:
            self.port_widgets[port].add_data(v1, v2)
    
    def connect_all(self):
        if self.current_page >= len(self.page_ports):
            return
        ports = self.page_ports[self.current_page]
        c = 0
        for p in ports:
            if self.is_mock_mode:
                if p in self.port_widgets and not self.port_widgets[p].is_connected:
                    self.port_widgets[p].set_connected(True, False)
                    self.port_widgets[p].start_time = time.time()
                    c += 1
            else:
                if p not in self.serial_threads:
                    self.connect_port(p)
                    c += 1
        QMessageBox.information(self, "完成", f"已连接 {c} 个")
        self.update_stats()
    
    def disconnect_all(self):
        """一键断开所有未锁定的窗口"""
        skipped = 0
        disconnected = 0
        
        if self.is_mock_mode:
            for port, w in self.port_widgets.items():
                if w.is_connected:
                    if w.is_locked:
                        skipped += 1
                        print(f"跳过锁定窗口 {port}")
                    else:
                        w.set_connected(False)
                        disconnected += 1
        else:
            for port in list(self.serial_threads.keys()):
                if port in self.port_widgets and self.port_widgets[port].is_locked:
                    skipped += 1
                    print(f"跳过锁定窗口 {port}")
                else:
                    self.disconnect_port(port)
                    disconnected += 1
        
        msg = f"已断开 {disconnected} 个窗口"
        if skipped > 0:
            msg += f"\n跳过 {skipped} 个锁定窗口"
        QMessageBox.information(self, "完成", msg)
        self.update_stats()
    
    def export_all(self):
        """一键导出所有窗口数据，使用各自自定义的文件名"""
        folder = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if not folder:
            return
        
        c, failed = 0, 0
        for port, w in self.port_widgets.items():
            if w.data1:
                try:
                    result = w.export_data(default_folder=folder)
                    if result:
                        c += 1
                    else:
                        failed += 1
                except Exception as e:
                    print(f"导出失败 {port}: {e}")
                    failed += 1
        
        msg = f"已导出 {c} 个文件到:\n{folder}"
        if failed > 0:
            msg += f"\n\n{failed} 个窗口导出失败"
        QMessageBox.information(self, "完成", msg)
    
    def clear_all(self):
        """一键清除所有未锁定的窗口"""
        skipped = 0
        cleared = 0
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
