#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pocket CT 研发监控系统 v4.1 Enhanced
- 增强版界面：可拖拽窗口数量控制条 (1,2,4,6,12,16,20,24窗口)
- 自适应窗口布局系统
- 修复锁定状态下的按钮控制问题  
- 增强Excel和CSV输出功能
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
                            QFrame, QCheckBox, QLineEdit, QSlider, QRadioButton,
                            QSpinBox, QScrollArea)
from PyQt5.QtCore import QTimer, Qt, pyqtSignal, QThread
from PyQt5.QtGui import QFont, QIcon
import pyqtgraph as pg
from pyqtgraph import InfiniteLine
import serial
import serial.tools.list_ports
import numpy as np
from scipy import stats
from scipy.stats import linregress
import pandas as pd
import openpyxl
from openpyxl.utils import get_column_letter

# ============== 算法引擎 ==============
from algorithm_engine import AlgorithmEngine as AlgorithmEngineModule

# 保留旧的AlgorithmEngine类用于兼容
class AlgorithmEngine:
    def __init__(self, algorithm='V4.2'):
        self.algorithm = algorithm
        self.reset()
    
    def reset(self):
        self.data_buffer = deque(maxlen=20)
        self.positive_count = 0
        self.positive_time = None
        self.history = []
        # V1算法需要的额外数据
        self.initial_value = None
        self.normalized_buffer = deque(maxlen=10)  # H列：差值均一化数据
    
    def process(self, t, value):
        self.data_buffer.append((t, value))
        result = {'time': t, 'value': value, 'delta': None, 'slope': None, 
                 'correl': None, 'conv': None, 'positive': False, 'positive_time': self.positive_time}
        
        if len(self.data_buffer) < 2:
            return result
        
        # 记录初始值（A列第一个数据）
        if self.initial_value is None:
            self.initial_value = value
        
        # 计算Delta (B12-B2)
        delta = value - self.initial_value
        result['delta'] = delta
        
        # 计算差值均一化数据（H列）
        if len(self.data_buffer) >= 2:
            # 计算相邻差值并均一化
            recent_data = list(self.data_buffer)[-10:]
            if len(recent_data) >= 2:
                differences = []
                for i in range(1, len(recent_data)):
                    diff = recent_data[i][1] - recent_data[i-1][1]
                    differences.append(diff)
                
                # 均一化处理
                if differences:
                    mean_diff = np.mean(differences)
                    std_diff = np.std(differences)
                    if std_diff > 0:
                        normalized = [(d - mean_diff) / std_diff for d in differences]
                    else:
                        normalized = [0] * len(differences)
                    
                    self.normalized_buffer = deque(normalized, maxlen=10)
        
        if self.algorithm == 'V1':
            result['positive'] = self._v1_algorithm(delta, value)
        elif self.algorithm == 'V2':
            result['positive'] = self._v2_algorithm(delta, t)
        elif self.algorithm == 'V4.2':
            result['positive'] = self._v4_2_algorithm(t, value)
        
        if result['positive'] and self.positive_time is None:
            self.positive_time = t
        
        result['positive_time'] = self.positive_time
        self.history.append(result)
        return result
    
    def _v1_algorithm(self, t, value):
        """V1算法 - 时间窗口三次循环判断版本"""
        if len(self.data_buffer) < 41:
            return False
        
        try:
            recent_data = list(self.data_buffer)[-41:]
            times = [point[0] for point in recent_data]
            values = [point[1] for point in recent_data]
            
            if len(self.data_buffer) >= 2:
                all_data = list(self.data_buffer)
                base_value = all_data[1][1] if len(all_data) > 1 else values[0]
            else:
                base_value = values[0]
            
            j15 = self._calculate_window_j15(values[0:20], base_value, "窗口1(0-19)")
            j25 = self._calculate_window_j15(values[10:30], base_value, "窗口2(10-29)")
            j35 = self._calculate_window_j15(values[20:40], base_value, "窗口3(20-39)")
            
            if j15 + j25 + j35 > 0:
                result = True
            else:
                result = False
            
            return result
            
        except Exception as e:
            return False
    
    def _calculate_window_j15(self, window_values, base_value, window_name):
        """计算单个时间窗口的J15值"""
        try:
            if len(window_values) < 10:
                return 0
            
            deltas = [value - base_value for value in window_values]
            j12 = np.mean(deltas) if deltas else 0
            j13 = np.std(deltas, ddof=1) if len(deltas) > 1 else 0
            
            if j12 == 0 and j13 == 0:
                j15 = 0
            elif j13 == 0:
                if j12 > 5/3:
                    j15 = 1
                else:
                    j15 = -1
            else:
                if j12 > 5/3 and (j12 / j13) > (1 / 0.7):
                    j15 = 1
                else:
                    j15 = -1
            
            return j15
            
        except Exception as e:
            return 0
    
    def _v2_algorithm(self, t, value):
        """V2算法 - 时间相关阈值版本"""
        if len(self.data_buffer) < 20:
            return False
        
        try:
            recent_data = list(self.data_buffer)[-20:]
            times = [point[0] for point in recent_data]
            values = [point[1] for point in recent_data]
            
            current_time = t
            
            if current_time <= 8.0:
                threshold = 10/3
                required_positive = 3
            else:
                threshold = 5/3
                required_positive = 2
            
            positive_windows = 0
            
            for window_start in range(0, min(len(values)-10, 10), 10):
                window_end = window_start + 10
                window_values = values[window_start:window_end]
                
                if len(window_values) >= 10:
                    j15_value = self._calculate_window_j15(window_values, values[0], f"V2窗口{window_start//10+1}")
                    if j15_value > 0:
                        positive_windows += 1
            
            result = positive_windows >= required_positive
            return result
            
        except Exception as e:
            return False
    
    def _v4_2_algorithm(self, t, value):
        """V4.2算法 - 线性回归统计分析"""
        if len(self.data_buffer) < 20:
            return False
        
        try:
            recent_data = list(self.data_buffer)[-20:]
            times = [point[0] for point in recent_data]
            values = [point[1] for point in recent_data]
            
            if len(times) != len(values) or len(values) < 10:
                return False
            
            slope, intercept, r_value, p_value, std_err = linregress(times, values)
            result = {
                'slope': slope,
                'r_value': r_value,
                'std_err': std_err
            }
            
            # V4.2判断条件
            if slope > 5/3 and abs(r_value) > 0.7 and std_err/slope < 0.7 if slope != 0 else False:
                return True
            else:
                return False
            
        except Exception as e:
            return False

