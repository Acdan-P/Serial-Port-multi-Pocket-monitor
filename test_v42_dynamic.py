#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from pocketmon_v42_dynamic import ResearchMonitor, PortPlotWidget


def ensure_app():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def build_monitor():
    monitor = ResearchMonitor()
    monitor.flush_timer.stop()
    monitor.reconnect_timer.stop()
    monitor.all_ports = ['COM1', 'COM2', 'COM3', 'COM4', 'COM5', 'COM6', 'COM7', 'COM8']
    monitor.available_ports = ['COM1', 'COM2', 'COM3', 'COM4']
    for port in monitor.all_ports:
        if port not in monitor.port_widgets:
            monitor.port_widgets[port] = PortPlotWidget(port)
    monitor.update_page_ports(monitor.all_ports)
    monitor.update_grid()
    return monitor


def build_monitor_with_settings():
    monitor = ResearchMonitor()
    monitor.flush_timer.stop()
    monitor.reconnect_timer.stop()
    return monitor


def test_window_count_slider():
    ensure_app()
    monitor = build_monitor()

    monitor.on_window_count_changed(0)
    monitor.window_count_timer.stop()
    monitor.apply_window_count_change()
    assert monitor.window_count == 1
    assert monitor.page_ports[0] == ['COM1']

    monitor.on_window_count_changed(3)
    monitor.window_count_timer.stop()
    monitor.apply_window_count_change()
    assert monitor.window_count == 6
    assert monitor.page_ports[0] == ['COM1', 'COM2', 'COM3', 'COM4', 'COM5', 'COM6']

    monitor.deleteLater()


def test_placeholder_tiles_are_off_and_layout_can_shrink_below_six():
    ensure_app()
    monitor = build_monitor()

    monitor.on_window_count_changed(0)
    monitor.window_count_timer.stop()
    monitor.apply_window_count_change()
    assert len(monitor.page_ports[0]) == 1

    monitor.on_window_count_changed(3)
    monitor.window_count_timer.stop()
    monitor.apply_window_count_change()
    assert monitor.port_widgets['COM5'].status_label.text() == 'OFF'
    assert monitor.port_widgets['COM6'].status_label.text() == 'OFF'

    monitor.deleteLater()


def test_window_count_persistence():
    ensure_app()
    seed = build_monitor_with_settings()
    seed.settings.setValue("window_count", 4)
    seed.settings.sync()
    seed.deleteLater()

    monitor = build_monitor_with_settings()
    assert monitor.window_count == 4
    monitor.settings.setValue("window_count", 6)
    monitor.settings.sync()
    monitor.deleteLater()


def test_tile_swap_and_lock_protection():
    ensure_app()
    monitor = build_monitor()

    monitor.swap_port_positions('COM1', 'COM4')
    assert monitor.get_current_port_order()[:4] == ['COM4', 'COM2', 'COM3', 'COM1']

    monitor.port_widgets['COM2'].is_locked = True
    before = monitor.get_current_port_order()
    monitor.swap_port_positions('COM2', 'COM3')
    after = monitor.get_current_port_order()
    assert before == after

    monitor.deleteLater()


if __name__ == "__main__":
    app = ensure_app()
    test_window_count_slider()
    test_placeholder_tiles_are_off_and_layout_can_shrink_below_six()
    test_window_count_persistence()
    test_tile_swap_and_lock_protection()
    print("test_v42_dynamic: PASS")
    app.quit()
    sys.exit(0)
