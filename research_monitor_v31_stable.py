#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pocket CT 研发监控系统 v3.1 - 6窗口固定布局
- 3×2网格固定显示
- 未检测到的串口灰显
- V1/V2/V4.2算法判定
- 切线标识报阳时间
- 曲线末端显示与最小值差值
- Excel导出(原始数据+中间值)
"""

import sys
import time
import os
from datetime import datetime
from collections import deque
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                            QHBoxLayout, QLabel, QPushButton, QComboBox,
                            QGroupBox, QGridLayout, QFileDialog, QMessageBox,
                            QFrame)
from PyQt5.QtCore import QTimer, Qt, pyqtSignal, QThread
from PyQt5.QtGui import QFont
import pyqtgraph as pg
from pyqtgraph import InfiniteLine
import serial
import serial.tools.list_ports
import numpy as np
from scipy import stats
import pandas as pd

class AlgorithmEngine:
    """算法引擎"""
    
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
        
        # 提取数据
        times, values = zip(*list(self.data_buffer))
        times = np.array(times)
        values = np.array(values)
        
        # 计算差值
        result['delta'] = values[-1] - np.min(values)
        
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

class MockDataThread(QThread):
    data_received = pyqtSignal(str, float, float)
    
    def __init__(self, port):
        super().__init__()
        self.port = port
        self._is_running = False
        self.base_l = 800
        self.base_r = 800
    
    def run(self):
        self._is_running = True
        while self._is_running:
            # 生成模拟数据
            l_val = self.base_l + np.random.randint(-50, 50)
            r_val = self.base_r + np.random.randint(-50, 50)
            
            # 偶尔产生阳性数据
            if np.random.random() < 0.05:
                l_val += np.random.randint(200, 500)
            if np.random.random() < 0.05:
                r_val += np.random.randint(200, 500)
            
            self.data_received.emit(self.port, l_val, r_val)
            time.sleep(0.1)
    
    def stop(self):
        self._is_running = False
        self.wait()

class PortPlotWidget(QFrame):
    def __init__(self, port_name):
        super().__init__()
        self.port_name = port_name
        self.is_connected = False
        
        # 数据存储
        self.data1 = deque(maxlen=100)
        self.data2 = deque(maxlen=100)
        self.time_data = deque(maxlen=100)
        
        # 算法引擎
        self.algo1 = AlgorithmEngine('V1')
        self.algo2 = AlgorithmEngine('V2')
        self.algo42 = AlgorithmEngine('V4.2')
        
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
        
        self.export_btn = QPushButton("导出")
        self.export_btn.clicked.connect(self.export_data)
        self.export_btn.setStyleSheet("background-color: #2196F3; color: white;")
        
        self.clear_btn = QPushButton("清除")
        self.clear_btn.clicked.connect(self.clear_data)
        self.clear_btn.setStyleSheet("background-color: #f44336; color: white;")
        
        btn_layout.addWidget(self.connect_btn)
        btn_layout.addWidget(self.export_btn)
        btn_layout.addWidget(self.clear_btn)
        
        layout.addLayout(btn_layout)
        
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
        
        # 计算相对时间
        start_time = self.time_data[0]
        relative_times = [(t - start_time) for t in self.time_data]
        
        # 运行算法
        for i, (t, v1, v2) in enumerate(zip(relative_times, self.data1, self.data2)):
            # L通道
            result1 = self.algo1.process(t, v1)
            result2 = self.algo2.process(t, v1)
            result42 = self.algo42.process(t, v1)
            
            # R通道
            result1_r = self.algo1.process(t, v2)
            result2_r = self.algo2.process(t, v2)
            result42_r = self.algo42.process(t, v2)
            
            # 更新标签（只显示最新结果）
            if i == len(self.data1) - 1:
                self.algo_labels['V1']['L'].setText(f"V1-L: {'●' if result1['positive'] else '○'}")
                self.algo_labels['V1']['L'].setStyleSheet(f"font-size: 8px; color: {'red' if result1['positive'] else 'gray'};")
                
                self.algo_labels['V2']['L'].setText(f"V2-L: {'●' if result2['positive'] else '○'}")
                self.algo_labels['V2']['L'].setStyleSheet(f"font-size: 8px; color: {'red' if result2['positive'] else 'gray'};")
                
                self.algo_labels['V4.2']['L'].setText(f"V4.2-L: {'●' if result42['positive'] else '○'}")
                self.algo_labels['V4.2']['L'].setStyleSheet(f"font-size: 8px; color: {'red' if result42['positive'] else 'gray'};")
                
                self.algo_labels['V1']['R'].setText(f"V1-R: {'●' if result1_r['positive'] else '○'}")
                self.algo_labels['V1']['R'].setStyleSheet(f"font-size: 8px; color: {'red' if result1_r['positive'] else 'gray'};")
                
                self.algo_labels['V2']['R'].setText(f"V2-R: {'●' if result2_r['positive'] else '○'}")
                self.algo_labels['V2']['R'].setStyleSheet(f"font-size: 8px; color: {'red' if result2_r['positive'] else 'gray'};")
                
                self.algo_labels['V4.2']['R'].setText(f"V4.2-R: {'●' if result42_r['positive'] else '○'}")
                self.algo_labels['V4.2']['R'].setStyleSheet(f"font-size: 8px; color: {'red' if result42_r['positive'] else 'gray'};")
    
    def clear_data(self):
        """清除数据"""
        self.data1.clear()
        self.data2.clear()
        self.time_data.clear()
        
        # 清除曲线
        self.curve1.setData([], [])
        self.curve2.setData([], [])
        
        # 重置算法引擎
        self.algo1.reset()
        self.algo2.reset()
        self.algo42.reset()
        
        # 重置标签
        for algo_name in self.algo_labels:
            for channel in self.algo_labels[algo_name]:
                self.algo_labels[algo_name][channel].setText(f"{algo_name}-{channel}: ○")
                self.algo_labels[algo_name][channel].setStyleSheet("font-size: 8px; color: gray;")
    
    def export_data(self):
        """导出数据"""
        if not self.data1:
            QMessageBox.warning(self, "警告", "没有数据")
            return
        
        # 选择保存位置
        filename = f"{self.port_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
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
                
                QMessageBox.information(self, "成功", f"数据已导出到:\n{file_path}")
                
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败:\n{e}")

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

if __name__ == '__main__':
    app = QApplication(sys.argv)
    monitor = ResearchMonitor()
    monitor.show()
    sys.exit(app.exec_())