# ============== 数据保存器 ==============
class DataSaver:
    def __init__(self, main_window):
        self.main_window = main_window
        
    def export_enhanced_excel(self, port, data_history):
        """增强的Excel导出功能 - 包含原始数据和算法判值"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"enhanced_data_{port}_{timestamp}.xlsx"
            filepath = os.path.join("data_output", filename)
            
            os.makedirs("data_output", exist_ok=True)
            
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = f"{port}_Enhanced_Data"
            
            # 表头
            headers = [
                "A_原始数据", "B_V1_L判断", "C_V1_R判断", "D_V2_L判断", "E_V2_R判断", 
                "F_V4.2_L判断", "G_V4.2_R判断", "H_Δ荧光值_L", "I_Δ荧光值_R",
                "J_时间(min)", "K_L荧光值", "L_R荧光值", "M_温度", "N_L暗值", "O_R暗值",
                "P_L_B值", "Q_R_B值", "R_L_B_avg", "S_R_B_avg", "T_L_B_stdev", 
                "U_R_B_stdev", "V_周期", "W_备注"
            ]
            
            for col, header in enumerate(headers, 1):
                ws.cell(row=1, column=col, value=header)
            
            # 数据行
            for row_idx, data_point in enumerate(data_history, 2):
                ws.cell(row=row_idx, column=1, value=str(data_point.get('raw_data', '')))
                ws.cell(row=row_idx, column=2, value=data_point.get('v1_l_result', ''))
                ws.cell(row=row_idx, column=3, value=data_point.get('v1_r_result', ''))
                ws.cell(row=row_idx, column=4, value=data_point.get('v2_l_result', ''))
                ws.cell(row=row_idx, column=5, value=data_point.get('v2_r_result', ''))
                ws.cell(row=row_idx, column=6, value=data_point.get('v42_l_result', ''))
                ws.cell(row=row_idx, column=7, value=data_point.get('v42_r_result', ''))
                ws.cell(row=row_idx, column=8, value=data_point.get('delta_l', ''))
                ws.cell(row=row_idx, column=9, value=data_point.get('delta_r', ''))
                ws.cell(row=row_idx, column=10, value=data_point.get('time', ''))
                ws.cell(row=row_idx, column=11, value=data_point.get('l_fluor', ''))
                ws.cell(row=row_idx, column=12, value=data_point.get('r_fluor', ''))
                ws.cell(row=row_idx, column=13, value=data_point.get('temp', ''))
                ws.cell(row=row_idx, column=14, value=data_point.get('l_dark', ''))
                ws.cell(row=row_idx, column=15, value=data_point.get('r_dark', ''))
                ws.cell(row=row_idx, column=16, value=data_point.get('l_b', ''))
                ws.cell(row=row_idx, column=17, value=data_point.get('r_b', ''))
                ws.cell(row=row_idx, column=18, value=data_point.get('l_b_avg', ''))
                ws.cell(row=row_idx, column=19, value=data_point.get('r_b_avg', ''))
                ws.cell(row=row_idx, column=20, value=data_point.get('l_b_stdev', ''))
                ws.cell(row=row_idx, column=21, value=data_point.get('r_b_stdev', ''))
                ws.cell(row=row_idx, column=22, value=data_point.get('cycle', ''))
                ws.cell(row=row_idx, column=23, value=data_point.get('remark', ''))
            
            wb.save(filepath)
            return filepath
            
        except Exception as e:
            print(f"Excel导出错误: {e}")
            return None
    
    def export_complete_csv(self, port, data_history):
        """完整CSV导出功能 - 还原所有算法判断和统计数据"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"complete_data_{port}_{timestamp}.csv"
            filepath = os.path.join("data_output", filename)
            
            os.makedirs("data_output", exist_ok=True)
            
            headers = [
                "时间(min)", "L荧光值", "R荧光值", "温度", "L暗值", "R暗值",
                "L_B值", "R_B值", "L_B_avg", "R_B_avg", "L_B_stdev", "R_B_stdev",
                "V1_L判断", "V1_R判断", "V2_L判断", "V2_R判断", 
                "V4.2_L判断", "V4.2_R判断", "周期", "备注"
            ]
            
            with open(filepath, 'w', encoding='utf-8-sig') as f:
                f.write(','.join(headers) + '\n')
                
                for data_point in data_history:
                    row = [
                        str(data_point.get('time', '')),
                        str(data_point.get('l_fluor', '')),
                        str(data_point.get('r_fluor', '')),
                        str(data_point.get('temp', '')),
                        str(data_point.get('l_dark', '')),
                        str(data_point.get('r_dark', '')),
                        str(data_point.get('l_b', '')),
                        str(data_point.get('r_b', '')),
                        str(data_point.get('l_b_avg', '')),
                        str(data_point.get('r_b_avg', '')),
                        str(data_point.get('l_b_stdev', '')),
                        str(data_point.get('r_b_stdev', '')),
                        str(data_point.get('v1_l_result', '')),
                        str(data_point.get('v1_r_result', '')),
                        str(data_point.get('v2_l_result', '')),
                        str(data_point.get('v2_r_result', '')),
                        str(data_point.get('v42_l_result', '')),
                        str(data_point.get('v42_r_result', '')),
                        str(data_point.get('cycle', '')),
                        str(data_point.get('remark', ''))
                    ]
                    f.write(','.join(row) + '\n')
            
            return filepath
            
        except Exception as e:
            print(f"CSV导出错误: {e}")
            return None

