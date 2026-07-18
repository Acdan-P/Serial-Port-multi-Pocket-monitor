#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pocket CT Monitor v3.4
- 同时显示3个算法(V1/V2/V4.2)的报阳时间
- 数据格式：(1078,1276,43.0,520,456) 取前2个数作图
- 动态坐标自适应
- 窗口锁定和自定义文件名
"""

import sys
import os
import time
import math
import csv
import re
import json
import tempfile
from datetime import datetime
from collections import deque

if os.name == "nt":
    try:
        import ctypes
        ctypes.windll.kernel32.FreeConsole()
    except Exception:
        pass

from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                            QHBoxLayout, QLabel, QPushButton, QComboBox,
                            QGroupBox, QGridLayout, QFileDialog, QMessageBox,
                            QFrame, QLineEdit, QDialog, QFormLayout,
                            QDialogButtonBox)
from PyQt5.QtCore import QTimer, Qt, pyqtSignal, QThread, QMimeData
from PyQt5.QtGui import QFont, QDrag
import pyqtgraph as pg
from pyqtgraph import InfiniteLine
import serial
import serial.tools.list_ports
import numpy as np
import pandas as pd
import openpyxl
from openpyxl.utils import get_column_letter
from openpyxl.drawing.image import Image as OpenpyxlImage

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

RUNTIME_DEBUG = False


def debug_log(message):
    if RUNTIME_DEBUG:
        print(message)

# ============== 算法引擎 ==============
from algorithm_provider import get_algorithm_exports

AlgorithmEngineModule, AlgorithmResult = get_algorithm_exports()

class ExcelDataThread(QThread):
    """Excel数据线程 - 支持DEMO模式和正常模式"""
    data_ready = pyqtSignal(str, float, float, float, object, object, object)
    
    def __init__(self, port_name, times, left_values, right_values, temperatures=None, left_darks=None, right_darks=None, demo_mode=False):
        super().__init__()
        self.port_name = port_name
        self.times = times
        self.left_values = left_values
        self.right_values = right_values
        self.temperatures = temperatures or [None] * len(left_values)
        self.left_darks = left_darks or [None] * len(left_values)
        self.right_darks = right_darks or [None] * len(left_values)
        self._is_running = False
        self.start_time = time.time()
        self.current_index = 0
        self.demo_mode = demo_mode
        
        # 根据模式设置数据间隔
        if demo_mode:
            # DEMO模式：可调节的速度，默认3秒
            self.data_interval = 3.0  # 默认3秒，可通过emit_interval调节
        else:
            # 正常模式：固定6秒间隔（10个数据点=1分钟）
            self.data_interval = 6.0
        
        self.emit_interval = self.data_interval  # 用于DEMO模式的速度控制
        
    def set_demo_speed(self, interval_seconds):
        """设置DEMO模式的数据间隔（秒）"""
        if self.demo_mode:
            self.data_interval = interval_seconds
            self.emit_interval = interval_seconds
            # [DEBUG] print(f"DEMO模式速度更新: {self.port_name} -> {interval_seconds}秒间隔")
        
    def run(self):
        """运行Excel数据线程"""
        self._is_running = True
        
        mode_str = "DEMO mode" if self.demo_mode else "Normal mode"
        print(f"Excel数据线程启动: {self.port_name} ({len(self.times)} 个数据点) - {mode_str}")
        
        last_emit_time = 0
        
        while self._is_running and self.current_index < len(self.times):
            current_time = time.time() - self.start_time
            
            # 根据模式选择发送策略
            if self.demo_mode:
                # DEMO模式：使用emit_interval控制发送速度
                if current_time - last_emit_time >= self.emit_interval:
                    if self.current_index < len(self.times):
                        time_val = self.times[self.current_index]
                        left_val = self.left_values[self.current_index]
                        right_val = self.right_values[self.current_index]
                        temp = self.temperatures[self.current_index]
                        left_dark = self.left_darks[self.current_index]
                        right_dark = self.right_darks[self.current_index]
                        
                        # 发送数据
                        self.data_ready.emit(self.port_name, left_val, right_val, time_val, temp, left_dark, right_dark)
                        
                        debug_log(f"Excel数据发送: {self.port_name} -> 索引={self.current_index}, 时间={time_val:.1f}min")
                        
                        self.current_index += 1
                        last_emit_time = current_time
                    else:
                        # 数据发送完毕，循环重新开始
                        self.current_index = 0
                        self.start_time = time.time()
                        last_emit_time = 0
                        debug_log(f"Excel数据循环: {self.port_name} 重新开始")
            else:
                # 正常模式：严格按照6秒间隔发送（10个数据点=1分钟）
                target_time = self.current_index * 6.0  # 固定6秒间隔
                if current_time >= target_time:
                    if self.current_index < len(self.times):
                        time_val = self.times[self.current_index]  # 使用预计算的时间值
                        left_val = self.left_values[self.current_index]
                        right_val = self.right_values[self.current_index]
                        
                        # 发送数据
                        temp = self.temperatures[self.current_index]
                        left_dark = self.left_darks[self.current_index]
                        right_dark = self.right_darks[self.current_index]
                        self.data_ready.emit(self.port_name, left_val, right_val, time_val, temp, left_dark, right_dark)
                        
                        debug_log(f"Excel数据发送: {self.port_name} -> 索引={self.current_index}, 时间={time_val:.1f}min")
                        
                        self.current_index += 1
                    else:
                        # 数据发送完毕，循环重新开始
                        self.current_index = 0
                        self.start_time = time.time()
                        debug_log(f"Excel数据循环: {self.port_name} 重新开始")
            
            # 短暂休眠避免CPU占用过高
            time.sleep(0.01)
        
        print(f"Excel数据线程停止: {self.port_name}")
    
    def stop(self):
        """停止线程"""
        self._is_running = False
        self.wait(1500)


# ============== 真实串口读取线程（修复资源泄漏）=============
class SerialReaderThread(QThread):
    data_received = pyqtSignal(str, float, float, float, float, float)  # 添加温度和暗值参数
    multichannel_received = pyqtSignal(str, object)
    format_error = pyqtSignal(str, str)
    disconnected = pyqtSignal(str, str)
    
    def __init__(self, port, baudrate=115200, ser=None):
        super().__init__()
        self.port = port
        self.baudrate = baudrate
        self._is_running = False
        self._line_count = 0
        self.ser = ser
        self._format_error_reported = False
        self._invalid_line_count = 0
        self._stop_requested = False

    def _parse_pocket_line(self, data):
        """Accept common Pocket frame variants without over-rejecting normal devices."""
        line = data.strip()
        if not line:
            raise ValueError("Empty frame")

        if (line.startswith("(") and line.endswith(")")) or (line.startswith("[") and line.endswith("]")):
            line = line[1:-1].strip()

        line = line.replace("，", ",").replace("；", ",").replace(";", ",")
        parts = [part.strip() for part in re.split(r"\s*,\s*", line) if part.strip()]
        values = [float(part) for part in parts]
        if not values:
            raise ValueError("No numeric fields")
        return values

    def _looks_like_legacy_frame(self, values):
        return len(values) == 5
    
    def run(self):
        self._is_running = True
        disconnect_reason = None
        try:
            if self.ser is None:
                self.ser = serial.Serial(port=self.port, baudrate=self.baudrate, timeout=0.1)
            while self._is_running and self.ser.is_open:
                try:
                    if self.ser.in_waiting > 0:
                        data = self.ser.readline().decode('utf-8', errors='ignore').strip()
                        if data:
                            try:
                                values = self._parse_pocket_line(data)
                                self._invalid_line_count = 0
                                if self._is_running:
                                    if self._looks_like_legacy_frame(values):
                                        v1, v2, temperature, left_dark, right_dark = values
                                        self.data_received.emit(self.port, v1, v2, temperature, left_dark, right_dark)
                                    else:
                                        self.multichannel_received.emit(self.port, values)
                            except ValueError as e:
                                self._invalid_line_count += 1
                                if self._invalid_line_count >= 3 and not self._format_error_reported:
                                    self._format_error_reported = True
                                    print(f"{self.port}: ignored non-numeric serial frames, last={data!r}, reason={e}")
                except Exception as e:
                    if self._is_running:
                        print(f"串口 {self.port} 读取错误: {e}")
                        disconnect_reason = str(e)
                        break
                
                # 减少CPU占用
                time.sleep(0.05)
            if self._is_running and self.ser and not self.ser.is_open:
                disconnect_reason = disconnect_reason or "serial port closed"
                
        except Exception as e:
            print(f"串口 {self.port} 打开失败: {e}")
            disconnect_reason = str(e)
        finally:
            if self.ser and self.ser.is_open:
                try:
                    self.ser.close()
                except:
                    pass
            if disconnect_reason and not self._stop_requested:
                self.disconnected.emit(self.port, disconnect_reason)
    
    def stop(self):
        """安全停止线程"""
        self._stop_requested = True
        self._is_running = False
        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
            except:
                pass
        self.quit()
        if not self.wait(1500):
            print(f"警告: {self.port} 线程未能在超时内停止")

# ============== 单个串口绘图窗口 - 显示3算法 ==============
def _get_port_uid(port_name):
    """Get USB serial number for a COM port"""
    try:
        import serial.tools.list_ports
        for p in serial.tools.list_ports.comports():
            if p.device == port_name:
                return p.serial_number or ""
    except Exception:
        pass
    return ""



class PortPlotWidget(QFrame):
    def __init__(self, port_name, parent=None):
        super().__init__(parent)
        self.port_name = port_name
        self.start_time = time.time()
        self.is_connected = False
        self.has_data = False
        self.is_locked = False  # 窗口锁定状态
        self.is_imported_data = False
        self.is_exported_data = False
        self.is_disconnect_error = False
        self.last_data_time = None
        self.sample_info = {
            "Sample": "",
            "Reagent": "",
            "Program": "",
        }
        
        self.data1, self.data2 = [], []
        
        # Protected algorithm engine.
        self.algorithm_engine = AlgorithmEngineModule()
        
        # V1算法的数据点计数器（累计）
        self.v1_data_count = 0
        self.v1_count_reset = False  # 标记是否已经重置过
        self.v1_cumulative_count = 0  # 累计数据点计数器
        
        # v1_tracer removed in v40 - CSV trace no longer needed
        
        self.positive_lines = {'V1': {'L': None, 'R': None},
                               'V2': {'L': None, 'R': None},
                               'V4.2': {'L': None, 'R': None}}
        
        # V1和V2算法的阳性箭头标记
        self.positive_arrows = {'V1': {'L': [], 'R': []},
                               'V2': {'L': [], 'R': []}}
        self.plot_dirty = False
        self.last_plot_values = None
        self._plot_range_initialized = False
        
        self.setFrameStyle(QFrame.StyledPanel | QFrame.Sunken)
        self.setMinimumSize(480, 400)
        self.setup_ui()
        self.plot_timer = QTimer(self)
        self.plot_timer.setInterval(120)
        self.plot_timer.timeout.connect(self._flush_plot_update)
        self.plot_timer.start()
        # 默认显示，不隐藏
    
    def setup_ui(self):
        layout = QVBoxLayout()
        layout.setSpacing(4)
        layout.setContentsMargins(6, 6, 6, 6)
        
        # === 标题行 ===
        title_layout = QHBoxLayout()
        uid = _get_port_uid(self.port_name)
        uid_tag = (" <small>[{}..]</small>").format(uid[:8]) if uid else ""
        self.title_label = QLabel("<b>" + self.port_name + "</b>" + uid_tag)
        self.title_label.setToolTip("COM: " + self.port_name + ("\nUID: " + uid if uid else ""))
        self.title_label.setFont(QFont("Arial", 12, QFont.Bold))
        self.title_label.setMinimumWidth(90)
        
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
        filename_layout.addWidget(QLabel("File:"))
        self.filename_input = QLineEdit()
        self.filename_input.setPlaceholderText(f"Default: {self.port_name}")
        self.filename_input.setMinimumWidth(260)
        filename_layout.addWidget(self.filename_input, 1)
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
        self.plot.enableAutoRange(x=False, y=False)
        self.plot.setXRange(0, 30, padding=0)
        self.plot.setYRange(0, 2000, padding=0)
        
        self.curve1 = self.plot.plot(pen=pg.mkPen(color=(0, 0, 255), width=1.5), name='L')
        self.curve2 = self.plot.plot(pen=pg.mkPen(color=(255, 0, 0), width=1.5), name='R')
        
        # 添加阈值线（初始为空，后续动态添加）
        self.threshold_lines = {}
        self.positive_time_markers = {}
        
        self.delta_text1 = pg.TextItem(text="ΔL=--", anchor=(0, 0), color=(0, 0, 255))
        self.delta_text2 = pg.TextItem(text="ΔR=--", anchor=(0, 0), color=(255, 0, 0))
        self.plot.addItem(self.delta_text1, ignoreBounds=True)
        self.plot.addItem(self.delta_text2, ignoreBounds=True)
        self.sample_info_text = pg.TextItem(text="", anchor=(1, 0), color=(40, 40, 40))
        self.sample_info_text.setZValue(1000)
        self.plot.addItem(self.sample_info_text, ignoreBounds=True)
        self.plot.getViewBox().sigRangeChanged.connect(lambda *_: self.refresh_sample_info_overlay())
        
        layout.addWidget(self.plot, 1)
        
        # === 按钮 ===
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(4)
        
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.setMinimumWidth(82)
        self.connect_btn.setMinimumHeight(24)
        self.connect_btn.clicked.connect(self.toggle_connection)
        
        self.export_btn = QPushButton("Export")
        self.export_btn.setMinimumWidth(58)
        self.export_btn.setMinimumHeight(24)
        self.export_btn.clicked.connect(self.export_data)
        
        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setMinimumWidth(54)
        self.clear_btn.setMinimumHeight(24)
        self.clear_btn.clicked.connect(self.clear_data)
        
        # 锁定按钮
        self.lock_btn = QPushButton("🔓")
        self.lock_btn.setFixedSize(34, 24)
        self.lock_btn.setToolTip("Lock window to prevent batch clear")
        self.lock_btn.clicked.connect(self.toggle_lock)

        self.info_btn = QPushButton("Info")
        self.info_btn.setMinimumWidth(46)
        self.info_btn.setMinimumHeight(24)
        self.info_btn.setToolTip("Edit sample information")
        self.info_btn.clicked.connect(self.edit_sample_info)
        
        btn_layout.addWidget(self.connect_btn)
        btn_layout.addWidget(self.export_btn)
        btn_layout.addWidget(self.clear_btn)
        btn_layout.addWidget(self.lock_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(self.info_btn)
        layout.addLayout(btn_layout)
        
        self.setLayout(layout)

    def edit_sample_info(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Sample Info - {self.port_name}")
        dialog.resize(460, 180)
        form = QFormLayout(dialog)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        fields = {}
        for key in ["Sample", "Reagent", "Program"]:
            edit = QLineEdit()
            edit.setMaxLength(32)
            edit.setMinimumWidth(320)
            edit.setPlaceholderText(f"{key} (max 32 chars)")
            edit.setText(self.sample_info.get(key, ""))
            fields[key] = edit
            form.addRow(key + ":", edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)

        if dialog.exec_() == QDialog.Accepted:
            for key, edit in fields.items():
                self.sample_info[key] = edit.text().strip()
            self.refresh_sample_info_overlay()

    def get_sample_info(self):
        return dict(self.sample_info)

    def _sample_info_html(self):
        def esc(value):
            return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

        rows = []
        for key in ["Sample", "Reagent", "Program"]:
            value = self.sample_info.get(key, "")
            if value:
                rows.append(
                    "<div style='white-space:nowrap;'>"
                    f"<span style='color:#dddddd;'>{esc(key)}:</span> "
                    f"<span style='color:#666666;'>{esc(value)}</span>"
                    "</div>"
                )
        if not rows:
            return ""
        return (
            "<div style='text-align:right; font-size:9pt; white-space:nowrap; "
            "background-color:rgba(255,255,255,0);'>"
            + "".join(rows)
            + "</div>"
        )

    def refresh_sample_info_overlay(self):
        if not hasattr(self, "sample_info_text"):
            return
        html = self._sample_info_html()
        if html:
            self.sample_info_text.setHtml(html)
        else:
            self.sample_info_text.setText("")
        try:
            (x_min, x_max), (y_min, y_max) = self.plot.getViewBox().viewRange()
            self.sample_info_text.setPos(x_max, y_max)
        except Exception:
            pass
    
    def toggle_connection(self):
        # [V40] locked = no connect/disconnect
        if self.is_locked and not getattr(self, 'is_disconnect_error', False):
            return
        main = self.window()
        if main and hasattr(main, 'toggle_port_connection'):
            main.toggle_port_connection(self.port_name)
    
    def set_connected(self, connected, is_real=True):
        self.is_connected = connected
        if connected:
            color = "green" if (is_real or self.is_imported_data) else "blue"
            text = "●" if is_real else "◆"
            self.status_label.setText(text)
            self.status_label.setStyleSheet(f"color: {color};")
            self.connect_btn.setText("Disconnect")
        else:
            self.status_label.setText("●")
            self.status_label.setStyleSheet("color: gray;")
            self.connect_btn.setText("Connect")
        main_window = self.window()
        self.refresh_visual_state()
        if main_window and hasattr(main_window, 'update_stats'):
            main_window.update_stats()

    def set_pending(self, message="Waiting"):
        self.is_connected = False
        self.status_label.setText(message)
        self.status_label.setStyleSheet("color: #d9822b;")
        self.connect_btn.setText("Disconnect")
        self.refresh_visual_state()
        main_window = self.window()
        if main_window and hasattr(main_window, 'update_stats'):
            main_window.update_stats()

    def refresh_visual_state(self):
        bg = "#ffffff" if self.is_connected else "#e6e6e6"
        border = "#ddd"
        border_width = 2
        if getattr(self, 'is_disconnect_error', False):
            border = "#d32f2f"
            border_width = 4
        elif getattr(self, 'is_exported_data', False):
            border = "#1976d2"
        elif self.is_locked and self.is_imported_data:
            border = "#2e7d32"
        elif self.is_locked:
            border = "#ff9800"
        self.setStyleSheet(f"QFrame {{ background-color: {bg}; border: {border_width}px solid {border}; }}")

    def mark_disconnect_error(self, reason="Disconnected"):
        self.is_connected = False
        self.is_disconnect_error = True
        self.status_label.setText("!")
        self.status_label.setStyleSheet("color: #d32f2f; font-weight: bold;")
        self.connect_btn.setText("Connect")
        self.connect_btn.setEnabled(True)
        self.connect_btn.setStyleSheet("")
        self.refresh_visual_state()
        self.setToolTip(reason)
        main_window = self.window()
        if main_window and hasattr(main_window, 'update_stats'):
            main_window.update_stats()

    def set_imported_active(self, source_filename=None):
        self.is_imported_data = True
        self.is_exported_data = False
        self.is_disconnect_error = False
        self.is_locked = True
        self.is_connected = False
        self.lock_btn.setText("🔒")
        self.lock_btn.setStyleSheet("background-color: #2e7d32; color: white;")
        self.lock_btn.setToolTip("Imported data, click to unlock")
        self.refresh_visual_state()
        self.status_label.setText("◆")
        self.status_label.setStyleSheet("color: #2e7d32;")
        self.connect_btn.setText("Connect")
        self.connect_btn.setEnabled(False)
        self.connect_btn.setStyleSheet("background-color:#e0e0e0;color:#999;border:1px solid #ccc;")
        self.export_btn.setEnabled(True)
        self.export_btn.setStyleSheet("")
        self.clear_btn.setEnabled(False)
        self.clear_btn.setStyleSheet("background-color:#e0e0e0;color:#999;border:1px solid #ccc;")
        self.lock_btn.setEnabled(True)
        self.filename_input.setEnabled(True)
        self.filename_input.setStyleSheet("")
        self.title_label.setStyleSheet("")
        self.plot.setBackground("w")
        self.plot.setEnabled(True)
        if source_filename:
            self.filename_input.setText(os.path.basename(source_filename))

    def mark_exported_archive(self):
        self.is_exported_data = True
        self.is_imported_data = False
        self.is_disconnect_error = False
        self.is_locked = False
        self.is_connected = False
        self.lock_btn.setText("🔓")
        self.lock_btn.setStyleSheet("background-color: #1976d2; color: white;")
        self.lock_btn.setToolTip("Exported archive, unlocked")
        self.refresh_visual_state()
        self.status_label.setText("◆")
        self.status_label.setStyleSheet("color: #1976d2;")
        self.connect_btn.setText("Connect")
        self.connect_btn.setEnabled(False)
        self.connect_btn.setStyleSheet("background-color:#e0e0e0;color:#999;border:1px solid #ccc;")
        self.clear_btn.setEnabled(True)
        self.clear_btn.setStyleSheet("")
        self.export_btn.setEnabled(True)
        self.export_btn.setStyleSheet("")
        main_window = self.window()
        if main_window and hasattr(main_window, 'manual_disconnect_ports'):
            main_window.manual_disconnect_ports.add(self.port_name)
            main_window.reconnect_attempts.pop(self.port_name, None)
            main_window.update_stats()

    def _make_default_filename(self, with_extension=False):
        timestamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        name = f"{timestamp}-{self.port_name}"
        return f"{name}.xlsx" if with_extension else name

    def ensure_default_filename(self):
        if not self.filename_input.text().strip():
            default_filename = self._make_default_filename()
            self.filename_input.setText(default_filename)
            self.filename_input.repaint()
            print(f"{self.port_name}: default filename set: {default_filename}")

    def reset_algorithm_display(self):
        for algo_name in ['V1', 'V2', 'V4.2']:
            for channel in ['L', 'R']:
                self.algo_labels[algo_name][channel].setText(f"{channel}:--")
        self.V1_first_positive = {'L': None, 'R': None}
        self.V2_first_positive = {'L': None, 'R': None}
        self.v42_first_positive = {'L': None, 'R': None}
        self.v42_force_cleared = True
        self.v42_cache_initialized = True

    def update_final_delta_display(self):
        if not self.data1:
            return
        y1 = [d[1] for d in self.data1 if d[1] is not None]
        y2 = [d[1] for d in self.data2 if d[1] is not None]
        if not y1:
            return
        x_max = max(self.data1[-1][0], self.data2[-1][0] if self.data2 else 0)
        all_values = y1 + y2
        y_max = max(all_values)
        y_min = min(all_values)
        y_range = max(y_max - y_min, 100)
        y_margin = y_range * 0.1
        self.delta_text1.setText(f"ΔL={max(y1) - min(y1):.0f}")
        self.delta_text1.setPos(0.5, y_max + y_margin * 0.45)
        if y2:
            self.delta_text2.setText(f"ΔR={max(y2) - min(y2):.0f}")
            self.delta_text2.setPos(0.5, y_max + y_margin * 0.05)
        else:
            self.delta_text2.setText("ΔR=--")
        x_high = self.plot.getViewBox().viewRange()[0][1]
        if x_max > (x_high - 1):
            self.plot.setXRange(0, max(30, x_max + 2), padding=0)

    def get_algorithm_snapshot(self, algo_name):
        port_left = self.port_name + '_L'
        port_right = self.port_name + '_R'

        if algo_name == 'V1':
            left_result = self.algorithm_engine.algorithm_v1(port_left)
            right_result = self.algorithm_engine.algorithm_v1(port_right)
        elif algo_name == 'V2':
            current_time = self.data1[-1][0] if self.data1 else None
            left_result = self.algorithm_engine.algorithm_v2(port_left, current_time)
            right_result = self.algorithm_engine.algorithm_v2(port_right, current_time)
        else:
            left_result = self.algorithm_engine.algorithm_v42(port_left)
            right_result = self.algorithm_engine.algorithm_v42(port_right)

        return {
            'L': {'is_positive': left_result.is_positive, 'positive_time': left_result.positive_time},
            'R': {'is_positive': right_result.is_positive, 'positive_time': right_result.positive_time},
        }

    def save_plot_image(self, image_path):
        try:
            QApplication.processEvents()
            pixmap = self.plot.grab()
            if pixmap.isNull():
                return False
            return pixmap.save(image_path, "PNG")
        except Exception as e:
            print(f"Save plot image failed {self.port_name}: {e}")
            return False

    def reset_plot_range(self):
        self._plot_range_initialized = False
        self.plot.enableAutoRange(x=False, y=False)
        self.plot.setXRange(0, 30, padding=0)
        self.plot.setYRange(0, 2000, padding=0)

    def update_plot_range_from_data(self, x1, x2, finite_y1, finite_y2):
        if not finite_y1 and not finite_y2:
            return

        all_values = finite_y1 + finite_y2
        y_min, y_max = min(all_values), max(all_values)
        y_span = max(y_max - y_min, 200)
        y_margin = max(y_span * 0.15, 50)
        target_y_min = y_min - y_margin
        target_y_max = y_max + y_margin

        x_max = max(max(x1) if x1 else 0, max(x2) if x2 else 0)
        target_x_max = max(30, x_max + 2)

        if not self._plot_range_initialized:
            self.plot.setYRange(target_y_min, target_y_max, padding=0)
            self.plot.setXRange(0, target_x_max, padding=0)
            self._plot_range_initialized = True
            return

        (x_low, x_high), (y_low, y_high) = self.plot.getViewBox().viewRange()
        needs_x = x_max > (x_high - 1)
        y_guard = max((y_high - y_low) * 0.08, 20)
        needs_y = y_min < (y_low + y_guard) or y_max > (y_high - y_guard)

        if needs_y:
            self.plot.setYRange(target_y_min, target_y_max, padding=0)
        if needs_x:
            self.plot.setXRange(0, target_x_max, padding=0)
    
    def add_data(self, value1, value2=None, excel_time=None):
        # 使用Excel数据的预计算时间，而不是实时时间
        if excel_time is not None:
            t = round(excel_time, 1)
            if t <= 0:
                t = 0.1
        else:
            self._data_counter = getattr(self, '_data_counter', 0) + 1
            t = round(self._data_counter / 10.0, 1)
        
        # 首次接收到数据时自动锁定窗口
        if not self.has_data and not self.is_locked:
            self.is_locked = True
            self.lock_btn.setText("🔒")
            lock_color = "#2e7d32" if self.is_imported_data else "#ff9800"
            self.lock_btn.setStyleSheet(f"background-color: {lock_color}; color: white;")
            self.lock_btn.setToolTip("Locked (data received), batch ops will skip")
            self.refresh_visual_state()
            if not self.is_imported_data:
                self.ensure_default_filename()
            debug_log(f"{self.port_name}: 首次收到数据，自动锁定窗口")
        
        if not self.has_data:
            main_window = self.window()
            if main_window and hasattr(main_window, 'update_stats'):
                main_window.update_stats()
        self.has_data = True
        self.is_exported_data = False
        self.last_data_time = time.time()
        
        self.data1.append((t, value1))
        if value2 is not None:
            self.data2.append((t, value2))
        
        if len(self.data1) > 3000:
            self.data1, self.data2 = self.data1[-2000:], self.data2[-2000:]
        
        # 处理3个算法
        # 先更新数据计数（V1/V2共用）
        self.v1_data_count += 1
        self.v1_cumulative_count += 1
        if self.v1_data_count > 40:
            self.v1_data_count = 1
            self.v1_count_reset = True
        elif self.v1_data_count == 0:
            self.v1_data_count = 1

        should_judge = (self.v1_cumulative_count >= 40) and (self.v1_cumulative_count % 40 == 0)

        # 添加数据点到跟踪器和算法引擎
        temperature = 25.0
        l_dark = 50.0
        r_dark = 55.0
        self.algorithm_engine.add_data_point(self.port_name + '_L', value1, t)
        if value2 is not None:
            self.algorithm_engine.add_data_point(self.port_name + '_R', value2, t)

        # V1 算法
        debug_log(
            f"V1处理 {self.port_name}: count={self.v1_data_count}, "
            f"total={self.v1_cumulative_count}, should_judge={should_judge}, time={t}min"
        )
        if should_judge:
            cycle_start_idx = self.v1_cumulative_count - 40
            r1_v1 = self.algorithm_engine.algorithm_v1(self.port_name + '_L')
            r2_v1 = self.algorithm_engine.algorithm_v1(self.port_name + '_R') if value2 is not None else AlgorithmResult(positive_time=None, is_positive=False, algorithm_name="V1")
            debug_log(
                f"V1结果 {self.port_name}: "
                f"L={r1_v1.is_positive}/{r1_v1.positive_time}, "
                f"R={r2_v1.is_positive}/{r2_v1.positive_time}"
            )

            # [V40] Save V1 judgment and cycle number
            try:
                main = self.window()
                if main and hasattr(main, 'data_saver'):
                    main.data_saver.save_algo_result(self.port_name, 'V1', r1_v1.is_positive, r2_v1.is_positive)
                    main.data_saver.save_algorithm_judgment(
                        self.port_name, self.v1_cumulative_count // 40, cycle_start_idx)
            except Exception as e:
                print(f"V1 save error: {e}")
        else:
            r1_v1 = AlgorithmResult(positive_time=None, is_positive=False, algorithm_name="V1")
            r2_v1 = AlgorithmResult(positive_time=None, is_positive=False, algorithm_name="V1")
        self._check_positive('V1', 'L', r1_v1)
        self._check_positive('V1', 'R', r2_v1)

        # V2 算法
        elapsed_minutes = t
        if should_judge:
            r1_v2 = self.algorithm_engine.algorithm_v2(self.port_name + '_L', elapsed_minutes)
            r2_v2 = self.algorithm_engine.algorithm_v2(self.port_name + '_R', elapsed_minutes) if value2 is not None else AlgorithmResult(positive_time=None, is_positive=False, algorithm_name="V2")
            # [V40] Save V2 judgment to Excel
            try:
                main = self.window()
                if main and hasattr(main, 'data_saver'):
                    main.data_saver.save_algo_result(self.port_name, 'V2', r1_v2.is_positive, r2_v2.is_positive)
            except: pass
        else:
            r1_v2 = AlgorithmResult(positive_time=None, is_positive=False, algorithm_name="V2")
            r2_v2 = AlgorithmResult(positive_time=None, is_positive=False, algorithm_name="V2")
        self._check_positive('V2', 'L', r1_v2)
        self._check_positive('V2', 'R', r2_v2)

        # V4.2 算法（每次都判断）
        r1_v42 = self.algorithm_engine.algorithm_v42(self.port_name + '_L')
        r2_v42 = self.algorithm_engine.algorithm_v42(self.port_name + '_R') if value2 is not None else AlgorithmResult(positive_time=None, is_positive=False, algorithm_name="V4.2")
        # [V40] Save V4.2 judgment to Excel
        try:
            main = self.window()
            if main and hasattr(main, 'data_saver'):
                main.data_saver.save_algo_result(self.port_name, 'V4.2', r1_v42.is_positive, r2_v42.is_positive)
        except: pass
        self._check_positive('V4.2', 'L', r1_v42)
        self._check_positive('V4.2', 'R', r2_v42)

        self.last_plot_values = (t, value1, value2)
        self.plot_dirty = True
        self._update_display()

    def add_missing_data_point(self):
        if not self.has_data:
            return
        self._data_counter = getattr(self, '_data_counter', 0) + 1
        t = round(self._data_counter / 10.0, 1)
        self.data1.append((t, None))
        self.data2.append((t, None))
        if len(self.data1) > 3000:
            self.data1, self.data2 = self.data1[-2000:], self.data2[-2000:]
        self.last_plot_values = None
        self.plot_dirty = True
        self._flush_plot_update()

    def _flush_plot_update(self):
        if not self.plot_dirty:
            return

        self.plot_dirty = False
        x1 = [d[0] for d in self.data1]
        y1 = [np.nan if d[1] is None else d[1] for d in self.data1]
        x2 = [d[0] for d in self.data2]
        y2 = [np.nan if d[1] is None else d[1] for d in self.data2]

        try:
            self.curve1.setData(x1, y1, connect="finite")
            self.curve2.setData(x2, y2, connect="finite")
        except TypeError:
            self.curve1.setData(x1, y1)
            self.curve2.setData(x2, y2)

        finite_y1 = [v for v in y1 if not np.isnan(v)]
        finite_y2 = [v for v in y2 if not np.isnan(v)]
        if finite_y1 or finite_y2:
            all_values = finite_y1 + finite_y2
            y_min, y_max = min(all_values), max(all_values)
            y_range = max(y_max - y_min, 100)
            y_margin = y_range * 0.1
            self.update_plot_range_from_data(x1, x2, finite_y1, finite_y2)

        if self.last_plot_values and finite_y1:
            delta1 = finite_y1[-1] - min(finite_y1)
            self.delta_text1.setText(f"ΔL={delta1:.0f}")
            self.delta_text1.setPos(0.5, y_max + y_margin * 0.45)
            if finite_y2:
                delta2 = finite_y2[-1] - min(finite_y2)
                self.delta_text2.setText(f"ΔR={delta2:.0f}")
                self.delta_text2.setPos(0.5, y_max + y_margin * 0.05)
            else:
                self.delta_text2.setText("ΔR=--")
        self.refresh_sample_info_overlay()
    
    def _check_positive(self, algo_name, channel, result):
        # 处理AlgorithmResult对象
        if hasattr(result, 'is_positive'):
            # AlgorithmResult对象
            is_positive = result.is_positive
            positive_time = result.positive_time if hasattr(result, 'positive_time') else None
            
            # 打印详细的算法结果信息
            # [DEBUG] print(f"=== {algo_name} {channel} 算法详细结果 ===")
            # [DEBUG] print(f"is_positive: {is_positive}")
            # [DEBUG] print(f"positive_time: {positive_time}")
            # [DEBUG] print(f"result类型: {type(result)}")
            if hasattr(result, '__dict__'):
                # [DEBUG] print(f"result属性: {result.__dict__}")
            # [DEBUG] print(f"==========================================")
                pass
            
        elif isinstance(result, dict):
            # 旧的字典格式（兼容性）
            is_positive = result.get('positive', False)
            positive_time = result.get('positive_time')
            # [DEBUG] print(f"调试: {algo_name} {channel} 字典结果, is_positive={is_positive}, positive_time={positive_time}")
        else:
            # [DEBUG] print(f"调试: {algo_name} {channel} 未知结果类型: {type(result)}")
            return
        
        # [DEBUG] print(f"调试: {algo_name} {channel} 检查阳性条件: is_positive={is_positive}, positive_time={positive_time}")
        
        # 记录第一次阳性时间（只标识首阳，后面不再标识）
        if is_positive and positive_time:
            line_key = 'L' if channel == 'L' else 'R'
            
            # 检查是否已经标识过首阳
            # [V38] Immediately update report label when positive detected
            try:
                lbl = self.algo_labels.get(algo_name, {}).get(line_key)
                if lbl and positive_time:
                    ch = "L" if channel == "L" else "R"
                    lbl.setText("<b>%s:%.1f</b>" % (ch, positive_time))
            except Exception:
                pass
            
            if algo_name in ['V1', 'V2']:
                # V1和V2算法使用三角箭头，只标识第一次
                arrow_key = f"{algo_name}_{line_key}"
                if len(self.positive_arrows[algo_name][line_key]) == 0:  # 还没有标识过
                    self._add_positive_arrow(algo_name, channel, positive_time)
                else:
                    pass
            else:
                # V4.2算法：使用缓存的首阳时间，避免闪烁
                if not hasattr(self, 'v42_first_positive'):
                    self.v42_first_positive = {'L': None, 'R': None}
                
                # 只有在首次报阳时更新缓存和绘制线
                if self.v42_first_positive[line_key] is None:
                    self.v42_first_positive[line_key] = positive_time
                    # [V38] Immediately update V4.2 label
                    try:
                        lbl = self.algo_labels.get("V4.2", {}).get(line_key)
                        if lbl and positive_time:
                            ch = "L" if channel == "L" else "R"
                            lbl.setText("<b>%s:%.1f</b>" % (ch, positive_time))
                    except Exception:
                        pass
                    debug_log(f"V4.2 {channel} 首次报阳，缓存时间={positive_time}")
                    
                    # 绘制阳性线
                    if self.positive_lines[algo_name][line_key] is None:
                        pt = positive_time
                        debug_log(f"{algo_name} {channel} 准备绘制阳性线, 时间={pt}, line_key={line_key}")
                        
                        color = (0, 0, 255) if channel == 'L' else (255, 0, 0)
                        line = InfiniteLine(pos=pt, angle=90, 
                                           pen=pg.mkPen(color=color, width=1.5, style=Qt.DashLine))
                        self.plot.addItem(line)
                        self.positive_lines[algo_name][line_key] = line
                        debug_log(f"{algo_name} {channel} 阳性线已绘制，位置={pt}")
                else:
                    debug_log(f"V4.2 {channel} 已有首阳时间={self.v42_first_positive[line_key]}，跳过重复绘制")
        else:
            # V4.2算法判定为False时，不清理阳性线（保持首阳显示）
            if algo_name == 'V4.2':
                debug_log(f"V4.2 {channel} 算法判定为False，保持首阳线显示")
            debug_log(f"{algo_name} {channel} 不满足绘制条件")
    
    def _add_positive_arrow(self, algo_name, channel, positive_time):
        """添加阳性三角箭头标记"""
        line_key = 'L' if channel == 'L' else 'R'
        
        # 获取对应通道的数据
        data = self.data1 if channel == 'L' else self.data2
        if not data:
            debug_log(f"{algo_name} {channel} 没有数据，无法添加箭头")
            return
        
        # 找到最接近positive_time的数据点
        closest_data = None
        min_diff = float('inf')
        for time_val, value in data:
            diff = abs(time_val - positive_time)
            if diff < min_diff:
                min_diff = diff
                closest_data = (time_val, value)
        
        if not closest_data:
            debug_log(f"{algo_name} {channel} 没有找到接近的数据点")
            return
        
        time_val, value = closest_data
        
        # 设置箭头颜色
        color = (0, 0, 255) if channel == 'L' else (255, 0, 0)
        
        # 设置箭头方向和位置
        if algo_name == 'V1':
            # V1算法：在曲线下方，向上三角箭头
            arrow_pos = (time_val, value - 50)  # 在数据点下方50个单位
            arrow_symbol = 't1'  # 向上的三角箭头 (使用't1'代替'^')
        else:  # V2算法
            # V2算法：在曲线上方，向下三角箭头
            arrow_pos = (time_val, value + 50)  # 在数据点上方50个单位
            arrow_symbol = 't'  # 向下的三角箭头 (使用't'代替'v')
        
        # 创建箭头标记
        arrow = pg.ScatterPlotItem(
            [arrow_pos[0]], [arrow_pos[1]], 
            symbol=arrow_symbol, 
            size=15, 
            brush=pg.mkBrush(color),
            pen=pg.mkPen(color, width=2)
        )
        
        self.plot.addItem(arrow)
        
        # 保存箭头引用
        self.positive_arrows[algo_name][line_key].append(arrow)
        
        debug_log(f"{algo_name} {channel} 阳性箭头已添加，位置={arrow_pos}")
    
    def _update_display(self):
        """更新3个算法的显示"""
        
        # 强制清理V4.2的所有历史缓存（调试用）
        if not hasattr(self, 'v42_force_cleared'):
            # [DEBUG] print(f"调试: 强制清理V4.2的所有历史缓存")
            
            # 清理L通道
            if hasattr(self, 'v42_first_positive') and self.v42_first_positive['L'] is not None:
                debug_log(f"强制清理V4.2 L 历史缓存时间{self.v42_first_positive['L']}")
            if hasattr(self, 'v42_first_positive'):
                self.v42_first_positive['L'] = None
            if self.positive_lines['V4.2']['L'] is not None:
                self.plot.removeItem(self.positive_lines['V4.2']['L'])
                self.positive_lines['V4.2']['L'] = None
                
            # 清理R通道
            if hasattr(self, 'v42_first_positive') and self.v42_first_positive['R'] is not None:
                debug_log(f"强制清理V4.2 R 历史缓存时间{self.v42_first_positive['R']}")
            if hasattr(self, 'v42_first_positive'):
                self.v42_first_positive['R'] = None
            if self.positive_lines['V4.2']['R'] is not None:
                self.plot.removeItem(self.positive_lines['V4.2']['R'])
                self.positive_lines['V4.2']['R'] = None
            
            # 初始化V4.2缓存
            if not hasattr(self, 'v42_first_positive'):
                self.v42_first_positive = {'L': None, 'R': None}
            
            self.v42_force_cleared = True
            debug_log("V4.2 强制历史缓存清理完成")
        
        for algo_name in ['V1', 'V2', 'V4.2']:
            # 获取阳性时间
            l_positive_time = None
            r_positive_time = None
            
            if algo_name == 'V4.2':
                # V4.2算法：使用缓存的首阳时间
                if not hasattr(self, 'v42_first_positive'):
                    self.v42_first_positive = {'L': None, 'R': None}
                
                # 只在第一次运行时清理阳性线和初始化缓存
                if not hasattr(self, 'v42_cache_initialized'):
                    debug_log("V4.2 首次运行，清理阳性线和初始化缓存")
                    
                    # 先清理阳性线
                    if self.positive_lines[algo_name]['L'] is not None:
                        debug_log("清理V4.2 L 阳性线")
                        self.plot.removeItem(self.positive_lines[algo_name]['L'])
                        self.positive_lines[algo_name]['L'] = None
                        
                    if self.positive_lines[algo_name]['R'] is not None:
                        debug_log("清理V4.2 R 阳性线")
                        self.plot.removeItem(self.positive_lines[algo_name]['R'])
                        self.positive_lines[algo_name]['R'] = None
                    
                    # 再初始化缓存
                    self.v42_first_positive = {'L': None, 'R': None}
                    
                    self.v42_cache_initialized = True
                    debug_log("V4.2 首次初始化完成")
                else:
                    debug_log("V4.2 缓存已初始化，跳过清理")
                
                # 检查算法逻辑是否正确，如果不正确则清理缓存
                l_positive_time = self.v42_first_positive['L']
                r_positive_time = self.v42_first_positive['R']
                
                debug_log(f"V4.2 当前缓存 - L: {l_positive_time}, R: {r_positive_time}")
                
                # 同时检查阳性线是否存在（用于调试）
                # [V38] Use stored positive time directly for V4.2 display
                # (avoids reading back line position which may differ)
                if l_positive_time is not None and l_positive_time < 5.0:
                    debug_log("[V38] V4.2 L time %.1f < 5.0, ignoring" % l_positive_time)
                    self.v42_first_positive["L"] = None
                    l_positive_time = None
                if r_positive_time is not None and r_positive_time < 5.0:
                    debug_log("[V38] V4.2 R time %.1f < 5.0, ignoring" % r_positive_time)
                    self.v42_first_positive["R"] = None
                    r_positive_time = None
                
                        
                if r_positive_time is not None and r_positive_time < 5.0:
                    debug_log(f"V4.2 R 发现历史缓存时间{r_positive_time}，清理")
                    self.v42_first_positive['R'] = None
                    r_positive_time = None
                    if self.positive_lines[algo_name]['R'] is not None:
                        self.plot.removeItem(self.positive_lines[algo_name]['R'])
                        self.positive_lines[algo_name]['R'] = None
            else:
                # V1和V2算法：使用缓存的首阳时间，避免跳变
                if not hasattr(self, f'{algo_name}_first_positive'):
                    # 初始化首阳时间缓存
                    setattr(self, f'{algo_name}_first_positive', {'L': None, 'R': None})
                
                first_positive = getattr(self, f'{algo_name}_first_positive')
                
                # 使用与箭头标识相同的时间逻辑
                # 检查是否已经有箭头标识
                # [V38] Direct algorithm call for V1/V2 results
                for channel in ["L", "R"]:
                    try:
                        current_time = self.data1[-1][0] if self.data1 else 0.0
                        port_key = self.port_name + "_" + channel
                        if algo_name == "V1":
                            result = self.algorithm_engine.algorithm_v1(port_key)
                        elif algo_name == "V2":
                            result = self.algorithm_engine.algorithm_v2(port_key, current_time)
                        else:
                            continue
                        if result and result.is_positive:
                            first_positive[channel] = result.positive_time
                    except Exception as e:
                        debug_log("[V38] %s %s algo error: %s" % (algo_name, channel, e))
                
                l_positive_time = first_positive['L']
                r_positive_time = first_positive['R']
            
            # 格式化显示文本
            l_text = f"L:{l_positive_time:.1f}" if l_positive_time else "L:--"
            r_text = f"R:{r_positive_time:.1f}" if r_positive_time else "R:--"
            
            # 如果阳性，加粗显示
            if l_positive_time:
                self.algo_labels[algo_name]['L'].setText(f"<b>{l_text}</b>")
            else:
                self.algo_labels[algo_name]['L'].setText(l_text)
            
            if r_positive_time:
                self.algo_labels[algo_name]['R'].setText(f"<b>{r_text}</b>")
            else:
                self.algo_labels[algo_name]['R'].setText(r_text)
    
    def export_data(self, default_folder=None):
        """Export data with algo summary and raw data"""
        if not self.data1:
            if not default_folder:  # 只在单独导出时显示提示
                QMessageBox.warning(self, "Warning", "No data")
                return None

        # [V39] Require lock for manual export - Issue 6
        if not self.is_locked and not default_folder:
            QMessageBox.warning(self, "\u63d0\u793a", "\u8bf7\u5148\u9501\u5b9a\u7a97\u53e3\u518d\u5bfc\u51fa\u6570\u636e")
            return None
        
        try:
            # 获取主窗口的数据保存器
            main_window = self.parent()
            while main_window and not hasattr(main_window, 'data_saver'):
                main_window = main_window.parent()
            
            if not main_window or not hasattr(main_window, 'data_saver'):
                if not default_folder:  # 只在单独导出时显示提示
                    QMessageBox.warning(self, "Warning", "Data saver not initialized")
                return None
            
            # 获取文件名（优先使用输入框的值）
            custom_name = self.filename_input.text().strip()
            if custom_name:
                # 使用用户输入的文件名
                if not custom_name.endswith('.xlsx'):
                    custom_name += '.xlsx'
                default_filename = custom_name
            else:
                # 生成默认文件名：日期-时间-COM端口
                default_filename = self._make_default_filename(with_extension=True)
            
            if default_folder:
                # 批量导出模式
                filename = f"{default_folder}/{default_filename}"
                # 直接导出到指定位置
                export_file = main_window.data_saver.export_results_to_file(self.port_name, filename)
            else:
                # 单独导出模式 - 显示文件对话框
                default_path = os.path.join(main_window.last_dialog_dir, default_filename)
                filename, _ = QFileDialog.getSaveFileName(self, "Export", 
                                                          default_path,
                                                          "Excel (*.xlsx)")
                if filename:
                    main_window.remember_dialog_path(filename)
                    # 直接导出到用户选择的位置
                    export_file = main_window.data_saver.export_results_to_file(self.port_name, filename)
                else:
                    return None
            
            if export_file:
                if self.is_imported_data:
                    self.mark_exported_archive()
                if not default_folder:
                    QMessageBox.information(self, "Success", f"Exported:\n{export_file}")
                print(f"导出成功: {export_file}")
                return export_file
            else:
                if not default_folder:  # 只在单独导出时显示提示
                    QMessageBox.warning(self, "Warning", "Export failed")
                return None
                
        except Exception as e:
            if not default_folder:  # 只在单独导出时显示提示
                QMessageBox.critical(self, "Error", f"Export failed:\n{e}")
            print(f"导出失败: {e}")
            return None
    
    def clear_data(self, force=False, clear_filename=True):
        # [V40] locked = no clear
        if self.is_locked and not force:
            return False

        main_window = self.window()
        if self.is_imported_data and main_window and hasattr(main_window, 'import_threads'):
            thread = main_window.import_threads.pop(self.port_name, None)
            if thread:
                thread.stop()
                thread.wait()
        
        # 清除阳性箭头
        for algo_name in ['V1', 'V2']:
            for channel in ['L', 'R']:
                for arrow in self.positive_arrows[algo_name][channel]:
                    self.plot.removeItem(arrow)
                self.positive_arrows[algo_name][channel].clear()
        
        # [V40F] 清除阈值线(threshold_lines)和阳性时间标记
        for key, line_item in list(self.threshold_lines.items()):
            if line_item is not None:
                try:
                    self.plot.removeItem(line_item)
                except Exception:
                    pass
        self.threshold_lines.clear()
        
        for key, marker in list(self.positive_time_markers.items()):
            if marker is not None:
                try:
                    self.plot.removeItem(marker)
                except Exception:
                    pass
        self.positive_time_markers.clear()
        
        # [V40F] 清除阳性竖线(positive_lines)
        for algo_name in ['V1', 'V2', 'V4.2']:
            for channel in ['L', 'R']:
                pl = self.positive_lines[algo_name][channel]
                if pl is not None:
                    try:
                        self.plot.removeItem(pl)
                    except Exception:
                        pass
                self.positive_lines[algo_name][channel] = None
        
        # [V40F] 重置Δ荧光值文本
        self.delta_text1.setText("ΔL=--")
        self.delta_text2.setText("ΔR=--")
        
        # [V43] Reset protected algorithm engine
        self.algorithm_engine.data.clear()
        self.algorithm_engine.timestamps.clear()
        # 重置V1计数器
        self.v1_data_count = 0
        self.v1_count_reset = False
        self.v1_cumulative_count = 0
        # 重置所有首阳缓存和结果显示
        self.reset_algorithm_display()
        
        # 清除数据
        self.data1.clear()
        self.data2.clear()
        for key in self.sample_info:
            self.sample_info[key] = ""
        self.refresh_sample_info_overlay()
        self.last_plot_values = None
        self.plot_dirty = False
        self._data_counter = 0
        self._start_time = time.time()
        self.curve1.setData([], [])
        self.curve2.setData([], [])
        self.reset_plot_range()
        
        print("曲线和数据已清除, 阈值线和算法引擎已重置")
        
        # 重置判断标签
        self.reset_algorithm_display()
        
        self.start_time = time.time()
        self.has_data = False
        self.is_locked = False
        self.is_connected = False
        self.is_imported_data = False
        self.is_exported_data = False
        self.is_disconnect_error = False
        self.refresh_visual_state()
        self.status_label.setText("●")
        self.status_label.setStyleSheet("color: gray;")
        self.connect_btn.setEnabled(True)
        self.connect_btn.setStyleSheet("")
        self.connect_btn.setText("Connect")
        self.clear_btn.setEnabled(True)
        self.clear_btn.setStyleSheet("")
        self.export_btn.setEnabled(True)
        self.export_btn.setStyleSheet("")
        self.lock_btn.setText("🔓")
        self.lock_btn.setStyleSheet("")
        self.lock_btn.setToolTip("Lock window to prevent batch clear")
        if clear_filename:
            self.filename_input.clear()
        if main_window and hasattr(main_window, 'data_saver'):
            main_window.data_saver.reset_port_session(self.port_name)
        if main_window and hasattr(main_window, 'realtime_display_ports'):
            for physical_port, display_port in list(main_window.realtime_display_ports.items()):
                if display_port == self.port_name:
                    main_window.realtime_display_ports.pop(physical_port, None)
                elif physical_port == self.port_name and not main_window.active_realtime_display_for(physical_port):
                    main_window.realtime_display_ports.pop(physical_port, None)
        if main_window and hasattr(main_window, 'update_stats'):
            main_window.update_stats()
        return True
    def toggle_lock(self):
        """切换锁定状态"""
        print(f"toggle_lock被调用: {self.port_name}")
        self.is_locked = not self.is_locked
        print(f"锁定状态: {self.is_locked}")
        main_window = self.window()
        
        if self.is_locked:
            self.lock_btn.setText("🔒")
            lock_color = "#2e7d32" if self.is_imported_data else "#ff9800"
            self.lock_btn.setStyleSheet(f"background-color: {lock_color}; color: white;")
            self.lock_btn.setToolTip("Window locked, batch ops will skip")
            # 视觉反馈：边框变色
            self.refresh_visual_state()
            # [V40] disable buttons when locked, but keep clear/export for imported history
            if not self.is_imported_data:
                self.connect_btn.setEnabled(False)
                self.connect_btn.setStyleSheet("background-color:#e0e0e0;color:#999;border:1px solid #ccc;")
                self.clear_btn.setEnabled(False)
                self.clear_btn.setStyleSheet("background-color:#e0e0e0;color:#999;border:1px solid #ccc;")
                self.export_btn.setEnabled(False)
                self.export_btn.setStyleSheet("background-color:#e0e0e0;color:#999;border:1px solid #ccc;")
            else:
                self.clear_btn.setEnabled(True)
                self.clear_btn.setStyleSheet("")
                self.export_btn.setEnabled(True)
                self.export_btn.setStyleSheet("")
            
            if not self.is_imported_data:
                self.ensure_default_filename()
        else:
            if main_window and hasattr(main_window, 'manual_disconnect_ports'):
                main_window.manual_disconnect_ports.add(self.port_name)
                main_window.reconnect_attempts.pop(self.port_name, None)
            self.lock_btn.setText("🔓")
            self.is_disconnect_error = False
            self.lock_btn.setStyleSheet("")
            self.lock_btn.setToolTip("Lock window to prevent batch clear")
            self.refresh_visual_state()
            # [V40] re-enable buttons on unlock
            self.connect_btn.setEnabled(True)
            self.connect_btn.setStyleSheet("")
            self.clear_btn.setEnabled(True)
            self.clear_btn.setStyleSheet("")
            self.export_btn.setEnabled(True)
            self.export_btn.setStyleSheet("")
            self.filename_input.repaint()
            print(f"{self.port_name}: 解锁")
        if main_window and hasattr(main_window, 'update_stats'):
            main_window.update_stats()
        return True

class PortTileButton(QPushButton):
    MIME_TYPE = "application/x-pocketmon-port"

    def __init__(self, port, page_index, main_window):
        super().__init__(main_window.port_number_text(port))
        self.port = port
        self.page_index = page_index
        self.main_window = main_window
        self._drag_start = None
        self.setFixedSize(28, 28)
        self.setToolTip(port)
        self.setStyleSheet(main_window.tile_style(port))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_start = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.LeftButton) or self._drag_start is None:
            return
        if (event.pos() - self._drag_start).manhattanLength() < QApplication.startDragDistance():
            return
        if not self.main_window.can_drag_port(self.port):
            return

        mime = QMimeData()
        mime.setData(self.MIME_TYPE, self.port.encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec_(Qt.MoveAction)


class PageDropArea(QWidget):
    def __init__(self, page_index, main_window):
        super().__init__(main_window)
        self.page_index = page_index
        self.main_window = main_window
        self.setAcceptDrops(True)
        self.setMinimumHeight(64)
        self.setStyleSheet("QWidget { background: #fafafa; border: 1px solid #ddd; }")
        self.grid = QGridLayout()
        self.grid.setSpacing(4)
        self.grid.setContentsMargins(4, 4, 4, 4)
        self.setLayout(self.grid)

    def dragEnterEvent(self, event):
        port = self._event_port(event)
        if port and self.main_window.can_drop_port(port, self.page_index):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        port = self._event_port(event)
        if not port or not self.main_window.can_drop_port(port, self.page_index):
            event.ignore()
            return
        self.main_window.move_port_to_page_slot(port, self.page_index, self._slot_from_pos(event.pos()))
        event.acceptProposedAction()

    def _event_port(self, event):
        data = event.mimeData().data(PortTileButton.MIME_TYPE)
        if not data:
            return None
        return bytes(data).decode("utf-8")

    def _slot_from_pos(self, pos):
        cell_w = max(1, self.width() // 3)
        cell_h = max(1, self.height() // 2)
        col = max(0, min(2, pos.x() // cell_w))
        row = max(0, min(1, pos.y() // cell_h))
        return int(row * 3 + col)


# ============== 主窗口 ==============
class DataSaver:
    """数据保存和导出管理器"""
    
    def __init__(self, main_window):
        self.main_window = main_window
        self.data_buffers = {}
        self.current_files = {}
        self.csv_files = {}
        self.csv_writers = {}
        self.pending_rows = {}
        self.last_flush_times = {}
        self.start_times = {}
        self.sample_counts = {}
        self.session_counter = 0
        self.flush_batch_size = 25
        self.flush_interval_seconds = 1.0
        self.csv_headers = ["Raw Data", "Time(min)", "L Fluor", "R Fluor", "Temp", "L Dark", "R Dark"]
        
    def initialize_port_data(self, port):
        """初始化端口数据保存"""
        if port not in self.data_buffers:
            self.session_counter += 1
            self.data_buffers[port] = []
            self.start_times[port] = time.time()
            self.sample_counts[port] = 0
            self.pending_rows[port] = []
            self.last_flush_times[port] = time.time()

            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S_%f")
            filename = f"{timestamp}-{port}_S{self.session_counter}.csv"
            filepath = os.path.join("data_output", filename)

            os.makedirs("data_output", exist_ok=True)
            csv_file = open(filepath, "a", newline="", encoding="utf-8")
            writer = csv.writer(csv_file)
            writer.writerow(self.csv_headers)
            csv_file.flush()

            self.csv_files[port] = csv_file
            self.csv_writers[port] = writer
            self.current_files[port] = filepath

            print(f"Created runtime journal: {filepath}")
            return filepath
        
        return self.current_files.get(port)

    def flush_port_data(self, port, force=False):
        pending = self.pending_rows.get(port)
        if not pending:
            return

        last_flush = self.last_flush_times.get(port, 0)
        should_flush = force
        if not should_flush and len(pending) >= self.flush_batch_size:
            should_flush = True
        if not should_flush and (time.time() - last_flush) >= self.flush_interval_seconds:
            should_flush = True

        if not should_flush:
            return

        csv_file = self.csv_files.get(port)
        writer = self.csv_writers.get(port)
        if not csv_file or not writer:
            return

        writer.writerows(pending)
        csv_file.flush()
        pending.clear()
        self.last_flush_times[port] = time.time()

    def reset_port_session(self, port, rotate_file=True):
        if port in self.pending_rows:
            self.flush_port_data(port, force=True)

        if rotate_file and port in self.csv_files:
            try:
                self.csv_files[port].close()
            except Exception:
                pass
            self.csv_files.pop(port, None)
            self.csv_writers.pop(port, None)
            self.current_files.pop(port, None)

        self.data_buffers.pop(port, None)
        self.pending_rows.pop(port, None)
        self.last_flush_times.pop(port, None)
        self.start_times.pop(port, None)
        self.sample_counts.pop(port, None)

        if hasattr(self, '_last_times'):
            self._last_times.pop(port, None)
    
    def save_data_point(self, port, left_val, right_val, temperature=None, left_dark=None, right_dark=None, raw_data=None):
        """保存单个数据点"""
        try:
            self.initialize_port_data(port)

            self.sample_counts[port] = self.sample_counts.get(port, 0) + 1
            relative_time = round(self.sample_counts[port] / 10.0, 1)

            raw_str = raw_data if raw_data is not None else ""
            data_point = [raw_str, relative_time, left_val, right_val,
                                  temperature if temperature is not None else None,
                                  left_dark if left_dark is not None else None,
                                  right_dark if right_dark is not None else None]

            self.data_buffers[port].append(data_point)
            self.pending_rows[port].append(list(data_point))
            self.flush_port_data(port)
            left_text = "" if left_val is None else f"{left_val:.1f}"
            right_text = "" if right_val is None else f"{right_val:.1f}"
            debug_log(
                f"保存数据点 {port}: 时间={relative_time:.1f}min, "
                f"L={left_text}, R={right_text}"
            )
            
        except Exception as e:
            print(f"Save data point failed {port}: {e}")
    

    def save_algorithm_judgment(self, port, cycle_num, cycle_start_idx):
        """[V40] V1 cycle marker - kept for compatibility, no-op for export"""
        pass

    def save_algo_result(self, port, algo_name, l_positive, r_positive):
        """No-op: algo results are read from engines at export time"""
        pass

    def export_results_to_file(self, port, target_filepath):
        """Export: raw data A-G + algo summary at H-M"""
        try:
            if port not in self.data_buffers or not self.data_buffers[port]:
                print(f"Port {port} has no data")
                return None

            dirname = os.path.dirname(target_filepath)
            if dirname:
                os.makedirs(dirname, exist_ok=True)

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Data"

            # === Row 1: headers ===
            data_headers = ["Raw Data", "Time(min)", "L Fluor", "R Fluor", "Temp", "L Dark", "R Dark"]
            algo_headers = ["Algorithm", "L Positive Time", "L Positive?", "R Positive Time", "R Positive?", "Notes"]
            all_headers = data_headers + algo_headers  # A-G, H-M
            for col, h in enumerate(all_headers, 1):
                ws.cell(row=1, column=col, value=h)

            # === Rows 2-4: algorithm results at H-M (read from algorithm state) ===
            port_widget = None
            if hasattr(self.main_window, 'port_widgets') and port in self.main_window.port_widgets:
                port_widget = self.main_window.port_widgets[port]

            algo_results = []
            for algo_name in ['V1', 'V2', 'V4.2']:
                l_time_str = 'N/A'
                r_time_str = 'N/A'
                l_pos = 'No'
                r_pos = 'No'
                if port_widget and hasattr(port_widget, 'get_algorithm_snapshot'):
                    try:
                        snapshot = port_widget.get_algorithm_snapshot(algo_name)
                        if snapshot['L']['positive_time'] is not None:
                            l_time_str = f"{snapshot['L']['positive_time']:.1f}"
                            l_pos = 'Yes' if snapshot['L']['is_positive'] else 'No'
                        if snapshot['R']['positive_time'] is not None:
                            r_time_str = f"{snapshot['R']['positive_time']:.1f}"
                            r_pos = 'Yes' if snapshot['R']['is_positive'] else 'No'
                    except Exception as e:
                        print(f"Algorithm snapshot error {algo_name}: {e}")
                algo_results.append({
                    'algo': algo_name,
                    'l_time': l_time_str, 'l_pos': l_pos,
                    'r_time': r_time_str, 'r_pos': r_pos,
                    'notes': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                })

            for row_offset, ar in enumerate(algo_results):
                row = 2 + row_offset
                ws.cell(row=row, column=8, value=ar['algo'])
                ws.cell(row=row, column=9, value=ar['l_time'])
                ws.cell(row=row, column=10, value=ar['l_pos'])
                ws.cell(row=row, column=11, value=ar['r_time'])
                ws.cell(row=row, column=12, value=ar['r_pos'])
                ws.cell(row=row, column=13, value=ar['notes'])

            ws.cell(row=1, column=14, value="Sample Info")
            sample_info = port_widget.get_sample_info() if port_widget and hasattr(port_widget, 'get_sample_info') else {}
            ws.cell(row=2, column=14, value=sample_info.get("Sample", ""))
            ws.cell(row=3, column=14, value=sample_info.get("Reagent", ""))
            ws.cell(row=4, column=14, value=sample_info.get("Program", ""))

            # === Row 5+: raw data at A-G ===
            for row_idx, dp in enumerate(self.data_buffers[port]):
                row = 5 + row_idx
                for col, val in enumerate(dp, 1):
                    ws.cell(row=row, column=col, value=val)

            plot_image_path = None
            if port_widget and hasattr(port_widget, 'save_plot_image'):
                try:
                    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
                    plot_image_path = tmp.name
                    tmp.close()
                    if port_widget.save_plot_image(plot_image_path):
                        ws.cell(row=1, column=15, value="Plot")
                        img = OpenpyxlImage(plot_image_path)
                        img.width = 760
                        img.height = 430
                        ws.add_image(img, "O5")
                        ws.column_dimensions["N"].width = 24
                        ws.column_dimensions["O"].width = 18
                    else:
                        os.unlink(plot_image_path)
                        plot_image_path = None
                except Exception as e:
                    print(f"Embed plot image failed {port}: {e}")

            wb.save(target_filepath)
            if plot_image_path and os.path.exists(plot_image_path):
                try:
                    os.unlink(plot_image_path)
                except Exception:
                    pass
            print(f"Exported: {target_filepath}")
            return target_filepath

        except Exception as e:
            print(f"Export failed: {e}")
            import traceback
            traceback.print_exc()
            return None


    def export_results(self, port):
        """Export to data_output/ (same format as export_results_to_file)"""
        try:
            if port not in self.data_buffers or not self.data_buffers[port]:
                print(f"Port {port} has no data")
                return None

            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            export_filepath = os.path.join("data_output", f"{timestamp}-{port}_export.xlsx")
            os.makedirs("data_output", exist_ok=True)
            return self.export_results_to_file(port, export_filepath)

        except Exception as e:
            print(f"Export failed: {e}")
            return None


    def close_all_files(self):
        """Flush and close runtime journal files"""
        try:
            for port in list(self.csv_files.keys()):
                self.flush_port_data(port, force=True)
                self.csv_files[port].close()
                print(f"Closed data file: {self.current_files[port]}")

            self.csv_writers.clear()
            self.csv_files.clear()
            self.current_files.clear()

        except Exception as e:
            print(f"Close data files failed: {e}")

class ResearchMonitor(QMainWindow):
    def __init__(self):
        super().__init__()
        self.serial_threads = {}
        self.import_threads = {}
        self.port_widgets = {}
        self.port_health = {}
        self.reconnect_attempts = {}
        self.manual_disconnect_ports = set()
        self.realtime_display_ports = {}
        self.shutting_down = False
        self.baudrate = 115200
        self.current_page = 0
        self.locked_pages = set()
        self.locked_page_ports = {}
        self.available_ports = []
        self.all_ports = []  # Populated by scan_ports_async
        self.data_emit_interval = 0.01  # 10ms固定刷新间隔
        self.settings_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pocketmon_v43_settings.json")
        self.last_dialog_dir = os.getcwd()
        self.load_settings()
        
        # 数据保存相关变量
        self.data_buffers = {}  # 每个端口的数据缓冲区
        self.excel_files = {}   # 每个端口的Excel文件对象
        self.current_data_files = {}  # 当前数据文件路径
        self.start_times = {}   # 每个端口的开始时间
        
        # 初始化数据保存器
        self.data_saver = DataSaver(self)
        self.flush_timer = QTimer(self)
        self.flush_timer.setInterval(1000)
        self.flush_timer.timeout.connect(self.flush_runtime_data)
        self.flush_timer.start()
        self.reconnect_timer = QTimer(self)
        self.reconnect_timer.setInterval(3000)
        self.reconnect_timer.timeout.connect(self.process_reconnects)
        self.reconnect_timer.start()
        self.inactivity_timer = QTimer(self)
        self.inactivity_timer.setInterval(5000)
        self.inactivity_timer.timeout.connect(self.check_inactive_realtime_windows)
        self.inactivity_timer.start()
        
        self.setup_ui()
        # 延迟扫描，避免启动卡死
        QTimer.singleShot(100, self.delayed_init)

    def load_settings(self):
        try:
            if os.path.exists(self.settings_path):
                with open(self.settings_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                last_dir = data.get("last_dialog_dir")
                if last_dir and os.path.isdir(last_dir):
                    self.last_dialog_dir = last_dir
        except Exception as e:
            print(f"Load settings failed: {e}")

    def save_settings(self):
        try:
            with open(self.settings_path, "w", encoding="utf-8") as f:
                json.dump({"last_dialog_dir": self.last_dialog_dir}, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Save settings failed: {e}")

    def remember_dialog_path(self, path):
        if not path:
            return
        directory = path if os.path.isdir(path) else os.path.dirname(path)
        if directory and os.path.isdir(directory):
            self.last_dialog_dir = directory
    
    def delayed_init(self):
        """延迟初始化，避免启动时卡死"""
        print("正在初始化...")
        # Start with an empty board; scanned or imported ports will add windows.
        self.page_ports = [[]]
        self.current_page = 0
        self.update_grid()
        # 后台扫描真实串口
        QTimer.singleShot(500, self.scan_ports_async)

    def flush_runtime_data(self):
        if not hasattr(self, 'data_saver'):
            return
        for port in list(self.data_saver.pending_rows.keys()):
            self.data_saver.flush_port_data(port)

    def get_current_port_order(self):
        ordered = []
        for page in getattr(self, 'page_ports', []):
            for port in page:
                if port not in ordered:
                    ordered.append(port)
        for port in self.all_ports:
            if port not in ordered:
                ordered.append(port)
        return ordered

    def build_port_order(self):
        return list(dict.fromkeys(self.all_ports))

    def build_page_groups(self, ordered_ports):
        locked_map = {
            page: [p for p in self.locked_page_ports.get(page, []) if p in ordered_ports]
            for page in self.locked_pages
        }
        assigned = set()
        total_pages = max(
            1,
            (len(ordered_ports) + 5) // 6,
            (max(self.locked_pages) + 1) if self.locked_pages else 1
        )
        pages = [[] for _ in range(total_pages)]

        for page in sorted(self.locked_pages):
            while page >= len(pages):
                pages.append([])
            pages[page] = locked_map.get(page, [])[:6]
            assigned.update(pages[page])

        remaining = [p for p in ordered_ports if p not in assigned]
        for page_index in range(len(pages)):
            if page_index in self.locked_pages:
                continue
            while remaining and len(pages[page_index]) < 6:
                pages[page_index].append(remaining.pop(0))

        while remaining:
            pages.append(remaining[:6])
            remaining = remaining[6:]

        return pages or [[]]

    def port_number_text(self, port):
        match = re.match(r"COM(\d+)(?:-R\d+)?$", str(port).upper())
        return match.group(1) if match else str(port)

    def physical_port_name(self, port):
        match = re.match(r"(COM\d+)(?:-R\d+)?$", str(port).upper())
        return match.group(1) if match else port

    def physical_port_for_display(self, display_port):
        for physical_port, mapped_display in self.realtime_display_ports.items():
            if mapped_display == display_port:
                return physical_port
        return self.physical_port_name(display_port)

    def is_active_window(self, port):
        w = self.port_widgets.get(port)
        return bool(w and w.is_connected)

    def has_window_content(self, port):
        w = self.port_widgets.get(port)
        return bool(w and (w.has_data or w.is_connected or w.is_locked or w.is_imported_data or getattr(w, 'is_exported_data', False)))

    def active_realtime_display_for(self, physical_port):
        display_port = self.realtime_display_ports.get(physical_port)
        if not display_port or display_port == physical_port:
            return None
        widget = self.port_widgets.get(display_port)
        if widget and self.is_active_window(display_port):
            return display_port
        return None

    def is_physical_port_reserved(self, physical_port):
        return (
            self.active_realtime_display_for(physical_port) is not None or
            any(self.port_widgets[p].is_locked for p in self._channel_ports_for(physical_port))
        )

    def mark_port_reserved_by_display(self, physical_port, display_port):
        widget = self.port_widgets.get(physical_port)
        if not widget:
            return
        widget.setStyleSheet("QFrame { background-color: #f5f5f5; border: 1px solid #90caf9; }")
        widget.status_label.setText(f"Routed to {display_port}")
        widget.status_label.setStyleSheet("color: #1976d2;")
        widget.connect_btn.setText("Connect")
        widget.connect_btn.setEnabled(False)
        widget.connect_btn.setStyleSheet("background-color:#e0e0e0;color:#999;border:1px solid #ccc;")
        widget.clear_btn.setEnabled(True)
        widget.clear_btn.setStyleSheet("")
        widget.lock_btn.setEnabled(False)
        widget.lock_btn.setStyleSheet("background-color:#e0e0e0;color:#999;border:1px solid #ccc;")

    def tile_style(self, port):
        w = self.port_widgets.get(port)
        bg = "#ffffff" if self.is_active_window(port) else "#e0e0e0"
        fg = "#222" if self.is_active_window(port) else "#777"
        border = "#bbb"
        border_width = 2
        if w and getattr(w, 'is_disconnect_error', False):
            border = "#d32f2f"
            border_width = 4
            fg = "#d32f2f" if not self.is_active_window(port) else "#111"
        elif w and getattr(w, 'is_exported_data', False):
            border = "#0d47a1"
        elif w and w.is_locked and w.is_imported_data:
            border = "#1b5e20"
            fg = "#1b5e20" if not self.is_active_window(port) else "#111"
        elif w and w.is_locked:
            border = "#ef6c00"
            fg = "#ef6c00" if not self.is_active_window(port) else "#111"
        return f"background-color:{bg}; color:{fg}; border:{border_width}px solid {border}; font-weight:bold;"

    def page_index_for_port(self, port):
        for page_index, ports in enumerate(getattr(self, 'page_ports', [])):
            if port in ports:
                return page_index
        if port not in self.all_ports:
            return None
        return self.all_ports.index(port) // 6

    def can_drag_port(self, port):
        page_index = self.page_index_for_port(port)
        return page_index is not None and page_index not in self.locked_pages

    def can_drop_port(self, port, target_page):
        source_page = self.page_index_for_port(port)
        if source_page is None:
            return False
        return source_page not in self.locked_pages and target_page not in self.locked_pages

    def move_port_to_page_slot(self, port, target_page, target_slot):
        if not self.can_drop_port(port, target_page):
            return
        if port not in self.all_ports:
            return
        page_groups = [list(ports) for ports in self.page_ports]
        while target_page >= len(page_groups):
            page_groups.append([])
        for ports in page_groups:
            if port in ports:
                ports.remove(port)
        insert_index = min(len(page_groups[target_page]), target_slot)
        page_groups[target_page].insert(insert_index, port)
        ordered = []
        for ports in page_groups:
            ordered.extend(ports)
        for existing_port in self.all_ports:
            if existing_port not in ordered:
                ordered.append(existing_port)
        self.all_ports = list(dict.fromkeys(ordered))
        self._rebuild_port_pages(keep_page=target_page)

    def compact_locked_page(self, page_index):
        if page_index >= len(self.page_ports):
            self.locked_page_ports[page_index] = []
            return
        page_ports = self.page_ports[page_index]
        self.locked_page_ports[page_index] = [
            p for p in page_ports
            if self.port_widgets.get(p) and self.port_widgets[p].is_locked
        ][:6]

    def toggle_page_lock(self, page_index):
        if page_index in self.locked_pages:
            self.locked_pages.remove(page_index)
            self.locked_page_ports.pop(page_index, None)
        else:
            self.locked_pages.add(page_index)
            self.compact_locked_page(page_index)
        self._rebuild_port_pages(keep_page=page_index)

    def rebuild_page_controls(self):
        while self.page_controls_layout.count():
            item = self.page_controls_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)

        for page_index, ports in enumerate(self.page_ports):
            box = QGroupBox()
            box_layout = QVBoxLayout()
            box_layout.setSpacing(4)
            box_layout.setContentsMargins(4, 4, 4, 4)

            header = QHBoxLayout()
            page_btn = QPushButton(f"Page {page_index + 1}")
            page_btn.setCheckable(True)
            page_btn.setChecked(page_index == self.current_page)
            page_btn.clicked.connect(lambda checked=False, idx=page_index: self.select_page(idx))
            lock_btn = QPushButton("🔒" if page_index in self.locked_pages else "🔓")
            lock_btn.setMaximumWidth(34)
            lock_btn.clicked.connect(lambda checked=False, idx=page_index: self.toggle_page_lock(idx))
            if page_index in self.locked_pages:
                lock_btn.setStyleSheet("background-color:#1976d2;color:white;font-weight:bold;")
            else:
                lock_btn.setStyleSheet("")
            header.addWidget(page_btn)
            header.addWidget(lock_btn)
            box_layout.addLayout(header)

            drop_area = PageDropArea(page_index, self)
            for i, port in enumerate(ports[:6]):
                tile = PortTileButton(port, page_index, self)
                drop_area.grid.addWidget(tile, i // 3, i % 3)
            box_layout.addWidget(drop_area)
            box.setLayout(box_layout)
            if page_index in self.locked_pages:
                box.setStyleSheet("QGroupBox { background:#eaf3ff; border:2px solid #1976d2; margin-top:4px; }")
            else:
                box.setStyleSheet("QGroupBox { background:#fff; border:1px solid #ccc; margin-top:4px; }")
            self.page_controls_layout.addWidget(box)

    def select_page(self, page_index):
        self.current_page = max(0, min(page_index, len(self.page_ports) - 1))
        self.update_grid()

    def schedule_reconnect(self, port, reason="unknown"):
        if self.shutting_down:
            return
        if port in self.manual_disconnect_ports:
            debug_log(f"Reconnect suppressed for {port}: manual disconnect/unlock")
            return
        if port in self.serial_threads:
            return
        attempt = self.reconnect_attempts.get(port, 0)
        if attempt >= 5:
            print(f"Reconnect abandoned for {port}: too many attempts")
            return
        self.reconnect_attempts[port] = attempt + 1
        debug_log(f"Reconnect scheduled for {port}, reason={reason}, attempt={attempt + 1}")

    def process_reconnects(self):
        if self.shutting_down:
            return
        pending_ports = list(self.reconnect_attempts.keys())
        for port in pending_ports:
            if port in self.manual_disconnect_ports:
                self.reconnect_attempts.pop(port, None)
                continue
            if port in self.serial_threads:
                self.reconnect_attempts.pop(port, None)
                continue
            if port not in self.available_ports:
                continue
            print(f"Attempting reconnect for {port} ({self.reconnect_attempts[port]}/5)")
            self.connect_port(port)
            if port in self.serial_threads:
                self.reconnect_attempts.pop(port, None)
    
    def setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout()
        main_layout.setSpacing(8)
        
        # 左侧面板
        left = QWidget()
        left.setMaximumWidth(320)
        ll = QVBoxLayout()
        
        # 工作模式
        # 全局设置
        sg = QGroupBox("Global Settings")
        sl = QVBoxLayout()
        
        bl = QHBoxLayout()
        bl.addWidget(QLabel("Baud Rate:"))
        self.baud_combo = QComboBox()
        self.baud_combo.addItems(['9600', '19200', '38400', '57600', '115200'])
        self.baud_combo.setCurrentText('115200')
        bl.addWidget(self.baud_combo)
        sl.addLayout(bl)
        
        # Excel数据导入控制
        excel_layout = QVBoxLayout()
        excel_label = QLabel("Excel Import:")
        excel_label.setFont(QFont("Arial", 9, QFont.Bold))
        excel_layout.addWidget(excel_label)
        
        # 文件选择
        file_layout = QHBoxLayout()
        self.excel_file_edit = QLineEdit()
        self.excel_file_edit.setPlaceholderText("Select Excel file...")
        self.excel_file_edit.setReadOnly(True)
        file_layout.addWidget(self.excel_file_edit)
        
        browse_btn = QPushButton("Browse")
        browse_btn.setMaximumWidth(60)
        browse_btn.clicked.connect(self.browse_excel_file)
        file_layout.addWidget(browse_btn)
        
        excel_layout.addLayout(file_layout)
        
        # COM端口选择
        port_layout = QHBoxLayout()
        port_label = QLabel("Import to:")
        port_layout.addWidget(port_label)
        
        self.excel_port_input = QLineEdit()
        self.excel_port_input.setPlaceholderText("e.g. 4 or COM4")
        self.excel_port_input.setMinimumWidth(110)
        port_layout.addWidget(self.excel_port_input)
        port_layout.addStretch()
        
        excel_layout.addLayout(port_layout)
        
        # Import speed/mode selector removed; imports use fixed fast playback.
        
        # 导入按钮
        import_btn = QPushButton("Import Excel")
        import_btn.setStyleSheet("background-color: #4CAF50; color: white;")
        import_btn.clicked.connect(self.import_excel_data)
        excel_layout.addWidget(import_btn)

        batch_import_btn = QPushButton("Batch Import")
        batch_import_btn.setStyleSheet("background-color: #2E7D32; color: white;")
        batch_import_btn.clicked.connect(self.batch_import_excel_data)
        excel_layout.addWidget(batch_import_btn)
        
        # 导入状态
        self.excel_status = QLabel("No data imported")
        self.excel_status.setStyleSheet("color: gray; font-size: 9px;")
        excel_layout.addWidget(self.excel_status)
        
        sl.addLayout(excel_layout)
        
        algo_info = QLabel("<b>Algorithm:</b> V1/V2/V4.2 running")
        algo_info.setWordWrap(True)
        sl.addWidget(algo_info)
        
        self.scan_btn = QPushButton("Scan")
        self.scan_btn.clicked.connect(self.scan_ports)
        sl.addWidget(self.scan_btn)

        # Manual port entry
        port_entry_layout = QHBoxLayout()
        port_entry_layout.addWidget(QLabel("Add Port:"))
        self.manual_port_input = QLineEdit()
        self.manual_port_input.setPlaceholderText("e.g. COM257")
        self.manual_port_input.setMaximumWidth(140)
        port_entry_layout.addWidget(self.manual_port_input)
        add_port_btn = QPushButton("Add")
        add_port_btn.setMaximumWidth(40)
        add_port_btn.clicked.connect(self.add_manual_port)
        port_entry_layout.addWidget(add_port_btn)
        sl.addLayout(port_entry_layout)
        sg.setLayout(sl)
        ll.addWidget(sg)
        
        # 批处理
        bg = QGroupBox("Batch Ops")
        bl2 = QVBoxLayout()
        self.conn_all = QPushButton("Connect All")
        self.conn_all.setStyleSheet("background-color: #4CAF50; color: white;")
        self.conn_all.clicked.connect(self.connect_all)
        self.disconn_all = QPushButton("Disconnect All")
        self.disconn_all.setStyleSheet("background-color: #f44336; color: white;")
        self.disconn_all.clicked.connect(self.disconnect_all)
        self.btn_unlock_all = QPushButton("Unlock All")
        self.btn_unlock_all.setStyleSheet("background-color: #FF9800; color: white;")
        self.btn_unlock_all.clicked.connect(self.unlock_all)
        self.clr_all = QPushButton("Clear All")
        self.clr_all.clicked.connect(self.clear_all)
        bl2.addWidget(self.conn_all)
        bl2.addWidget(self.disconn_all)
        bl2.addWidget(self.btn_unlock_all)
        bl2.addWidget(self.clr_all)
        self.batch_export_btn = QPushButton("Export All")
        self.batch_export_btn.setStyleSheet("background-color: #2196F3; color: white;")
        self.batch_export_btn.clicked.connect(self.batch_export_all)
        bl2.addWidget(self.batch_export_btn)
        bg.setLayout(bl2)
        ll.addWidget(bg)
        
        # 页面调度
        pg = QGroupBox("Pages")
        self.page_controls_layout = QVBoxLayout()
        self.page_controls_layout.setSpacing(6)
        pg.setLayout(self.page_controls_layout)
        ll.addWidget(pg)
        
        # 可用串口
        ag = QGroupBox("Scanned Ports")
        al2 = QVBoxLayout()
        self.avail_lbl = QLabel("Scanning...")
        self.avail_lbl.setWordWrap(True)
        al2.addWidget(self.avail_lbl)
        ag.setLayout(al2)
        ll.addWidget(ag)
        
        ll.addStretch()
        left.setLayout(ll)
        
        # 右侧网格
        right = QWidget()
        rl = QVBoxLayout()
        self.grid_container = QWidget()
        self.grid = QGridLayout()
        self.grid.setSpacing(8)
        # 让网格中的窗口跟随主窗口缩放
        for r in range(2):
            self.grid.setRowStretch(r, 1)
        for c in range(3):
            self.grid.setColumnStretch(c, 1)
        self.grid_container.setLayout(self.grid)
        rl.addWidget(self.grid_container)
        right.setLayout(rl)
        
        main_layout.addWidget(left)
        main_layout.addWidget(right, 1)
        central.setLayout(main_layout)
        
        self.setWindowTitle("PocketMon v4.3.1 Secure")
        self.resize(1600, 1000)
    
    def browse_excel_file(self):
        """浏览Excel文件"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, 
            "Select Excel file", 
            self.last_dialog_dir, 
            "Excel Files (*.xlsx *.xls);;All Files (*)"
        )
        if file_path:
            self.remember_dialog_path(file_path)
            self.excel_file_edit.setText(file_path)
    
    def _parse_excel_file(self, excel_file):
        import pandas as pd

        df = pd.read_excel(excel_file, sheet_name=0)
        if len(df.columns) < 1:
            raise ValueError("Excel needs at least 1 column")

        clean_data = []
        for i, row_data in enumerate(df.iloc[:, 0].tolist()):
            if pd.isna(row_data):
                print(f"跳过空数据: 行{i+1}")
                continue

            try:
                data_str = str(row_data).strip()
                if not data_str or data_str == 'nan':
                    print(f"跳过空字符串: 行{i+1}")
                    pass
                if data_str.startswith('(') and data_str.endswith(')'):
                    data_str = data_str[1:-1]

                parts = [part.strip() for part in data_str.split(',')]
                if len(parts) < 2:
                    print(f"数据格式错误（至少需要2列）: 行{i+1}, 数据={row_data}")
                    continue

                left_val = float(parts[0])
                right_val = float(parts[1])
                temperature = float(parts[2]) if len(parts) > 2 and parts[2] else None
                left_dark = float(parts[3]) if len(parts) > 3 and parts[3] else None
                right_dark = float(parts[4]) if len(parts) > 4 and parts[4] else None
                clean_data.append((left_val, right_val, temperature, left_dark, right_dark))
                print(f"解析成功: 行{i+1}, 左孔={left_val}, 右孔={right_val}")
            except (ValueError, TypeError) as e:
                print(f"数值转换错误: 行{i+1}, 数据={row_data}, 错误={e}")
            except Exception as e:
                print(f"解析错误: 行{i+1}, 数据={row_data}, 错误={e}")

        if not clean_data:
            raise ValueError("No valid fluorescence data in Excel")

        times = [(i + 1) * 6.0 / 60.0 for i in range(len(clean_data))]
        left_values = [d[0] for d in clean_data]
        right_values = [d[1] for d in clean_data]
        temperatures = [d[2] for d in clean_data]
        left_darks = [d[3] for d in clean_data]
        right_darks = [d[4] for d in clean_data]
        return times, left_values, right_values, temperatures, left_darks, right_darks

    def _parse_excel_sample_info(self, excel_file):
        info = {"Sample": "", "Reagent": "", "Program": ""}
        try:
            wb = openpyxl.load_workbook(excel_file, read_only=True, data_only=True)
            ws = wb.active
            values = {
                "Sample": ws["N2"].value,
                "Reagent": ws["N3"].value,
                "Program": ws["N4"].value,
            }
            for key, value in values.items():
                info[key] = "" if value is None else str(value).strip()
            wb.close()
        except Exception as e:
            print(f"Read sample info failed {excel_file}: {e}")
        return info

    def _is_idle_import_window(self, port):
        if port in self.available_ports:
            return False
        if port in self.serial_threads or port in self.import_threads:
            return False
        w = self.port_widgets.get(port)
        if not w:
            return True
        return not (w.has_data or w.is_connected or w.is_locked)

    def _ensure_port_widget(self, port):
        if port not in self.all_ports:
            self.all_ports.append(port)
        if port not in self.port_widgets:
            self.port_widgets[port] = PortPlotWidget(port)
        return self.port_widgets[port]

    def _channel_port_name(self, physical_port, index):
        return f"{physical_port}-CH{index + 1}"

    def _channel_ports_for(self, physical_port):
        prefix = f"{physical_port}-CH"
        return [p for p in self.port_widgets if p.startswith(prefix)]

    def _normalize_import_port(self, value):
        value = str(value or "").strip().upper()
        if not value:
            return None
        if value.isdigit():
            value = "COM" + value
        elif not value.startswith("COM"):
            value = "COM" + value
        return value

    def _next_import_port(self, preferred_port=None, reserved=None, allow_new=False):
        reserved = reserved or set()
        candidates = []
        if preferred_port:
            candidates.append(preferred_port)
        candidates.extend([p for p in self.all_ports if p not in candidates])

        for port in candidates:
            if port not in reserved and self._is_idle_import_window(port):
                return port

        if allow_new:
            return self._next_generated_import_port(reserved)

        return None

    def _next_generated_import_port(self, reserved=None):
        reserved = reserved or set()
        existing_nums = []
        for port in list(self.all_ports) + list(self.port_widgets.keys()) + list(reserved):
            match = re.match(r"COM(\d+)$", str(port).upper())
            if match:
                existing_nums.append(int(match.group(1)))

        next_num = max(existing_nums or [0]) + 1
        while True:
            port = f"COM{next_num}"
            if port not in self.all_ports and port not in self.port_widgets and port not in reserved:
                return port
            next_num += 1

    def _next_realtime_display_port(self, physical_port):
        index = 1
        while True:
            display_port = f"{physical_port}-R{index}"
            if display_port not in self.all_ports and display_port not in self.port_widgets:
                return display_port
            index += 1

    def _resolve_realtime_display_port(self, physical_port):
        current_display = self.realtime_display_ports.get(physical_port, physical_port)
        current_widget = self.port_widgets.get(current_display)
        if current_widget and not current_widget.is_imported_data:
            return current_display
        if current_widget and current_widget.is_imported_data:
            display_port = self._next_realtime_display_port(physical_port)
            self._ensure_port_widget(display_port)
            self.realtime_display_ports[physical_port] = display_port
            self._rebuild_port_pages(keep_page=self.page_index_for_port(display_port))
            print(f"{physical_port}: previous realtime window kept as history, routed to {display_port}")
            return display_port

        physical_widget = self.port_widgets.get(physical_port)
        if physical_widget and physical_widget.is_imported_data:
            display_port = self._next_realtime_display_port(physical_port)
            self._ensure_port_widget(display_port)
            self.realtime_display_ports[physical_port] = display_port
            self._rebuild_port_pages(keep_page=self.page_index_for_port(display_port))
            print(f"{physical_port}: history window kept, realtime data routed to {display_port}")
            return display_port

        self._ensure_port_widget(physical_port)
        self.realtime_display_ports[physical_port] = physical_port
        return physical_port

    def _prepare_import_window(self, target_port, excel_file):
        if target_port in self.import_threads:
            self.import_threads[target_port].stop()
            self.import_threads[target_port].wait()
            del self.import_threads[target_port]

        w = self._ensure_port_widget(target_port)
        w.clear_data(force=True, clear_filename=False)
        w.is_imported_data = True
        w.set_imported_active(excel_file)
        if hasattr(self, 'data_saver'):
            self.data_saver.reset_port_session(target_port)
        self._rebuild_port_pages()
        return w

    def _start_excel_import(self, excel_file, target_port):
        times, left_values, right_values, temperatures, left_darks, right_darks = self._parse_excel_file(excel_file)
        sample_info = self._parse_excel_sample_info(excel_file)
        w = self._prepare_import_window(target_port, excel_file)
        if any(sample_info.values()):
            w.sample_info.update(sample_info)
            w.refresh_sample_info_overlay()

        demo_mode = True
        excel_thread = ExcelDataThread(
            target_port, times, left_values, right_values,
            temperatures=temperatures, left_darks=left_darks, right_darks=right_darks,
            demo_mode=demo_mode
        )
        if demo_mode:
            excel_thread.emit_interval = self.data_emit_interval
            print(f"Import playback interval: {self.data_emit_interval} seconds")

        excel_thread.data_ready.connect(self.on_import_data)
        excel_thread.finished.connect(lambda p=target_port: self.on_import_finished(p))
        self.import_threads[target_port] = excel_thread
        excel_thread.start()

        mode_desc = "Fast import playback"
        print(f"Excel数据导入成功: {len(times)} 个数据点到 {target_port} ({mode_desc})")
        print(f"数据格式: 左孔荧光({min(left_values):.1f}-{max(left_values):.1f}), 右孔荧光({min(right_values):.1f}-{max(right_values):.1f})")
        print(f"时间范围: {min(times):.1f}-{max(times):.1f} 分钟 (间隔6秒)")
        return len(times)

    def on_import_finished(self, port):
        self.import_threads.pop(port, None)
        if port in self.port_widgets:
            self.port_widgets[port].update_final_delta_display()
            if self.port_widgets[port].is_imported_data:
                self.port_widgets[port].set_imported_active()

    def import_excel_data(self):
        """导入Excel数据到一个空闲窗口"""
        excel_file = self.excel_file_edit.text()
        if not excel_file:
            QMessageBox.warning(self, "Warning", "Select an Excel file first")
            return
        self.remember_dialog_path(excel_file)

        try:
            preferred_port = self._normalize_import_port(self.excel_port_input.text())
            target_port = self._next_import_port(preferred_port, allow_new=True)
            if not target_port:
                QMessageBox.warning(self, "Warning", "No idle window available. Unlock and clear a window first.")
                return
            point_count = self._start_excel_import(excel_file, target_port)
            self.excel_status.setText(f"Imported {point_count} points to {target_port}")
            self.excel_status.setStyleSheet("color: green; font-size: 9px;")
        except ImportError:
            QMessageBox.critical(self, "Error", "Need pandas: pip install pandas openpyxl")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Excel import failed: {str(e)}")
            self.excel_status.setText("Import failed")
            self.excel_status.setStyleSheet("color: red; font-size: 9px;")

    def batch_import_excel_data(self):
        """批量导入Excel数据到空闲窗口"""
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Excel files",
            self.last_dialog_dir,
            "Excel Files (*.xlsx *.xls);;All Files (*)"
        )
        if not files:
            return
        self.remember_dialog_path(files[0])

        imported = 0
        failed = []
        reserved = set()
        for excel_file in files:
            try:
                target_port = self._next_import_port(reserved=reserved, allow_new=True)
                if not target_port:
                    failed.append(f"{os.path.basename(excel_file)}: no idle window available")
                    continue
                reserved.add(target_port)
                self._start_excel_import(excel_file, target_port)
                imported += 1
            except Exception as e:
                failed.append(f"{os.path.basename(excel_file)}: {e}")
                print(f"批量导入失败 {excel_file}: {e}")

        self.excel_status.setText(f"Batch imported {imported}/{len(files)} files")
        self.excel_status.setStyleSheet("color: green; font-size: 9px;" if imported else "color: red; font-size: 9px;")
        if failed:
            QMessageBox.warning(self, "Batch Import", "Some files failed:\n" + "\n".join(failed[:5]))
    
    def on_import_data(self, port, v1, v2, excel_time=None, temperature=None, left_dark=None, right_dark=None):
        # 模拟完整数据格式：(1078,1276,43.0,520,456) -> v1=左孔荧光, v2=右孔荧光
        # 生成模拟的完整5列数据用于显示
        if temperature is not None and left_dark is not None and right_dark is not None:
            full_data = f"{int(v1)},{int(v2)},{float(temperature):.1f},{int(left_dark)},{int(right_dark)}"
        else:
            full_data = f"{int(v1)},{int(v2)}"
        debug_log(f"接收Excel数据: {port} -> {full_data}")
        
        # 保存数据到Excel文件
        try:
            self.data_saver.save_data_point(port, v1, v2, temperature, left_dark, right_dark, raw_data=full_data)
        except Exception as e:
            print(f"Save data failed: {e}")
        
        # 模拟模式下，直接发送数据到窗口，不需要连接状态检查
        if port in self.port_widgets:
            w = self.port_widgets[port]
            w.add_data(v1, v2, excel_time)
            # Imported/demo history should stay a green locked history window,
            # not look like an actively connected real-time collection.
            if w.is_imported_data:
                w.is_connected = False
                w.status_label.setText("◆")
                w.status_label.setStyleSheet("color: #2e7d32;")
                w.connect_btn.setText("Connect")
                w.connect_btn.setEnabled(False)
                w.connect_btn.setStyleSheet("background-color:#e0e0e0;color:#999;border:1px solid #ccc;")
            elif not w.is_connected:
                w.set_connected(True, is_real=False)
        else:
            print(f"忽略模拟/导入数据: 窗口不存在 {port}")
    
    def _rebuild_port_pages(self, keep_page=None):
        """根据self.all_ports重建页面布局"""
        prioritized = self.build_port_order()
        self.all_ports = prioritized

        self.page_ports = self.build_page_groups(prioritized)

        # 确保所有端口都有widget
        for port in self.all_ports:
            if port not in self.port_widgets:
                w = PortPlotWidget(port)
                self.port_widgets[port] = w

        if keep_page is not None:
            self.current_page = max(0, min(keep_page, len(self.page_ports) - 1))
        elif self.current_page >= len(self.page_ports):
            self.current_page = max(0, len(self.page_ports) - 1)
        self.update_grid()

    def add_manual_port(self):
        port_name = self.manual_port_input.text().strip().upper()
        if not port_name.startswith('COM'):
            port_name = 'COM' + port_name
        if port_name in self.all_ports:
            QMessageBox.information(self, "Info", f"{port_name} already in list")
            return
        if port_name in self.available_ports:
            QMessageBox.information(self, "Info", f"{port_name} found")
            return
        self.all_ports.append(port_name)
        self._rebuild_port_pages()
        self.manual_port_input.clear()
        QMessageBox.information(self, "Added", f"Added {port_name}")

    def scan_ports_async(self):
        """扫描可用串口,可用端口前置"""
        print("开始扫描端口...")
        self.available_ports = []

        try:
            ports = list(serial.tools.list_ports.comports())
            for p in ports:
                self.available_ports.append(p.device)
        except Exception as e:
            print(f"扫描错误: {e}")
        # 动态构建all_ports: 保留当前手动顺序，只把新扫描到的端口追加到未锁定区域末尾
        for port in self.available_ports:
            if port not in self.all_ports:
                self.all_ports.append(port)
        if not self.all_ports:
            self.all_ports = list(self.available_ports)
        prioritized = self.build_port_order()
        self.all_ports = prioritized

        self.page_ports = self.build_page_groups(prioritized)

        # 更新可用端口显示
        if self.available_ports:
            self.avail_lbl.setText(f"{', '.join(self.available_ports)}")
        else:
            self.avail_lbl.setText("No serial ports detected")

        # 创建/更新所有端口的控件
        for port in self.all_ports:
            if port not in self.port_widgets:
                w = PortPlotWidget(port)
                self.port_widgets[port] = w
            else:
                w = self.port_widgets[port]

            # [V39] Skip locked ports entirely during scan refresh
            if w.is_locked or w.is_imported_data:
                continue

            reserved_display = self.active_realtime_display_for(port)
            if reserved_display:
                self.mark_port_reserved_by_display(port, reserved_display)
                continue

            if port in self.available_ports:
                # Available: restore normal appearance
                w.refresh_visual_state()
                w.connect_btn.setEnabled(True)
                w.connect_btn.setStyleSheet("")
                w.export_btn.setEnabled(True)
                w.export_btn.setStyleSheet("")
                w.clear_btn.setEnabled(True)
                w.clear_btn.setStyleSheet("")
                w.lock_btn.setEnabled(True)
                w.lock_btn.setStyleSheet("")
                w.filename_input.setEnabled(True)
                w.filename_input.setStyleSheet("")
                w.title_label.setStyleSheet("")
                w.plot.setBackground("w")
                w.plot.setEnabled(True)
                if not w.is_connected:
                    w.status_label.setText("Pending")
                    w.status_label.setStyleSheet("color: gray;")
                    w.status_label.setToolTip("")
            else:
                # Unavailable: grey out, but ONLY if not connected
                if not w.is_connected:
                    w.setStyleSheet("QFrame { background-color: #f5f5f5; border: 1px solid #ddd; }")
                    w.status_label.setStyleSheet("color: #999999;")
                    w.connect_btn.setEnabled(False)
                    w.connect_btn.setStyleSheet("background-color: #e0e0e0; color: #999999; border: 1px solid #ccc;")
                    w.export_btn.setEnabled(False)
                    w.export_btn.setStyleSheet("background-color: #e0e0e0; color: #999999; border: 1px solid #ccc;")
                    w.clear_btn.setEnabled(False)
                    w.clear_btn.setStyleSheet("background-color: #e0e0e0; color: #999999; border: 1px solid #ccc;")
                    w.lock_btn.setEnabled(False)
                    w.lock_btn.setStyleSheet("background-color: #e0e0e0; color: #999999; border: 1px solid #ccc;")
                    w.filename_input.setEnabled(False)
                    w.filename_input.setStyleSheet("background-color: #f0f0f0; color: #999999; border: 1px solid #ccc;")
                    w.title_label.setStyleSheet("color: #999999;")
                    w.plot.setBackground("#f0f0f0")
                    w.plot.setEnabled(False)
                    w.status_label.setText("Offline")
                    w.status_label.setStyleSheet("color: #999999;")


        # [V39] Keep current page
        if self.current_page >= len(self.page_ports):
            self.current_page = max(0, len(self.page_ports) - 1)
        self.prune_inactive_unavailable_windows()
        self.update_grid()
        self.update_stats()
    
    def scan_ports(self):
        """手动扫描按钮调用"""
        self.scan_ports_async()
        QMessageBox.information(self, "Scan Done", f"Found {len(self.available_ports)} serial ports\nAvailable ports moved to front")
    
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
        
        self.rebuild_page_controls()
    
    def toggle_port_connection(self, port):
        requested_port = port
        port = self.physical_port_name(port)
        requested_widget = self.port_widgets.get(requested_port)
        # [V40] locked = no connect/disconnect
        if requested_widget and requested_widget.is_locked and not getattr(requested_widget, 'is_disconnect_error', False):
            return
        if requested_port == port and port in self.port_widgets and self.port_widgets[port].is_locked:
            return
        reserved_display = self.active_realtime_display_for(port)
        if reserved_display:
            self.mark_port_reserved_by_display(port, reserved_display)
            self.update_stats()
            return
        if port in self.serial_threads and self.serial_threads[port].isRunning():
            self.disconnect_port(port, manual=True)
        else:
            self.manual_disconnect_ports.discard(port)
            self.connect_port(port)
        self.update_stats()
    
    def connect_port(self, port, show_error=True):
        self.last_connect_error = ""
        reserved_display = self.active_realtime_display_for(port)
        if reserved_display:
            self.mark_port_reserved_by_display(port, reserved_display)
            self.update_stats()
            return False
        if port in self.serial_threads:
            if self.serial_threads[port].isRunning():
                return True
            self.serial_threads.pop(port, None)
        try:
            baudrate = int(self.baud_combo.currentText()) if hasattr(self, 'baud_combo') else 115200
            ser = serial.Serial(port=port, baudrate=baudrate, timeout=0.1)
            print(f"端口 {port} 在 {baudrate} 波特率下连接成功")
            
            # 重置端口开始时间，确保从0开始计算
            if hasattr(self, 'data_saver'):
                self.data_saver.start_times[port] = time.time()
                print(f"重置端口 {port} 开始时间")
            
            # 使用成功的波特率创建线程
            t = SerialReaderThread(port, baudrate, ser)
            t.data_received.connect(self.on_real_data)
            t.multichannel_received.connect(self.on_multichannel_data)
            t.format_error.connect(self.on_format_mismatch)
            t.disconnected.connect(self.on_serial_disconnected)
            self.serial_threads[port] = t
            self.port_health[port] = {'valid_frames': 0, 'invalid_frames': 0, 'last_data_time': None}
            t.start()
            
            pending_port = self.realtime_display_ports.get(port, port)
            for status_port in dict.fromkeys([port, pending_port]):
                widget = self.port_widgets.get(status_port)
                if not widget:
                    continue
                if widget.has_data and getattr(widget, 'is_disconnect_error', False):
                    continue
                widget.is_disconnect_error = False
                widget.setToolTip("")
                widget.set_pending("Waiting")
            print(f"端口 {port} 已打开，等待有效数据，波特率: {baudrate}")
            self.update_stats()
            return True
        except Exception as e:
            self.last_connect_error = str(e)
            print(f"连接失败 {port}: {e}")
            if port in self.port_widgets:
                self.port_widgets[port].status_label.setText("✗")
                self.port_widgets[port].status_label.setStyleSheet("color: red;")
                self.port_widgets[port].status_label.setToolTip(str(e))
            if show_error:
                QMessageBox.warning(self, "Connect failed", f"{port}: {e}")
            return False
    
    def on_real_data(self, port, v1, v2, temperature=None, left_dark=None, right_dark=None):
        # 使用真实的温度数据，不再生成随机数
        if temperature is None or left_dark is None or right_dark is None:
            print(f"Real data missing source fields, ignored: {port}, {v1}, {v2}")
            return
        full_data = f"{int(v1)},{int(v2)},{temperature:.1f},{int(left_dark)},{int(right_dark)}"
        
        # 数据格式验证
        if not self.validate_data_format(v1, v2, temperature, left_dark, right_dark):
            print(f"Data validation failed, disconnecting: {port}")
            if port in self.port_health:
                self.port_health[port]['invalid_frames'] += 1
            self.disconnect_invalid_port(port)
            return
        if port in self.port_health:
            self.port_health[port]['valid_frames'] += 1
            self.port_health[port]['last_data_time'] = time.time()
        display_port = self._resolve_realtime_display_port(port)

        # Real device data takes ownership of the window. If this COM was showing
        # imported/demo history, replace it with a fresh real-time run.
        if False and port in self.port_widgets and self.port_widgets[port].is_imported_data:
            print(f"{port}: 真实数据进入，清除导入历史并重新开始实时曲线")
            self.port_widgets[port].clear_data(force=True, clear_filename=True)
        
        # 首次验证通过，自动锁定窗口
        if display_port in self.port_widgets and not self.port_widgets[display_port].is_locked:
            self.port_widgets[display_port].is_locked = True
            self.port_widgets[display_port].lock_btn.setText("🔒")
            self.port_widgets[display_port].lock_btn.setStyleSheet("background-color: #ff9800; color: white;")
            self.port_widgets[display_port].lock_btn.setToolTip("Locked (data validated), batch ops will skip")
            self.port_widgets[display_port].setStyleSheet("QFrame { border: 2px solid #ff9800; }")
            self.port_widgets[display_port].ensure_default_filename()
            print(f"{port}: 数据验证通过，自动锁定窗口")
        
        # 确保端口开始时间正确设置（第一次接收数据时）
        if hasattr(self, 'data_saver') and display_port not in self.data_saver.start_times:
            self.data_saver.start_times[display_port] = time.time()
        
        # 保存数据到运行期日志
        try:
            self.data_saver.save_data_point(display_port, v1, v2, temperature, left_dark, right_dark, raw_data=full_data)
        except Exception as e:
            print(f"Save data failed: {e}")
        
        # 添加数据到端口窗口（只传递荧光值用于绘图）
        if display_port in self.port_widgets:
            if not self.port_widgets[display_port].is_connected:
                self.port_widgets[display_port].set_connected(True, True)
            # [V39] Reset start_time on first real data - Issue 3
            if not self.port_widgets[display_port].has_data:
                self.port_widgets[display_port].start_time = time.time()
                if hasattr(self, "data_saver") and display_port in self.data_saver.start_times:
                    self.data_saver.start_times[display_port] = time.time()
            self.port_widgets[display_port].add_data(v1, v2)

    def on_multichannel_data(self, port, values):
        if not values:
            return
        if port in self.port_health:
            self.port_health[port]['valid_frames'] += 1
            self.port_health[port]['last_data_time'] = time.time()

        created = False
        raw_data = ",".join(str(v) for v in values)
        for i, value in enumerate(values):
            display_port = self._channel_port_name(port, i)
            if display_port not in self.port_widgets:
                self._ensure_port_widget(display_port)
                created = True

            w = self.port_widgets[display_port]
            if not w.is_locked:
                w.is_locked = True
                w.lock_btn.setText("🔒")
                w.lock_btn.setStyleSheet("background-color: #ff9800; color: white;")
                w.lock_btn.setToolTip("Locked (data validated), batch ops will skip")
                w.ensure_default_filename()
            if not w.is_connected:
                w.set_connected(True, True)
            if not w.has_data:
                w.start_time = time.time()
                if hasattr(self, "data_saver"):
                    self.data_saver.start_times[display_port] = time.time()

            try:
                self.data_saver.save_data_point(display_port, value, None, raw_data=raw_data)
            except Exception as e:
                print(f"Save multichannel data failed {display_port}: {e}")
            w.add_data(value, None)

        if created:
            self._rebuild_port_pages(keep_page=self.current_page)
        self.update_stats()

    def on_serial_disconnected(self, port, reason):
        self.serial_threads.pop(port, None)
        self.port_health.pop(port, None)
        self.reconnect_attempts.pop(port, None)

        display_port = self.realtime_display_ports.get(port, port)
        widget = self.port_widgets.get(display_port) or self.port_widgets.get(port)
        channel_widgets = [self.port_widgets[p] for p in self._channel_ports_for(port)]
        handled_widgets = channel_widgets or ([widget] if widget else [])
        for widget in handled_widgets:
            if widget.has_data and not widget.is_imported_data:
                widget.mark_disconnect_error(f"{port} disconnected: {reason}")
                widget.add_missing_data_point()
                if hasattr(self, 'data_saver'):
                    self.data_saver.save_data_point(widget.port_name, None, None, raw_data="")
            else:
                widget.set_connected(False)
        self.update_stats()
        print(f"{port}: serial disconnected: {reason}")

    def validate_data_format(self, v1, v2, temperature, left_dark, right_dark):
        """验证数据格式是否有效（只检查是否为有限数值，不检查范围）"""
        try:
            import math
            if any(math.isnan(x) or math.isinf(x) for x in [v1, v2, temperature, left_dark, right_dark]):
                print(f"数据包含无效值: NaN或无穷大")
                return False
            return True
        except Exception as e:
            print(f"数据验证异常: {e}")
            return False


    def connect_all(self):
        if self.current_page >= len(self.page_ports):
            return
        try:
            self.available_ports = [p.device for p in serial.tools.list_ports.comports()]
        except Exception as e:
            print(f"扫描错误: {e}")
            self.available_ports = []
        ports = [p for p in self.available_ports if p in self.port_widgets]
        c = 0
        failed = []
        for p in ports:
            if self.is_physical_port_reserved(p):
                continue
            if p not in self.serial_threads or not self.serial_threads[p].isRunning():
                self.manual_disconnect_ports.discard(p)
                if self.connect_port(p, show_error=False):
                    c += 1
                else:
                    failed.append(f"{p} ({getattr(self, 'last_connect_error', '')})")
        msg = f"Connected {c} ports"
        if failed:
            msg += "\nFailed: " + ", ".join(failed)
        QMessageBox.information(self, "Done", msg)
        self.update_stats()
    

    def disconnect_all(self):
        """Disconnect all unlocked windows"""
        skipped = 0
        disconnected = 0
        
        for port in list(self.serial_threads.keys()):
            display_port = self.realtime_display_ports.get(port, port)
            lock_widget = self.port_widgets.get(display_port) or self.port_widgets.get(port)
            channel_locked = any(self.port_widgets[p].is_locked for p in self._channel_ports_for(port))
            if (lock_widget and lock_widget.is_locked) or channel_locked:
                skipped += 1
                print(f"跳过锁定窗口 {port}")
            else:
                self.disconnect_port(port, manual=True)
                disconnected += 1
        
        msg = f"Disconnected {disconnected} windows"
        if skipped > 0:
            msg += f"\nSkipped {skipped} locked windows"

        self.update_stats()
        
        # [V39] 弹窗提示断开结果
        QMessageBox.information(self, "Disconnect Done", msg)
    
    def disconnect_invalid_port(self, port):
        """断开无效端口连接"""
        print(f"断开无效端口: {port}")

        if port in self.serial_threads:
            self.serial_threads[port].stop()
            del self.serial_threads[port]
        self.port_health.pop(port, None)

        # 从available_ports中移除
        if port in self.available_ports:
            self.available_ports.remove(port)

        if port in self.port_widgets:
            w = self.port_widgets[port]
            w.set_connected(False)
            w.status_label.setText("Mismatch")
            w.status_label.setStyleSheet("color: red;")
            w.status_label.setToolTip("Data format mismatch, port disabled")
            w.connect_btn.setText("Connect")
            w.connect_btn.setStyleSheet("")
            # 禁用所有控件
            w.setStyleSheet("QFrame { background-color: #f5f5f5; border: 1px solid #ddd; }")
            w.connect_btn.setEnabled(False)
            w.connect_btn.setStyleSheet("background-color: #e0e0e0; color: #999999; border: 1px solid #ccc;")
            w.export_btn.setEnabled(False)
            w.export_btn.setStyleSheet("background-color: #e0e0e0; color: #999999; border: 1px solid #ccc;")
            w.clear_btn.setEnabled(False)
            w.clear_btn.setStyleSheet("background-color: #e0e0e0; color: #999999; border: 1px solid #ccc;")
            w.lock_btn.setEnabled(False)
            w.lock_btn.setStyleSheet("background-color: #e0e0e0; color: #999999; border: 1px solid #ccc;")
            w.filename_input.setEnabled(False)
            w.filename_input.setStyleSheet("background-color: #f0f0f0; color: #999999; border: 1px solid #ccc;")
            w.title_label.setStyleSheet("color: #999999;")
            w.plot.setBackground('#f0f0f0')
            w.plot.setEnabled(False)

        # 重新排序: 此端口移到末尾
        self._rebuild_port_pages()
        self.update_stats()
        print(f"已断开 {port} 并后置")


    def disconnect_port(self, port, manual=False):
        """断开指定端口的连接"""
        if manual:
            self.manual_disconnect_ports.add(port)
        else:
            self.manual_disconnect_ports.discard(port)
        if port in self.serial_threads:
            self.serial_threads[port].stop()
            del self.serial_threads[port]
        self.port_health.pop(port, None)
        self.reconnect_attempts.pop(port, None)
        
        targets = self._channel_ports_for(port) or ([port] if port in self.port_widgets else [])
        for target in targets:
            self.port_widgets[target].update_final_delta_display()
            self.port_widgets[target].set_connected(False)
        
        if hasattr(self, 'data_saver') and port in self.data_saver.start_times:
            self.data_saver.start_times[port] = time.time()
        
        self.update_stats()
        print(f"端口 {port} 已断开连接")


    def unlock_all(self):
        """一键解锁所有窗口"""
        unlocked = 0
        for port, w in self.port_widgets.items():
            if w.is_locked:
                w.is_locked = False
                w.is_disconnect_error = False
                self.manual_disconnect_ports.add(port)
                self.reconnect_attempts.pop(port, None)
                w.lock_btn.setText("🔓")
                w.lock_btn.setStyleSheet("")
                w.lock_btn.setToolTip("Click to lock, prevent accidental ops")
                w.refresh_visual_state()
                w.filename_input.repaint()
                unlocked += 1

        # 重新启用因格式不匹配被禁用的端口
        for port, w in self.port_widgets.items():
            if not w.connect_btn.isEnabled() and port in self.available_ports:
                reserved_display = self.active_realtime_display_for(port)
                if reserved_display:
                    self.mark_port_reserved_by_display(port, reserved_display)
                    continue
                w.refresh_visual_state()
                w.connect_btn.setEnabled(True)
                w.connect_btn.setStyleSheet("")
                w.export_btn.setEnabled(True)
                w.export_btn.setStyleSheet("")
                w.clear_btn.setEnabled(True)
                w.clear_btn.setStyleSheet("")
                w.lock_btn.setEnabled(True)
                w.lock_btn.setStyleSheet("")
                w.filename_input.setEnabled(True)
                w.filename_input.setStyleSheet("")
                w.title_label.setStyleSheet("")
                w.plot.setBackground('w')
                w.plot.setEnabled(True)
                w.status_label.setText("Ready")
                w.status_label.setStyleSheet("color: gray;")
                w.status_label.setToolTip("")

        msg = f"Unlocked {unlocked} windows"
        self.update_grid()
        self.update_stats()

        print(f"一键解锁完成: {unlocked} 个窗口已解锁")


    def batch_export_all(self):
        """Batch export all locked windows"""
        folder = QFileDialog.getExistingDirectory(self, "Select Save Folder", self.last_dialog_dir)
        if not folder:
            return
        self.remember_dialog_path(folder)
        exported = 0
        failed = 0
        for port, widget in self.port_widgets.items():
            if widget.is_locked and widget.data1:
                try:
                    result = widget.export_data(default_folder=folder)
                    if result:
                        exported += 1
                    else:
                        failed += 1
                except Exception as e:
                    print(f"Batch export failed {port}: {e}")
                    failed += 1
        self.update_grid()
        self.update_stats()
        QMessageBox.information(self, "Batch Export Done", f"Exported: {exported}\nFailed: {failed}")

    def clear_all(self):
        """Clear all unlocked windows"""
        skipped = 0
        cleared = 0
        for port, w in self.port_widgets.items():
            if w.is_locked:
                skipped += 1
                print(f"跳过锁定窗口 {port}")
            else:
                w.clear_data()
                cleared += 1
        
        self.prune_inactive_unavailable_windows()
        self.update_grid()
        self.update_stats()

        msg = f"Cleared {cleared} windows"
        if skipped > 0:
            msg += f"\nSkipped {skipped} locked windows"
        QMessageBox.information(self, "Done", msg)
    

    def on_format_mismatch(self, port, reason):
        """数据格式不匹配 - 断开连接并禁用此端口"""
        print(f"格式不匹配: {port}, 原因: {reason}")
        self.disconnect_invalid_port(port)


    def prev_page(self):
        if self.current_page > 0:
            self.current_page -= 1
            self.update_grid()
    

    def next_page(self):
        if self.current_page < len(self.page_ports) - 1:
            self.current_page += 1
            self.update_grid()
    

    def update_stats(self):
        if hasattr(self, 'page_controls_layout') and hasattr(self, 'page_ports'):
            self.rebuild_page_controls()

    def prune_inactive_unavailable_windows(self):
        removed = []
        for port, widget in list(self.port_widgets.items()):
            if port in self.available_ports:
                continue
            if self.has_window_content(port):
                continue
            removed.append(port)
            widget.setParent(None)
            widget.deleteLater()
            self.port_widgets.pop(port, None)
            self.realtime_display_ports.pop(port, None)
            for physical_port, display_port in list(self.realtime_display_ports.items()):
                if display_port == port:
                    self.realtime_display_ports.pop(physical_port, None)
        if removed:
            removed_set = set(removed)
            self.all_ports = [p for p in self.all_ports if p not in removed_set]
            for page in list(self.locked_page_ports):
                self.locked_page_ports[page] = [p for p in self.locked_page_ports[page] if p not in removed_set]
            self._rebuild_port_pages(keep_page=self.current_page)
        else:
            self.update_stats()

    def check_inactive_realtime_windows(self):
        now = time.time()
        changed = False
        inactive_seconds = 120
        for port, widget in list(self.port_widgets.items()):
            if not widget.is_locked or not widget.has_data or widget.is_imported_data:
                continue
            if not widget.last_data_time:
                continue
            physical_port = self.physical_port_for_display(port)
            thread = self.serial_threads.get(physical_port)
            if now - widget.last_data_time < inactive_seconds:
                if getattr(widget, 'is_disconnect_error', False):
                    if not thread or not thread.isRunning():
                        widget.add_missing_data_point()
                        if hasattr(self, 'data_saver'):
                            self.data_saver.save_data_point(port, None, None, raw_data="")
                continue

            if getattr(widget, 'is_disconnect_error', False):
                continue
            if not thread or not thread.isRunning():
                continue

            widget.set_imported_active()
            print(f"{port}: realtime input inactive for {inactive_seconds}s, marked as history")
            changed = True

        if changed:
            self.update_grid()
    

    def closeEvent(self, event):
        """确保所有线程和资源正确关闭"""
        connected_ports = len(self.serial_threads) + sum(
            1 for t in self.import_threads.values() if t.isRunning()
        )
        data_windows = sum(1 for w in self.port_widgets.values() if w.has_data)
        prompt = (
            f"Closing the main window will disconnect all active ports and stop data collection.\n\n"
            f"Active connections: {connected_ports}\n"
            f"Windows with data: {data_windows}\n\n"
            f"Do you want to exit?"
        )
        reply = QMessageBox.question(
            self,
            "Confirm Exit",
            prompt,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            event.ignore()
            return

        self.shutting_down = True
        print("正在关闭程序，停止所有线程...")
        self.save_settings()
        
        self.reconnect_timer.stop()
        self.flush_timer.stop()
        
        # 关闭所有数据文件
        if hasattr(self, 'data_saver'):
            print("正在关闭数据文件...")
            self.data_saver.close_all_files()
        
        # 停止所有串口线程
        for port, thread in list(self.serial_threads.items()):
            print(f"停止串口线程 {port}...")
            thread.stop()
        self.serial_threads.clear()
        
        # 停止所有模拟线程
        for port, thread in list(self.import_threads.items()):
            print(f"停止模拟线程 {port}...")
            thread.stop()
        self.import_threads.clear()
        
        print("所有线程已停止，程序关闭")
        event.accept()


def main():
    """主函数"""
    try:
        app = QApplication(sys.argv)
        monitor = ResearchMonitor()
        monitor.show()
        sys.exit(app.exec_())
    except Exception as e:
        print(f"启动失败: {e}")
        input("Press Enter to exit...")

if __name__ == '__main__':
    main()

