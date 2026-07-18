import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser
import serial
import serial.tools.list_ports
import threading
import time
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import queue

# --- 全局配置 ---
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial Unicode MS']
plt.rcParams['axes.unicode_minus'] = False
plt.rcParams['font.size'] = 12


class EditableChannelLabel(ttk.Frame):
    """自定义组件：支持点击原位编辑的通道标签 + 复选框显隐控制"""
    def __init__(self, parent, index, default_name="CH", color="#0000FF", on_rename_callback=None, on_visibility_callback=None):
        super().__init__(parent)
        self.index = index
        self.color = color
        self.on_rename_callback = on_rename_callback
        self.on_visibility_callback = on_visibility_callback

        self.visible_var = tk.IntVar(value=1)
        self.checkbox = ttk.Checkbutton(self, variable=self.visible_var, command=self.toggle_visibility)
        self.checkbox.pack(side=tk.LEFT, padx=(0, 2))

        self.color_btn = tk.Canvas(self, width=16, height=16, bg=color, highlightthickness=1, relief='solid')
        self.color_btn.pack(side=tk.LEFT, padx=(0, 5))
        self.color_btn.bind("<Button-1>", lambda e: self.change_color())

        self.label_var = tk.StringVar(value=f"{default_name}{index+1}")
        self.label = ttk.Label(self, textvariable=self.label_var, cursor="hand2")
        self.label.pack(side=tk.LEFT)
        self.label.bind("<Button-1>", lambda e: self.start_editing())

        self.entry_var = tk.StringVar()
        self.entry = ttk.Entry(self, textvariable=self.entry_var, width=8)
        self.entry.bind("<Return>", self.finish_editing)
        self.entry.bind("<FocusOut>", self.finish_editing)

    def toggle_visibility(self):
        if self.on_visibility_callback:
            self.on_visibility_callback(self.index, self.visible_var.get())

    def change_color(self):
        new_color = colorchooser.askcolor(initialcolor=self.color, title="选择线条颜色")
        if new_color:
            self.color = new_color[1]
            self.color_btn.config(bg=self.color)
            if self.on_rename_callback:
                self.on_rename_callback(self.index, new_color=self.color)

    def start_editing(self):
        self.label.pack_forget()
        self.entry_var.set(self.label_var.get())
        self.entry.pack(side=tk.LEFT)
        self.entry.focus_set()
        self.entry.select_range(0, tk.END)

    def finish_editing(self, event=None):
        new_name = self.entry_var.get().strip()
        if not new_name:
            new_name = f"CH{self.index+1}"
        self.label_var.set(new_name)
        self.entry.pack_forget()
        self.label.pack(side=tk.LEFT)
        if self.on_rename_callback:
            self.on_rename_callback(self.index, new_name=new_name)