# ============== 窗口布局管理器 ==============
class WindowLayoutManager:
    """管理自适应窗口数量布局的类"""
    
    @staticmethod
    def get_layout_config(window_count):
        """根据窗口数量返回布局配置 (rows, cols)"""
        layout_configs = {
            1: (1, 1),
            2: (1, 2),
            4: (2, 2),
            6: (2, 3),
            12: (3, 4),
            16: (4, 4),
            20: (4, 5),
            24: (4, 6)
        }
        return layout_configs.get(window_count, (3, 4))  # 默认12窗口布局
    
    @staticmethod
    def calculate_window_size(total_width, total_height, rows, cols):
        """计算单个窗口的尺寸"""
        window_width = (total_width - 40) // cols - 10
        window_height = (total_height - 40) // rows - 10
        return max(window_width, 200), max(window_height, 150)

# ============== 增强的端口组件 ==============
class EnhancedPortPlotWidget(QFrame):
    """增强版端口绘图组件 - 添加锁定状态控制"""
    
    def __init__(self, port_name):
        super().__init__()
        self.port_name = port_name
        self.is_connected = False
        self.is_locked = False  # 锁定状态
        self.has_data = False
        self.start_time = None
        self.data_history = []  # 存储数据历史用于导出
        
        # 算法引擎
        self.engines = {
            'V1': {'L': AlgorithmEngine('V1'), 'R': AlgorithmEngine('V1')},
            'V2': {'L': AlgorithmEngine('V2'), 'R': AlgorithmEngine('V2')},
            'V4.2': {'L': AlgorithmEngine('V4.2'), 'R': AlgorithmEngine('V4.2')}
        }
        
        self.setup_ui()
    
    def setup_ui(self):
        """设置增强UI"""
        self.setFrameStyle(QFrame.StyledPanel)
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)
        
        # 顶部控制栏 - 增强样式
        top_layout = QHBoxLayout()
        
        # 端口标签 - 增强样式
        self.port_label = QLabel(self.port_name)
        self.port_label.setFont(QFont("Arial", 10, QFont.Bold))
        self.port_label.setStyleSheet("color: #2c3e50; background-color: #ecf0f1; padding: 2px 5px; border-radius: 3px;")
        top_layout.addWidget(self.port_label)
        
        # 状态指示器 - 增强样式
        self.status_label = QLabel("●")
        self.status_label.setFont(QFont("Arial", 12))
        self.status_label.setStyleSheet("color: #95a5a6;")
        top_layout.addWidget(self.status_label)
        
        top_layout.addStretch()
        
        # 锁定按钮 - 增强样式
        self.lock_btn = QPushButton("🔓")
        self.lock_btn.setMaximumSize(25, 25)
        self.lock_btn.setStyleSheet("""
            QPushButton {
                background-color: #bdc3c7;
                border: none;
                border-radius: 12px;
                font-size: 10px;
            }
            QPushButton:hover {
                background-color: #95a5a6;
            }
        """)
        self.lock_btn.clicked.connect(self.toggle_lock)
        top_layout.addWidget(self.lock_btn)
        
        layout.addLayout(top_layout)
        
        # 绘图区域 - 增强样式
        self.plot_widget = pg.PlotWidget()
        self.plot_widget.setLabel('left', '荧光值')
        self.plot_widget.setLabel('bottom', '时间 (min)')
        self.plot_widget.showGrid(x=True, y=True, alpha=0.3)
        self.plot_widget.setBackground('#ffffff')
        
        # 绘图线条
        self.left_curve = self.plot_widget.plot(pen=pg.mkPen('#e74c3c', width=2), name='左孔')
        self.right_curve = self.plot_widget.plot(pen=pg.mkPen('#3498db', width=2), name='右孔')
        
        layout.addWidget(self.plot_widget)
        
        # 算法结果显示区 - 增强样式
        algo_frame = QFrame()
        algo_frame.setStyleSheet("QFrame { background-color: #f8f9fa; border: 1px solid #dee2e6; border-radius: 5px; }")
        algo_layout = QVBoxLayout()
        algo_layout.setContentsMargins(5, 5, 5, 5)
        
        # 算法标题
        algo_title = QLabel("算法分析结果")
        algo_title.setFont(QFont("Arial", 8, QFont.Bold))
        algo_title.setStyleSheet("color: #495057; border: none;")
        algo_layout.addWidget(algo_title)
        
        # 算法结果标签
        self.v1_label = QLabel("V1: --")
        self.v2_label = QLabel("V2: --")
        self.v42_label = QLabel("V4.2: --")
        
        for label in [self.v1_label, self.v2_label, self.v42_label]:
            label.setFont(QFont("Arial", 7))
            label.setStyleSheet("color: #6c757d; border: none; padding: 1px;")
            algo_layout.addWidget(label)
        
        algo_frame.setLayout(algo_layout)
        layout.addWidget(algo_frame)
        
        # 底部按钮栏 - 增强样式
        btn_layout = QHBoxLayout()
        
        button_style = """
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 3px 8px;
                font-size: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
            QPushButton:pressed {
                background-color: #1f618d;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
                color: #7f8c8d;
            }
        """
        
        # 连接按钮
        self.connect_btn = QPushButton("连接")
        self.connect_btn.setStyleSheet(button_style)
        btn_layout.addWidget(self.connect_btn)
        
        # 导出按钮
        self.export_btn = QPushButton("导出")
        self.export_btn.setStyleSheet(button_style.replace('#3498db', '#27ae60').replace('#2980b9', '#229954').replace('#1f618d', '#1e8449'))
        btn_layout.addWidget(self.export_btn)
        
        # 清除按钮
        self.clear_btn = QPushButton("清除")
        self.clear_btn.setStyleSheet(button_style.replace('#3498db', '#e74c3c').replace('#2980b9', '#c0392b').replace('#1f618d', '#a93226'))
        btn_layout.addWidget(self.clear_btn)
        
        layout.addLayout(btn_layout)
        
        # 文件名输入
        self.filename_input = QLineEdit()
        self.filename_input.setPlaceholderText("自定义文件名...")
        self.filename_input.setStyleSheet("""
            QLineEdit {
                border: 1px solid #ced4da;
                border-radius: 3px;
                padding: 2px 5px;
                font-size: 8px;
                background-color: white;
            }
            QLineEdit:focus {
                border-color: #3498db;
            }
        """)
        layout.addWidget(self.filename_input)
        
        self.setLayout(layout)
    
    def toggle_lock(self):
        """切换锁定状态"""
        self.is_locked = not self.is_locked
        self.update_lock_state()
    
    def update_lock_state(self):
        """更新锁定状态的视觉效果和按钮控制"""
        if self.is_locked:
            self.lock_btn.setText("🔒")
            self.lock_btn.setStyleSheet("""
                QPushButton {
                    background-color: #e67e22;
                    border: none;
                    border-radius: 12px;
                    font-size: 10px;
                    color: white;
                }
                QPushButton:hover {
                    background-color: #d35400;
                }
            """)
            self.setStyleSheet("QFrame { border: 2px solid #e67e22; border-radius: 5px; }")
            
            # 锁定状态下禁用按钮
            self.connect_btn.setEnabled(False)
            self.clear_btn.setEnabled(False)
            self.export_btn.setEnabled(True)  # 导出功能保持可用
            
        else:
            self.lock_btn.setText("🔓")
            self.lock_btn.setStyleSheet("""
                QPushButton {
                    background-color: #bdc3c7;
                    border: none;
                    border-radius: 12px;
                    font-size: 10px;
                }
                QPushButton:hover {
                    background-color: #95a5a6;
                }
            """)
            self.setStyleSheet("QFrame { border: 1px solid #ced4da; border-radius: 5px; }")
            
            # 解锁状态下恢复按钮功能
            self.connect_btn.setEnabled(True)
            self.clear_btn.setEnabled(True)
            self.export_btn.setEnabled(True)
    
    def set_connected(self, connected, is_real=True):
        """设置连接状态"""
        self.is_connected = connected
        if connected:
            self.status_label.setText("●")
            self.status_label.setStyleSheet("color: #27ae60;")
            self.connect_btn.setText("断开")
        else:
            self.status_label.setText("●")
            self.status_label.setStyleSheet("color: #e74c3c;")
            self.connect_btn.setText("连接")
    
    def add_data(self, left_value, right_value, timestamp=None):
        """添加数据点"""
        if timestamp is None:
            if self.start_time is None:
                self.start_time = time.time()
            timestamp = (time.time() - self.start_time) / 60.0
        
        self.has_data = True
        
        # 处理数据并添加到历史记录
        data_point = {
            'time': timestamp,
            'l_fluor': left_value,
            'r_fluor': right_value,
            'raw_data': f"({left_value},{right_value},25.0,50,55)",  # 模拟原始数据格式
            'temp': 25.0,
            'l_dark': 50,
            'r_dark': 55
        }
        
        # 运行算法分析
        for algo_name, engines in self.engines.items():
            l_result = engines['L'].process(timestamp, left_value)
            r_result = engines['R'].process(timestamp, right_value)
            
            data_point[f'{algo_name.lower().replace(".", "")}_l_result'] = l_result['positive']
            data_point[f'{algo_name.lower().replace(".", "")}_r_result'] = r_result['positive']
            data_point[f'delta_l'] = l_result.get('delta', 0)
            data_point[f'delta_r'] = r_result.get('delta', 0)
        
        self.data_history.append(data_point)
        
        # 更新绘图
        self.update_plot()
        
        # 更新算法结果显示
        self.update_algorithm_labels()
    
    def update_plot(self):
        """更新绘图"""
        if not self.data_history:
            return
        
        times = [d['time'] for d in self.data_history]
        left_values = [d['l_fluor'] for d in self.data_history]
        right_values = [d['r_fluor'] for d in self.data_history]
        
        self.left_curve.setData(times, left_values)
        self.right_curve.setData(times, right_values)
    
    def update_algorithm_labels(self):
        """更新算法结果标签"""
        try:
            latest_data = self.data_history[-1] if self.data_history else {}
            
            v1_positive = latest_data.get('v1_l_result', False) or latest_data.get('v1_r_result', False)
            v2_positive = latest_data.get('v2_l_result', False) or latest_data.get('v2_r_result', False)
            v42_positive = latest_data.get('v42_l_result', False) or latest_data.get('v42_r_result', False)
            
            self.v1_label.setText(f"V1: {'阳性' if v1_positive else '阴性'}")
            self.v2_label.setText(f"V2: {'阳性' if v2_positive else '阴性'}")
            self.v42_label.setText(f"V4.2: {'阳性' if v42_positive else '阴性'}")
            
            # 根据结果更改颜色
            for label, positive in [(self.v1_label, v1_positive), (self.v2_label, v2_positive), (self.v42_label, v42_positive)]:
                color = "#27ae60" if positive else "#95a5a6"
                label.setStyleSheet(f"color: {color}; border: none; padding: 1px;")
                
        except Exception as e:
            print(f"更新算法标签错误: {e}")

