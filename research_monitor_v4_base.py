# -*- coding: utf-8 -*-
"""
Pocket CT 研发监控系统 v4.0 (基础版)
- 同时显示3个算法(V1/V2/V4.2)的报阳时间
- 数据格式：(1078,1276,43.0,520,456) 取前2个数作图
- 动态坐标自适应
- 窗口锁定和自定义文件名
"""

import sys
import os
import time
import random
import math
from datetime import datetime
from collections import deque
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                            QHBoxLayout, QLabel, QPushButton, QComboBox,
                            QGroupBox, QGridLayout, QFileDialog, QMessageBox,
                            QFrame, QCheckBox, QLineEdit, QSlider, QRadioButton)
from PyQt5.QtCore import QTimer, Qt, pyqtSignal, QThread
from PyQt5.QtGui import QFont
import pyqtgraph as pg
import numpy as np
import pandas as pd
import openpyxl
from openpyxl.styles import Font, Alignment
import serial
import serial.tools.list_ports

# ============== 算法引擎 ==============
class AlgorithmEngine:
    """算法引擎，实现V1、V2、V4.2算法"""
    
    def __init__(self):
        self.thresholds = {
            'V1': {'L': 800, 'R': 800},
            'V2': {'L': 1000, 'R': 1000},
            'V4.2': {'L': 1200, 'R': 1200}
        }
    
    def analyze_v1(self, l_vals, r_vals):
        """V1算法：简单阈值判断"""
        l_positive = any(v > self.thresholds['V1']['L'] for v in l_vals)
        r_positive = any(v > self.thresholds['V1']['R'] for v in r_vals)
        return l_positive, r_positive
    
    def analyze_v2(self, l_vals, r_vals):
        """V2算法：动态阈值判断"""
        if len(l_vals) < 5 or len(r_vals) < 5:
            return False, False
        
        l_avg = np.mean(l_vals[-5:])
        r_avg = np.mean(r_vals[-5:])
        l_std = np.std(l_vals[-5:])
        r_std = np.std(r_vals[-5:])
        
        l_threshold = l_avg + 2 * l_std if l_std > 0 else self.thresholds['V2']['L']
        r_threshold = r_avg + 2 * r_std if r_std > 0 else self.thresholds['V2']['R']
        
        l_positive = l_vals[-1] > l_threshold
        r_positive = r_vals[-1] > r_threshold
        
        return l_positive, r_positive
    
    def analyze_v42(self, l_vals, r_vals):
        """V4.2算法：趋势分析+阈值判断"""
        if len(l_vals) < 10 or len(r_vals) < 10:
            return False, False
        
        # 计算趋势
        l_trend = np.polyfit(range(10), l_vals[-10:], 1)[0]
        r_trend = np.polyfit(range(10), r_vals[-10:], 1)[0]
        
        # 计算动态阈值
        l_recent_avg = np.mean(l_vals[-5:])
        r_recent_avg = np.mean(r_vals[-5:])
        
        l_threshold = max(self.thresholds['V4.2']['L'], l_recent_avg + l_trend * 5)
        r_threshold = max(self.thresholds['V4.2']['R'], r_recent_avg + r_trend * 5)
        
        l_positive = l_vals[-1] > l_threshold and l_trend > 0
        r_positive = r_vals[-1] > r_threshold and r_trend > 0
        
        return l_positive, r_positive

# ============== 串口读取线程 ==============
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
                            # 解析数据格式 (v1,v2)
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
        self._is_running = False
        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
            except:
                pass
        self.wait()

