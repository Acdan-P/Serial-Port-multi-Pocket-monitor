#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from pocketmon_v41_reliable import PortPlotWidget, DataSaver, ResearchMonitor


def ensure_app():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_port_time_alignment():
    ensure_app()
    widget = PortPlotWidget("COM_TEST")
    for i in range(40):
        widget.add_data(1000 + i, 1200 + i, None)

    assert widget.data1[0][0] == 0.1
    assert widget.data1[-1][0] == 4.0
    assert widget.algo_labels["V1"]["L"].text() == "<b>L:4.0</b>"

    widget.clear_data(force=True)
    for i in range(3):
        widget.add_data(2000 + i, 3000 + i, None)

    assert [x for x, _ in widget.data1] == [0.1, 0.2, 0.3]


def test_data_saver_session_reset():
    class DummyWidget:
        def get_algorithm_snapshot(self, algo_name):
            return {
                "L": {"is_positive": False, "positive_time": None},
                "R": {"is_positive": False, "positive_time": None},
            }

    class DummyMain:
        def __init__(self):
            self.port_widgets = {"COMX": DummyWidget()}

    saver = DataSaver(DummyMain())
    for i in range(4):
        saver.save_data_point("COMX", 10 + i, 20 + i)
    assert [row[1] for row in saver.data_buffers["COMX"]] == [0.1, 0.2, 0.3, 0.4]

    first_file = saver.current_files["COMX"]
    saver.reset_port_session("COMX")
    for i in range(2):
        saver.save_data_point("COMX", 30 + i, 40 + i)

    assert [row[1] for row in saver.data_buffers["COMX"]] == [0.1, 0.2]
    assert saver.current_files["COMX"] != first_file
    saver.close_all_files()


def test_locked_windows_keep_position():
    ensure_app()
    monitor = ResearchMonitor()
    monitor.flush_timer.stop()
    monitor.reconnect_timer.stop()

    monitor.all_ports = ["COM1", "COM2", "COM3", "COM4"]
    monitor.available_ports = ["COM1", "COM2", "COM3", "COM4"]
    monitor.page_ports = [["COM1", "COM2", "COM3", "COM4"]]

    for port in monitor.all_ports:
        if port not in monitor.port_widgets:
            monitor.port_widgets[port] = PortPlotWidget(port)

    monitor.port_widgets["COM2"].is_locked = True
    monitor.port_widgets["COM4"].is_connected = True

    order = monitor.build_port_order()
    assert order[1] == "COM2"
    monitor.deleteLater()


if __name__ == "__main__":
    app = ensure_app()
    test_port_time_alignment()
    test_data_saver_session_reset()
    test_locked_windows_keep_position()
    print("test_v41_reliable: PASS")
    app.quit()
    sys.exit(0)