# ============== 主窗口类 ==============
class EnhancedResearchMonitor(QMainWindow):
    def __init__(self):
        super().__init__()
        self.serial_threads = {}
        self.mock_threads = {}
        self.port_widgets = {}
        self.baudrate = 115200
        self.available_ports = []
        self.is_mock_mode = False
        self.all_ports = []
        self.data_emit_interval = 0.01
        
        # 窗口数量控制
        self.window_count = 6  # 默认6窗口
        self.max_windows = 24
        self.layout_manager = WindowLayoutManager()
        
        # 数据保存相关变量
        self.data_buffers = {}
        self.excel_files = {}
        self.current_data_files = {}
        self.start_times = {}
        
        # 初始化数据保存器
        self.data_saver = DataSaver(self)
        
        self.setup_enhanced_ui()
        QTimer.singleShot(100, self.delayed_init)
    
    def delayed_init(self):
        """延迟初始化"""
        print("正在初始化增强版界面...")
        self.show_adaptive_grid()
        QTimer.singleShot(500, self.scan_ports_async)
    
    def setup_enhanced_ui(self):
        """设置增强UI"""
        self.setWindowTitle("Pocket CT 研发监控系统 v4.1 Enhanced")
        self.setMinimumSize(1200, 800)
        
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout()
        main_layout.setSpacing(10)
        
        # 左侧增强控制面板
        left_panel = self.create_enhanced_control_panel()
        main_layout.addWidget(left_panel)
        
        # 右侧绘图区域
        self.scroll_area = QScrollArea()
        self.plot_container = QWidget()
        self.grid = QGridLayout()
        self.plot_container.setLayout(self.grid)
        self.scroll_area.setWidget(self.plot_container)
        self.scroll_area.setWidgetResizable(True)
        main_layout.addWidget(self.scroll_area)
        
        central.setLayout(main_layout)
        
        # 设置窗口样式
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f8f9fa;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #ced4da;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                background-color: white;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                color: #495057;
            }
        """)
    
    def create_enhanced_control_panel(self):
        """创建增强的控制面板"""
        left = QWidget()
        left.setMaximumWidth(320)
        left.setStyleSheet("QWidget { background-color: white; }")
        ll = QVBoxLayout()
        ll.setSpacing(10)
        
        # 窗口数量控制组
        window_group = QGroupBox("📊 窗口布局控制")
        window_layout = QVBoxLayout()
        
        # 窗口数量标签
        self.window_count_label = QLabel(f"当前窗口数: {self.window_count}")
        self.window_count_label.setFont(QFont("Arial", 10, QFont.Bold))
        self.window_count_label.setStyleSheet("color: #2c3e50;")
        window_layout.addWidget(self.window_count_label)
        
        # 窗口数量滑块
        slider_layout = QHBoxLayout()
        slider_layout.addWidget(QLabel("1"))
        
        self.window_slider = QSlider(Qt.Horizontal)
        self.window_slider.setMinimum(0)
        self.window_slider.setMaximum(7)  # 对应8个选项
        self.window_slider.setValue(2)  # 默认对应6窗口
        self.window_slider.setTickPosition(QSlider.TicksBelow)
        self.window_slider.setTickInterval(1)
        self.window_slider.valueChanged.connect(self.on_window_count_changed)
        
        # 样式化滑块
        self.window_slider.setStyleSheet("""
            QSlider::groove:horizontal {
                border: 1px solid #999999;
                height: 8px;
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #B1B1B1, stop:1 #c4c4c4);
                margin: 2px 0;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #b4b4b4, stop:1 #8f8f8f);
                border: 1px solid #5c5c5c;
                width: 18px;
                margin: -2px 0;
                border-radius: 9px;
            }
            QSlider::handle:horizontal:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #d4d4d4, stop:1 #afafafd);
            }
        """)
        
        slider_layout.addWidget(self.window_slider)
        slider_layout.addWidget(QLabel("24"))
        window_layout.addLayout(slider_layout)
        
        # 窗口数量选项标签
        window_options_label = QLabel("1 → 2 → 4 → 6 → 12 → 16 → 20 → 24")
        window_options_label.setFont(QFont("Arial", 8))
        window_options_label.setStyleSheet("color: #6c757d;")
        window_options_label.setAlignment(Qt.AlignCenter)
        window_layout.addWidget(window_options_label)
        
        window_group.setLayout(window_layout)
        ll.addWidget(window_group)
        
        # 工作模式组
        mode_group = QGroupBox("🔧 工作模式")
        mode_layout = QVBoxLayout()
        self.mock_checkbox = QCheckBox("启用模拟模式 (无需真实串口)")
        self.mock_checkbox.stateChanged.connect(self.toggle_mock_mode)
        self.mock_checkbox.setStyleSheet("""
            QCheckBox {
                font-size: 10px;
                color: #495057;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
            }
            QCheckBox::indicator:unchecked {
                border: 2px solid #ced4da;
                background-color: white;
                border-radius: 3px;
            }
            QCheckBox::indicator:checked {
                border: 2px solid #28a745;
                background-color: #28a745;
                border-radius: 3px;
            }
        """)
        mode_layout.addWidget(self.mock_checkbox)
        
        mode_desc = QLabel("模拟模式生成虚拟数据用于测试")
        mode_desc.setWordWrap(True)
        mode_desc.setStyleSheet("color: #6c757d; font-size: 9px;")
        mode_layout.addWidget(mode_desc)
        mode_group.setLayout(mode_layout)
        ll.addWidget(mode_group)
        
        # 全局设置组
        settings_group = QGroupBox("⚙️ 全局设置")
        sl = QVBoxLayout()
        
        # 波特率设置
        baud_layout = QHBoxLayout()
        baud_layout.addWidget(QLabel("波特率:"))
        self.baud_combo = QComboBox()
        self.baud_combo.addItems(['9600', '19200', '38400', '57600', '115200'])
        self.baud_combo.setCurrentText('115200')
        self.baud_combo.setStyleSheet("""
            QComboBox {
                border: 1px solid #ced4da;
                border-radius: 3px;
                padding: 2px 5px;
                background-color: white;
            }
        """)
        baud_layout.addWidget(self.baud_combo)
        sl.addLayout(baud_layout)
        
        settings_group.setLayout(sl)
        ll.addWidget(settings_group)
        
        # Excel数据导入组
        excel_group = QGroupBox("📁 Excel数据导入")
        excel_layout = self.create_excel_import_section()
        excel_group.setLayout(excel_layout)
        ll.addWidget(excel_group)
        
        # 全局操作组
        global_ops_group = QGroupBox("🎮 全局操作")
        global_layout = self.create_global_operations_section()
        global_ops_group.setLayout(global_layout)
        ll.addWidget(global_ops_group)
        
        ll.addStretch()
        left.setLayout(ll)
        return left
    
    def create_excel_import_section(self):
        """创建Excel导入区域"""
        layout = QVBoxLayout()
        
        # 文件选择
        file_layout = QHBoxLayout()
        self.excel_file_edit = QLineEdit()
        self.excel_file_edit.setPlaceholderText("选择Excel文件...")
        self.excel_file_edit.setReadOnly(True)
        self.excel_file_edit.setStyleSheet("""
            QLineEdit {
                border: 1px solid #ced4da;
                border-radius: 3px;
                padding: 3px 5px;
                background-color: #f8f9fa;
            }
        """)
        file_layout.addWidget(self.excel_file_edit)
        
        browse_btn = QPushButton("浏览")
        browse_btn.setMaximumWidth(60)
        browse_btn.setStyleSheet("""
            QPushButton {
                background-color: #007bff;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 3px 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #0056b3;
            }
        """)
        browse_btn.clicked.connect(self.browse_excel_file)
        file_layout.addWidget(browse_btn)
        
        layout.addLayout(file_layout)
        
        # 端口选择
        port_layout = QHBoxLayout()
        port_layout.addWidget(QLabel("导入到:"))
        
        self.excel_port_combo = QComboBox()
        self.excel_port_combo.addItems(['COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9'])
        self.excel_port_combo.setCurrentText('COM5')
        self.excel_port_combo.setStyleSheet("""
            QComboBox {
                border: 1px solid #ced4da;
                border-radius: 3px;
                padding: 2px 5px;
                background-color: white;
            }
        """)
        port_layout.addWidget(self.excel_port_combo)
        port_layout.addStretch()
        
        layout.addLayout(port_layout)
        
        return layout
    
    def create_global_operations_section(self):
        """创建全局操作区域"""
        layout = QVBoxLayout()
        
        button_style = """
            QPushButton {
                background-color: #28a745;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 6px 12px;
                font-weight: bold;
                margin: 2px 0;
            }
            QPushButton:hover {
                background-color: #218838;
            }
            QPushButton:pressed {
                background-color: #1e7e34;
            }
        """
        
        # 扫描端口按钮
        scan_btn = QPushButton("🔍 扫描端口")
        scan_btn.setStyleSheet(button_style)
        scan_btn.clicked.connect(self.scan_ports_async)
        layout.addWidget(scan_btn)
        
        # 全部连接按钮
        connect_all_btn = QPushButton("🔗 连接所有")
        connect_all_btn.setStyleSheet(button_style)
        connect_all_btn.clicked.connect(self.connect_all_ports)
        layout.addWidget(connect_all_btn)
        
        # 全部断开按钮
        disconnect_all_btn = QPushButton("✂️ 断开所有")
        disconnect_all_btn.setStyleSheet(button_style.replace('#28a745', '#dc3545').replace('#218838', '#c82333').replace('#1e7e34', '#bd2130'))
        disconnect_all_btn.clicked.connect(self.disconnect_all_ports)
        layout.addWidget(disconnect_all_btn)
        
        # 导出所有数据按钮
        export_all_btn = QPushButton("💾 导出所有")
        export_all_btn.setStyleSheet(button_style.replace('#28a745', '#17a2b8').replace('#218838', '#138496').replace('#1e7e34', '#117a8b'))
        export_all_btn.clicked.connect(self.export_all_data)
        layout.addWidget(export_all_btn)
        
        return layout
    
    def on_window_count_changed(self, value):
        """窗口数量滑块值改变事件"""
        window_options = [1, 2, 4, 6, 12, 16, 20, 24]
        self.window_count = window_options[value]
        self.window_count_label.setText(f"当前窗口数: {self.window_count}")
        self.show_adaptive_grid()
    
    def show_adaptive_grid(self):
        """显示自适应网格布局"""
        # 清除旧布局
        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)
        
        # 获取布局配置
        rows, cols = self.layout_manager.get_layout_config(self.window_count)
        
        # 动态生成端口列表
        import serial.tools.list_ports
        scanned_ports = [port.device for port in serial.tools.list_ports.comports()]
        
        all_display = list(scanned_ports)
        com_num = 1
        while len(all_display) < self.window_count:
            candidate = f"COM{com_num}"
            if candidate not in all_display:
                all_display.append(candidate)
            com_num += 1
        
        # 限制显示窗口数量
        display_ports = all_display[:self.window_count]
        self.all_ports = display_ports
        self.available_ports = list(scanned_ports)
        
        print(f"自适应布局: {rows}x{cols}, 显示端口: {display_ports}")
        
        # 创建窗口并布局
        for i, port in enumerate(display_ports):
            if port not in self.port_widgets:
                w = EnhancedPortPlotWidget(port)
                self.port_widgets[port] = w
                
                # 连接信号
                w.connect_btn.clicked.connect(lambda checked, p=port: self.toggle_port_connection(p))
                w.export_btn.clicked.connect(lambda checked, p=port: self.export_port_data(p))
                w.clear_btn.clicked.connect(lambda checked, p=port: self.clear_port_data(p))
            
            w = self.port_widgets[port]
            
            # 设置端口状态
            if port in scanned_ports:
                print(f"端口 {port} 可用")
                w.setEnabled(True)
                w.setStyleSheet("QFrame { border: 1px solid #ced4da; border-radius: 5px; background-color: white; }")
            else:
                print(f"端口 {port} 不可用，设置为灰色")
                w.setEnabled(False)
                w.setStyleSheet("QFrame { background-color: #f5f5f5; border: 1px solid #ddd; border-radius: 5px; }")
            
            # 计算位置
            row = i // cols
            col = i % cols
            self.grid.addWidget(w, row, col)
        
        # 更新窗口标题显示窗口数量
        self.setWindowTitle(f"Pocket CT 研发监控系统 v4.1 Enhanced - {self.window_count}窗口布局 ({rows}×{cols})")
    
    def toggle_port_connection(self, port):
        """切换端口连接状态 - 增强版本，支持锁定控制"""
        widget = self.port_widgets.get(port)
        if not widget:
            return
        
        # 检查锁定状态
        if widget.is_locked:
            QMessageBox.information(self, "锁定提示", 
                f"端口 {port} 已锁定，无法进行连接操作。\n请先解锁后再尝试。")
            return
        
        if widget.is_connected:
            # 断开连接
            widget.set_connected(False)
            print(f"断开端口 {port}")
        else:
            # 连接端口
            widget.set_connected(True, is_real=True)
            print(f"连接端口 {port}")
    
    def export_port_data(self, port):
        """导出端口数据 - 增强版本"""
        widget = self.port_widgets.get(port)
        if not widget or not widget.data_history:
            QMessageBox.warning(self, "导出提示", f"端口 {port} 没有可导出的数据。")
            return
        
        # 选择导出格式
        choice, ok = QMessageBox.question(self, "选择导出格式", 
            f"选择导出端口 {port} 数据的格式：\n\n"
            "• Excel格式：包含原始数据A列和算法判值B、C列\n"
            "• CSV格式：完整的算法判断和统计数据", 
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
            QMessageBox.Yes), True
        
        if not ok:
            return
        
        try:
            if choice == QMessageBox.Yes:
                # 导出Excel格式
                filepath = self.data_saver.export_enhanced_excel(port, widget.data_history)
                format_name = "Excel"
            else:
                # 导出CSV格式  
                filepath = self.data_saver.export_complete_csv(port, widget.data_history)
                format_name = "CSV"
            
            if filepath:
                QMessageBox.information(self, "导出成功", 
                    f"{format_name}文件已导出至：\n{filepath}")
            else:
                QMessageBox.warning(self, "导出失败", f"导出{format_name}文件时发生错误。")
                
        except Exception as e:
            QMessageBox.critical(self, "导出错误", f"导出数据时发生错误：\n{str(e)}")
    
    def clear_port_data(self, port):
        """清除端口数据 - 增强版本，支持锁定控制"""
        widget = self.port_widgets.get(port)
        if not widget:
            return
        
        # 检查锁定状态
        if widget.is_locked:
            QMessageBox.information(self, "锁定提示", 
                f"端口 {port} 已锁定，无法进行清除操作。\n请先解锁后再尝试。")
            return
        
        # 确认清除
        reply = QMessageBox.question(self, "确认清除", 
            f"确定要清除端口 {port} 的所有数据吗？\n此操作不可撤销。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            widget.data_history.clear()
            widget.has_data = False
            widget.start_time = None
            
            # 重置算法引擎
            for algo_engines in widget.engines.values():
                for engine in algo_engines.values():
                    engine.reset()
            
            # 清空绘图
            widget.left_curve.setData([], [])
            widget.right_curve.setData([], [])
            
            # 重置算法标签
            widget.v1_label.setText("V1: --")
            widget.v2_label.setText("V2: --") 
            widget.v42_label.setText("V4.2: --")
            
            print(f"已清除端口 {port} 的数据")
    
    def browse_excel_file(self):
        """浏览Excel文件"""
        file_dialog = QFileDialog()
        filepath, _ = file_dialog.getOpenFileName(
            self, "选择Excel文件", "", "Excel文件 (*.xlsx *.xls)")
        
        if filepath:
            self.excel_file_edit.setText(filepath)
    
    def toggle_mock_mode(self, state):
        """切换模拟模式"""
        self.is_mock_mode = state == Qt.Checked
        print(f"模拟模式: {'启用' if self.is_mock_mode else '禁用'}")
        
        if self.is_mock_mode:
            self.start_mock_data_generation()
        else:
            self.stop_mock_data_generation()
    
    def start_mock_data_generation(self):
        """启动模拟数据生成"""
        for port in self.all_ports[:self.window_count]:
            if port in self.port_widgets:
                widget = self.port_widgets[port]
                widget.set_connected(True, is_real=False)
                
                # 启动模拟数据定时器
                timer = QTimer()
                timer.timeout.connect(lambda p=port: self.generate_mock_data(p))
                timer.start(1000)  # 每秒生成一次数据
                self.mock_threads[port] = timer
    
    def stop_mock_data_generation(self):
        """停止模拟数据生成"""
        for port, timer in self.mock_threads.items():
            timer.stop()
        self.mock_threads.clear()
        
        for port in self.all_ports:
            if port in self.port_widgets:
                self.port_widgets[port].set_connected(False)
    
    def generate_mock_data(self, port):
        """生成模拟数据"""
        widget = self.port_widgets.get(port)
        if not widget or not self.is_mock_mode:
            return
        
        # 生成模拟荧光数据
        base_left = 1000 + random.randint(-50, 50)
        base_right = 1200 + random.randint(-50, 50)
        
        # 添加时间趋势
        if widget.data_history:
            time_factor = len(widget.data_history) * 0.1
            base_left += int(time_factor * 10)
            base_right += int(time_factor * 15)
        
        widget.add_data(base_left, base_right)
    
    def scan_ports_async(self):
        """异步扫描端口"""
        try:
            import serial.tools.list_ports
            scanned = [port.device for port in serial.tools.list_ports.comports()]
            self.available_ports = scanned
            print(f"扫描到端口: {scanned}")
            
            # 检查COM3特殊情况
            if 'COM3' in scanned:
                print("检测到COM3端口，检查连接状态...")
                # 这里可以添加COM3的特殊处理逻辑
            
            self.show_adaptive_grid()
            
        except Exception as e:
            print(f"扫描端口错误: {e}")
    
    def connect_all_ports(self):
        """连接所有可用端口"""
        connected_count = 0
        for port in self.available_ports:
            if port in self.port_widgets:
                widget = self.port_widgets[port]
                if not widget.is_locked and not widget.is_connected:
                    widget.set_connected(True, is_real=True)
                    connected_count += 1
        
        print(f"已连接 {connected_count} 个端口")
    
    def disconnect_all_ports(self):
        """断开所有端口连接"""
        disconnected_count = 0
        for port, widget in self.port_widgets.items():
            if not widget.is_locked and widget.is_connected:
                widget.set_connected(False)
                disconnected_count += 1
        
        print(f"已断开 {disconnected_count} 个端口")
    
    def export_all_data(self):
        """导出所有端口数据"""
        exported_count = 0
        
        for port, widget in self.port_widgets.items():
            if widget.data_history:
                try:
                    # 导出CSV格式
                    filepath = self.data_saver.export_complete_csv(port, widget.data_history)
                    if filepath:
                        exported_count += 1
                        print(f"已导出端口 {port} 数据至 {filepath}")
                except Exception as e:
                    print(f"导出端口 {port} 数据失败: {e}")
        
        if exported_count > 0:
            QMessageBox.information(self, "批量导出完成", 
                f"成功导出 {exported_count} 个端口的数据至 data_output 目录。")
        else:
            QMessageBox.warning(self, "导出提示", "没有可导出的数据。")

# ============== 主程序入口 ==============
def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')  # 使用Fusion样式获得更好的外观
    
    # 设置应用图标（如果有的话）
    # app.setWindowIcon(QIcon('icon.png'))
    
    window = EnhancedResearchMonitor()
    window.show()
    
    sys.exit(app.exec_())

if __name__ == '__main__':
    main()