class SerialTab(ttk.Frame):
    """单个串口标签页"""
    # ✅ 新增：文本框最大保留行数，防止GUI卡顿
    MAX_TEXT_LINES = 500

    def __init__(self, parent, app_instance):
        super().__init__(parent)
        self.app = app_instance
        self.is_connected = False
        self.serial_port = None
        self.read_thread = None
        self.data_queue = queue.Queue()
        self._after_id = None

        # ✅ 新增：独立原始数据缓冲区，保存时不依赖Text控件
        self.raw_data_buffer = []

        # 数据存储
        self.time_data = []
        self.channel_data = []
        self.channel_names = []
        self.channel_colors = []
        self.channel_visible = []
        self.max_points = 200

        self.lines = []
        self.fig = None
        self.ax = None
        self.canvas = None

        self.init_ui()
        self.start_update_loop()

    def init_ui(self):
        top_frame = ttk.LabelFrame(self, text="串口设置")
        top_frame.pack(fill=tk.X, padx=5, pady=5)

        ttk.Label(top_frame, text="端口:").pack(side=tk.LEFT, padx=5)
        self.port_combo = ttk.Combobox(top_frame, width=10, state="readonly")
        self.port_combo.pack(side=tk.LEFT)
        self.refresh_ports()
        ttk.Button(top_frame, text="刷新", command=self.refresh_ports).pack(side=tk.LEFT, padx=5)

        ttk.Label(top_frame, text="波特率:").pack(side=tk.LEFT, padx=5)
        self.baud_combo = ttk.Combobox(top_frame, values=["9600", "19200", "38400", "57600", "115200"], width=8, state="readonly")
        self.baud_combo.set("115200")
        self.baud_combo.pack(side=tk.LEFT)

        self.connect_btn = ttk.Button(top_frame, text="打开串口", command=self.toggle_connection)
        self.connect_btn.pack(side=tk.LEFT, padx=10)

        self.status_label = ttk.Label(top_frame, text="●", foreground="gray")
        self.status_label.pack(side=tk.LEFT)

        channel_frame = ttk.LabelFrame(self, text="通道控制 (点击色块改色，点击文字改名，勾选显示/隐藏)")
        channel_frame.pack(fill=tk.X, padx=5, pady=5)
        self.channel_container = ttk.Frame(channel_frame)
        self.channel_container.pack(fill=tk.X, padx=5, pady=2)

        plot_settings_frame = ttk.Frame(self)
        plot_settings_frame.pack(fill=tk.X, padx=5, pady=2)

        ttk.Label(plot_settings_frame, text="图表标题:").pack(side=tk.LEFT)
        self.title_entry = ttk.Entry(plot_settings_frame, width=20)
        self.title_entry.insert(0, "实时曲线")
        self.title_entry.pack(side=tk.LEFT, padx=5)
        self.title_entry.bind("<FocusOut>", lambda e: self.update_plot_labels())

        ttk.Label(plot_settings_frame, text="X轴:").pack(side=tk.LEFT)
        self.xlabel_entry = ttk.Entry(plot_settings_frame, width=10)
        self.xlabel_entry.insert(0, "时间 (0.1秒)")
        self.xlabel_entry.pack(side=tk.LEFT, padx=5)
        self.xlabel_entry.bind("<FocusOut>", lambda e: self.update_plot_labels())

        ttk.Label(plot_settings_frame, text="Y轴:").pack(side=tk.LEFT)
        self.ylabel_entry = ttk.Entry(plot_settings_frame, width=10)
        self.ylabel_entry.insert(0, "荧光数值")
        self.ylabel_entry.pack(side=tk.LEFT, padx=5)
        self.ylabel_entry.bind("<FocusOut>", lambda e: self.update_plot_labels())

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=5, pady=2)
        ttk.Button(btn_frame, text="清除数据", command=self.clear_data).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="保存数据(TXT)", command=self.save_data_txt).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="截图保存(PNG)", command=self.save_plot_png).pack(side=tk.LEFT, padx=2)

        paned_window = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        paned_window.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        text_frame = ttk.Frame(paned_window)
        self.text_display = tk.Text(text_frame, wrap=tk.NONE, font=("Consolas", 12))
        scrollbar_y = ttk.Scrollbar(text_frame, orient=tk.VERTICAL, command=self.text_display.yview)
        scrollbar_x = ttk.Scrollbar(text_frame, orient=tk.HORIZONTAL, command=self.text_display.xview)
        self.text_display.configure(yscrollcommand=scrollbar_y.set, xscrollcommand=scrollbar_x.set)
        self.text_display.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)
        scrollbar_x.pack(side=tk.BOTTOM, fill=tk.X)
        paned_window.add(text_frame, weight=3)

        plot_frame = ttk.Frame(paned_window)
        paned_window.add(plot_frame, weight=7)

        self.fig, self.ax = plt.subplots(figsize=(5, 4), dpi=100)
        self.fig.subplots_adjust(left=0.1, right=0.95, top=0.9, bottom=0.15)
        self.canvas = FigureCanvasTkAgg(self.fig, master=plot_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        self.after(150, lambda: paned_window.sashpos(0, int(self.winfo_width() * 0.3)))

    def refresh_ports(self):
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.port_combo['values'] = ports
        if ports:
            self.port_combo.current(0)

    def toggle_connection(self):
        if self.is_connected:
            self.disconnect()
        else:
            self.connect()

    def connect(self):
        try:
            port = self.port_combo.get()
            baudrate = int(self.baud_combo.get())
            self.serial_port = serial.Serial(port, baudrate, timeout=0.1)
            self.is_connected = True
            self.connect_btn.config(text="关闭串口")
            self.status_label.config(foreground="lime")
            self.read_thread = threading.Thread(target=self.read_serial, daemon=True)
            self.read_thread.start()
        except Exception as e:
            messagebox.showerror("连接失败", str(e))

    def disconnect(self):
        self.is_connected = False
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
        self.connect_btn.config(text="打开串口")
        self.status_label.config(foreground="gray")

    def read_serial(self):
        while self.is_connected:
            try:
                if self.serial_port.in_waiting > 0:
                    line = self.serial_port.readline().decode('utf-8', errors='ignore').strip()
                    if line:
                        self.data_queue.put(line)
            except:
                break

    def process_data(self, raw_line):
        """解析数据并动态调整通道"""
        try:
            # ✅ 新增：写入独立缓冲区，供保存使用
            self.raw_data_buffer.append(raw_line)

            parts = raw_line.split(',')
            values = [float(x.strip()) for x in parts if x.strip()]
            if not values:
                return

            num_channels = len(values)
            current_channel_count = len(self.channel_data)

            if current_channel_count == 0 or current_channel_count != num_channels:
                self.init_dynamic_channels(num_channels)

            current_time = time.time() - self.start_time
            self.time_data.append(current_time)
            if len(self.time_data) > self.max_points:
                self.time_data.pop(0)

            for i in range(num_channels):
                if len(self.channel_data[i]) >= self.max_points:
                    self.channel_data[i].pop(0)
                self.channel_data[i].append(values[i])

            self.text_display.insert(tk.END, raw_line + "\n")
            # ✅ 新增：文本框超限自动清理旧内容，防止GUI内存膨胀
            line_count = int(self.text_display.index('end-1c').split('.')[0])
            if line_count > self.MAX_TEXT_LINES:
                self.text_display.delete("1.0", f"{line_count - self.MAX_TEXT_LINES}.0")
            self.text_display.see(tk.END)
        except ValueError:
            pass

    def init_dynamic_channels(self, count):
        self.channel_data = [[] for _ in range(count)]
        self.channel_names = [f"CH{i+1}" for i in range(count)]
        self.channel_visible = [True] * count
        default_colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b', '#e377c2', '#7f7f7f']
        self.channel_colors = [default_colors[i % len(default_colors)] for i in range(count)]
        self.start_time = time.time()
        self.time_data = []

        for widget in self.channel_container.winfo_children():
            widget.destroy()

        self.lines = []
        for i in range(count):
            ecl = EditableChannelLabel(
                self.channel_container,
                index=i,
                default_name="CH",
                color=self.channel_colors[i],
                on_rename_callback=self.handle_channel_update,
                on_visibility_callback=self.handle_visibility_change
            )
            ecl.pack(side=tk.LEFT, padx=5)
            line, = self.ax.plot([], [], label=self.channel_names[i], color=self.channel_colors[i])
            self.lines.append(line)

        self.update_plot_labels()

    def handle_visibility_change(self, index, is_visible):
        if index < len(self.lines):
            self.lines[index].set_visible(is_visible)
            self.update_plot_labels()
            # 【最小修改】切换可见性后立即触发Y轴重算
            self.update_plot()

    def handle_channel_update(self, index, new_name=None, new_color=None):
        if new_name is not None:
            self.channel_names[index] = new_name
            self.lines[index].set_label(new_name)
        if new_color is not None:
            self.channel_colors[index] = new_color
            self.lines[index].set_color(new_color)
        self.update_plot_labels()

    def update_plot_labels(self):
        self.ax.set_title(self.title_entry.get())
        self.ax.set_xlabel(self.xlabel_entry.get())
        self.ax.set_ylabel(self.ylabel_entry.get())
        self.ax.grid(True, linestyle='--', alpha=0.7)

        visible_lines = [line for line in self.lines if line.get_visible()]
        labels = [line.get_label() for line in visible_lines]
        self.ax.legend(visible_lines, labels, loc='best')
        self.canvas.draw_idle()

    def update_plot(self):
        if len(self.time_data) < 2:
            return

        for i, line in enumerate(self.lines):
            if i < len(self.channel_data) and self.channel_data[i]:
                line.set_data(self.time_data, self.channel_data[i])

        x_min, x_max = self.time_data[0], self.time_data[-1]
        if x_max <= x_min:
            x_max = x_min + 1.0
        self.ax.set_xlim(x_min, x_max)

        # === 【最小修改】Y轴优化部分开始 ===
        # 仅提取当前可见通道的数据用于Y轴计算
        visible_vals = []
        for i, line in enumerate(self.lines):
            if line.get_visible() and i < len(self.channel_data) and self.channel_data[i]:
                visible_vals.extend(self.channel_data[i])

        if visible_vals:
            min_val = min(visible_vals)
            max_val = max(visible_vals)
            padding = 1.0 if max_val == min_val else (max_val - min_val) * 0.1

            target_min = min_val - padding
            target_max = max_val + padding

            cur_min, cur_max = self.ax.get_ylim()
            cur_span = cur_max - cur_min
            target_span = target_max - target_min

            # 智能判断：数据超出视图 或 隐藏曲线后范围显著缩小(>20%)
            need_resize = (
                target_min < cur_min or
                target_max > cur_max or
                target_span < cur_span * 0.8
            )

            if need_resize:
                self.ax.set_ylim(target_min, target_max)
        # === 【最小修改】Y轴优化部分结束 ===

        self.canvas.draw_idle()

    def start_update_loop(self):
        def loop():
            if not self.winfo_exists():
                return
            while not self.data_queue.empty():
                try:
                    line = self.data_queue.get_nowait()
                    self.process_data(line)
                except queue.Empty:
                    break
            self.update_plot()
            self._after_id = self.after(50, loop)

        self._after_id = self.after(50, loop)
        self.bind("<Destroy>", lambda e: self.after_cancel(self._after_id) if self._after_id else None)

    def clear_data(self):
        self.time_data = []
        self.channel_data = [[] for _ in range(len(self.channel_data))]
        # ✅ 新增：同步清空缓冲区
        self.raw_data_buffer.clear()
        self.text_display.delete(1.0, tk.END)
        for line in self.lines:
            line.set_data([], [])
        self.ax.set_xlim(0, 1)
        self.ax.set_ylim(0, 1)
        self.canvas.draw_idle()

    def save_data_txt(self):
        """✅ 修复：从内存缓冲区保存，不再读取Text控件，彻底解决卡顿"""
        if not self.raw_data_buffer:
            messagebox.showwarning("提示", "没有数据可保存")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text files", "*.txt")])
        if path:
            try:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write('\n'.join(self.raw_data_buffer))
                messagebox.showinfo("成功", "原始数据已保存")
            except Exception as e:
                messagebox.showerror("保存失败", str(e))

    def save_plot_png(self):
        path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG Image", "*.png")])
        if path:
            try:
                self.fig.savefig(path, dpi=150, bbox_inches='tight')
                messagebox.showinfo("成功", "图片已保存")
            except Exception as e:
                messagebox.showerror("保存失败", str(e))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("多通道串口绘图工具 (动态通道+原位编辑版)")
        self.geometry("1200x700")

        style = ttk.Style()
        style.configure("TLabel", font=("Microsoft YaHei", 12))
        style.configure("TButton", font=("Microsoft YaHei", 12))
        style.configure("TCombobox", font=("Microsoft YaHei", 12))
        style.configure("TLabelframe.Label", font=("Microsoft YaHei", 12))
        style.configure("TCheckbutton", font=("Microsoft YaHei", 12))
        style.configure("TEntry", font=("Microsoft YaHei", 12))
        style.configure("TNotebook.Tab", font=("Microsoft YaHei", 15))

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True)

        self.tabs = []
        self.add_tab()

        bottom_frame = ttk.Frame(self)
        bottom_frame.pack(fill="x", side="bottom")
        ttk.Button(bottom_frame, text="+ 新建串口标签", command=self.add_tab).pack(side="left", padx=5, pady=5)
        ttk.Button(bottom_frame, text="关闭当前标签", command=self.close_tab).pack(side="left", padx=5, pady=5)

    def add_tab(self):
        tab = SerialTab(self.notebook, self)
        self.notebook.add(tab, text=f"串口 {len(self.tabs)+1}")
        self.tabs.append(tab)
        tab.refresh_ports()
        self.notebook.select(tab)

    def close_tab(self):
        if len(self.tabs) > 1:
            current_tab = self.tabs.pop(self.notebook.index("current"))
            if current_tab.is_connected:
                current_tab.toggle_connection()
            self.notebook.forget("current")
            for i, t in enumerate(self.tabs):
                self.notebook.tab(i, text=f"串口 {i+1}")
        else:
            messagebox.showwarning("提示", "至少保留一个标签页")


if __name__ == "__main__":
    app = App()
    app.mainloop()