# ============== 模拟数据线程 ==============
class MockDataThread(QThread):
    data_received = pyqtSignal(str, float, float)
    
    def __init__(self, port):
        super().__init__()
        self.port = port
        self._is_running = False
        self.base_l = random.randint(800, 1200)
        self.base_r = random.randint(800, 1200)
    
    def run(self):
        self._is_running = True
        while self._is_running:
            # 生成模拟数据
            l_val = self.base_l + random.randint(-50, 50)
            r_val = self.base_r + random.randint(-50, 50)
            
            # 偶尔产生阳性数据
            if random.random() < 0.05:
                l_val += random.randint(200, 500)
            if random.random() < 0.05:
                r_val += random.randint(200, 500)
            
            self.data_received.emit(self.port, l_val, r_val)
            time.sleep(0.1)
    
    def stop(self):
        self._is_running = False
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
        self.time_data = deque(maxlen=100)
        
        # 算法结果
        self.algo_results = {'V1': {'L': False, 'R': False},
                            'V2': {'L': False, 'R': False},
                            'V4.2': {'L': False, 'R': False}}
        
        # 算法引擎
        self.algorithm_engine = AlgorithmEngine()
        
        # 报阳时间记录
        self.positive_times = {'V1': {'L': None, 'R': None},
                              'V2': {'L': None, 'R': None},
                              'V4.2': {'L': None, 'R': None}}
        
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
        self.plot.setLabel('bottom', '时间 (s)')
        self.plot.showGrid(x=True, y=True, alpha=0.3)
        self.plot.setMaximumHeight(200)
        
        # 创建两条曲线
        self.curve1 = self.plot.plot(pen=pg.mkPen('b', width=2), name='L')
        self.curve2 = self.plot.plot(pen=pg.mkPen('r', width=2), name='R')
        
        # 添加图例
        self.plot.addLegend()
        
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
                label = QLabel(f"{algo_name}-{channel}: ○")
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
        
        # 添加数据
        self.data1.append(value1)
        self.data2.append(value2)
        self.time_data.append(current_time)
        
        # 更新曲线
        if len(self.time_data) > 0:
            # 计算相对时间（秒）
            relative_times = [(t - self.time_data[0]) for t in self.time_data]
            
            self.curve1.setData(relative_times, list(self.data1))
            self.curve2.setData(relative_times, list(self.data2))
            
            # 运行算法
            self.run_algorithms()
            
            # 自动调整坐标轴
            self.plot.autoRange()
    
    def run_algorithms(self):
        """运行所有算法"""
        if len(self.data1) < 2:
            return
        
        # 运行算法
        v1_result = self.algorithm_engine.analyze_v1(list(self.data1), list(self.data2))
        v2_result = self.algorithm_engine.analyze_v2(list(self.data1), list(self.data2))
        v42_result = self.algorithm_engine.analyze_v42(list(self.data1), list(self.data2))
        
        # 更新结果
        results = {
            'V1': v1_result,
            'V2': v2_result,
            'V4.2': v42_result
        }
        
        for algo_name, (l_pos, r_pos) in results.items():
            # 更新L通道
            if l_pos and not self.algo_results[algo_name]['L']:
                # 刚变为阳性
                self.positive_times[algo_name]['L'] = time.time()
                self.algo_results[algo_name]['L'] = True
                self.algo_labels[algo_name]['L'].setText(f"{algo_name}-L: ●")
                self.algo_labels[algo_name]['L'].setStyleSheet("font-size: 8px; color: red;")
            elif not l_pos and self.algo_results[algo_name]['L']:
                # 刚变为阴性
                self.algo_results[algo_name]['L'] = False
                self.algo_labels[algo_name]['L'].setText(f"{algo_name}-L: ○")
                self.algo_labels[algo_name]['L'].setStyleSheet("font-size: 8px; color: gray;")
            
            # 更新R通道
            if r_pos and not self.algo_results[algo_name]['R']:
                # 刚变为阳性
                self.positive_times[algo_name]['R'] = time.time()
                self.algo_results[algo_name]['R'] = True
                self.algo_labels[algo_name]['R'].setText(f"{algo_name}-R: ●")
                self.algo_labels[algo_name]['R'].setStyleSheet("font-size: 8px; color: red;")
            elif not r_pos and self.algo_results[algo_name]['R']:
                # 刚变为阴性
                self.algo_results[algo_name]['R'] = False
                self.algo_labels[algo_name]['R'].setText(f"{algo_name}-R: ○")
                self.algo_labels[algo_name]['R'].setStyleSheet("font-size: 8px; color: gray;")
    
    def clear_data(self):
        """清除数据"""
        self.data1.clear()
        self.data2.clear()
        self.time_data.clear()
        
        # 清除曲线
        self.curve1.setData([], [])
        self.curve2.setData([], [])
        
        # 重置算法结果
        for algo_name in self.algo_results:
            for channel in self.algo_results[algo_name]:
                self.algo_results[algo_name][channel] = False
                self.positive_times[algo_name][channel] = None
                self.algo_labels[algo_name][channel].setText(f"{algo_name}-{channel}: ○")
                self.algo_labels[algo_name][channel].setStyleSheet("font-size: 8px; color: gray;")
    
    def export_data(self):
        """导出数据"""
        if not self.data1:
            QMessageBox.warning(self, "警告", "没有数据")
            return
        
        # 获取文件名
        filename = self.filename_input.text().strip()
        if not filename:
            filename = f"{self.port_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        if not filename.endswith('.xlsx'):
            filename += '.xlsx'
        
        # 选择保存位置
        file_path, _ = QFileDialog.getSaveFileName(
            self, "保存数据", filename, "Excel文件 (*.xlsx)"
        )
        
        if file_path:
            try:
                # 准备数据
                data = []
                start_time = self.time_data[0] if self.time_data else time.time()
                
                for i in range(len(self.time_data)):
                    relative_time = self.time_data[i] - start_time
                    data.append({
                        '时间(s)': relative_time,
                        'L荧光值': self.data1[i],
                        'R荧光值': self.data2[i]
                    })
                
                # 创建DataFrame
                df = pd.DataFrame(data)
                
                # 创建Excel文件
                with pd.ExcelWriter(file_path, engine='openpyxl') as writer:
                    # 写入原始数据
                    df.to_excel(writer, sheet_name='原始数据', index=False)
                    
                    # 写入算法结果
                    algo_data = []
                    for algo_name in ['V1', 'V2', 'V4.2']:
                        for channel in ['L', 'R']:
                            positive_time = self.positive_times[algo_name][channel]
                            if positive_time:
                                relative_time = positive_time - start_time
                                algo_data.append({
                                    '算法': algo_name,
                                    '通道': channel,
                                    '报阳时间(s)': relative_time,
                                    '状态': '阳性'
                                })
                    
                    if algo_data:
                        algo_df = pd.DataFrame(algo_data)
                        algo_df.to_excel(writer, sheet_name='算法结果', index=False)
                    
                    # 设置列宽
                    for sheet_name in writer.sheets:
                        worksheet = writer.sheets[sheet_name]
                        for column in worksheet.columns:
                            max_length = 0
                            for cell in column:
                                try:
                                    if len(str(cell.value)) > max_length:
                                        max_length = len(str(cell.value))
                                except:
                                    pass
                            adjusted_width = min(max_length + 2, 20)
                            worksheet.column_dimensions[column[0].column_letter].width = adjusted_width
                
                QMessageBox.information(self, "成功", f"数据已导出到:\n{file_path}")
                
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败:\n{e}")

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
        self.show_default_grid()
    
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
        mode_group.setLayout(mode_layout)
        ll.addWidget(mode_group)
        
        # 串口信息
        self.info_group = QGroupBox("串口信息")
        info_layout = QVBoxLayout()
        self.avail_label = QLabel("可用端口: 无")
        info_layout.addWidget(self.avail_label)
        self.stats_label = QLabel("连接状态: 0/0")
        info_layout.addWidget(self.stats_label)
        self.info_group.setLayout(info_layout)
        ll.addWidget(self.info_group)
        
        # 操作按钮
        btn_group = QGroupBox("操作")
        btn_layout = QVBoxLayout()
        
        self.scan_btn = QPushButton("扫描串口")
        self.scan_btn.clicked.connect(self.scan_ports)
        btn_layout.addWidget(self.scan_btn)
        
        self.connect_all_btn = QPushButton("连接所有")
        self.connect_all_btn.clicked.connect(self.connect_all)
        self.connect_all_btn.setStyleSheet("background-color: #4CAF50; color: white;")
        btn_layout.addWidget(self.connect_all_btn)
        
        self.disconnect_all_btn = QPushButton("断开所有")
        self.disconnect_all_btn.clicked.connect(self.disconnect_all)
        self.disconnect_all_btn.setStyleSheet("background-color: #f44336; color: white;")
        btn_layout.addWidget(self.disconnect_all_btn)
        
        self.export_all_btn = QPushButton("导出所有")
        self.export_all_btn.clicked.connect(self.export_all)
        self.export_all_btn.setStyleSheet("background-color: #2196F3; color: white;")
        btn_layout.addWidget(self.export_all_btn)
        
        self.clear_all_btn = QPushButton("清除所有")
        self.clear_all_btn.clicked.connect(self.clear_all)
        self.clear_all_btn.setStyleSheet("background-color: #FF9800; color: white;")
        btn_layout.addWidget(self.clear_all_btn)
        
        btn_group.setLayout(btn_layout)
        ll.addWidget(btn_group)
        
        # 页面导航
        nav_group = QGroupBox("页面导航")
        nav_layout = QVBoxLayout()
        self.page_label = QLabel("第 1 / 1 页")
        self.page_label.setAlignment(Qt.AlignCenter)
        nav_layout.addWidget(self.page_label)
        
        page_btn_layout = QHBoxLayout()
        self.prev_btn = QPushButton("上一页")
        self.prev_btn.clicked.connect(self.prev_page)
        self.next_btn = QPushButton("下一页")
        self.next_btn.clicked.connect(self.next_page)
        page_btn_layout.addWidget(self.prev_btn)
        page_btn_layout.addWidget(self.next_btn)
        nav_layout.addLayout(page_btn_layout)
        
        nav_group.setLayout(nav_layout)
        ll.addWidget(nav_group)
        
        ll.addStretch()
        left.setLayout(ll)
        main_layout.addWidget(left)
        
        # 右侧网格区域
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
            self.avail_label.setText("可用端口: 模拟模式")
        else:
            self.scan_ports()
    
    def scan_ports(self):
        """扫描串口"""
        if self.is_mock_mode:
            return
        
        try:
            ports = [port.device for port in serial.tools.list_ports.comports()]
            self.available_ports = ports
            self.avail_label.setText(f"可用端口: {', '.join(ports) if ports else '无'}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"扫描串口失败:\n{e}")
    
    def connect_all(self):
        """连接所有端口"""
        if self.is_mock_mode:
            # 启动所有模拟线程
            for port in self.port_widgets:
                if port not in self.mock_threads:
                    thread = MockDataThread(port)
                    thread.data_received.connect(self.on_data_received)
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
        exported = 0
        for port, widget in self.port_widgets.items():
            if widget.data1:
                widget.export_data()
                exported += 1
        
        QMessageBox.information(self, "完成", f"已导出 {exported} 个端口的数据")
    
    def clear_all(self):
        """清除所有数据"""
        for widget in self.port_widgets.values():
            widget.clear_data()
    
    def prev_page(self):
        """上一页"""
        pass  # 暂时不实现分页
    
    def next_page(self):
        """下一页"""
        pass  # 暂时不实现分页
    
    def update_nav_buttons(self):
        """更新导航按钮"""
        self.prev_btn.setEnabled(False)
        self.next_btn.setEnabled(False)
        self.page_label.setText("第 1 / 1 页")
    
    def update_stats(self):
        """更新统计信息"""
        connected = 0
        total = len(self.port_widgets)
        
        for widget in self.port_widgets.values():
            if widget.is_connected:
                connected += 1
        
        self.stats_label.setText(f"连接状态: {connected}/{total}")
    
    def on_data_received(self, port, value1, value2):
        """处理接收到的数据"""
        if port in self.port_widgets:
            self.port_widgets[port].add_data(value1, value2)
    
    def closeEvent(self, event):
        """关闭事件"""
        self.disconnect_all()
        event.accept()

# ============== 主程序 ==============
if __name__ == '__main__':
    app = QApplication(sys.argv)
    monitor = ResearchMonitor()
    monitor.show()
    sys.exit(app.exec_())
