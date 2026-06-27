import tkinter as tk


class WaveformViewer(tk.Frame):
    COLORS = ["#e6194b", "#3cb44b", "#ffe119", "#4363d8", "#f58231",
              "#911eb4", "#42d4f4", "#f032e6", "#bfef45", "#fabed4"]

    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self._result = None
        self._setup_ui()

    def _setup_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self._notebook = tk.Frame(self)
        self._notebook.grid(row=0, column=0, sticky="nsew")

        self._tabs = {}
        self._canvases = {}

        tab_names = ["Voltage", "Current"]
        for name in tab_names:
            frame = tk.Frame(self._notebook, bg="white")
            frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            canvas = tk.Canvas(frame, bg="white", highlightthickness=0)
            canvas.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
            self._tabs[name] = {"frame": frame, "canvas": canvas}
            self._canvases[name] = canvas

        self._status_label = tk.Label(self, text="Ready", fg="#666",
                                      font=("Arial", 9), anchor=tk.W)
        self._status_label.grid(row=1, column=0, sticky="ew", padx=5)

    def set_result(self, result):
        self._result = result
        if not result or not result.success:
            self._status_label.config(text="Simulation failed or no data.", fg="#c00")
            return

        for canvas in self._canvases.values():
            canvas.delete("all")

        if result.raw_data:
            n_pts = result.raw_data.get("no_points", 0)
            self._status_label.config(text=f"Simulation OK. {n_pts} data points. Select signals to plot.", fg="#080")
        else:
            self._status_label.config(text="Simulation OK (operating point). Select signals to plot.", fg="#080")

    def _plot(self, tab_name, data_dict, ylabel):
        canvas = self._canvases.get(tab_name)
        if not canvas:
            return
        canvas.delete("all")
        w = canvas.winfo_width() or 500
        h = canvas.winfo_height() or 200

        if w < 50:
            w = 500
        if h < 50:
            h = 200

        margin = {"left": 70, "right": 110, "top": 25, "bottom": 45}
        pw = w - margin["left"] - margin["right"]
        ph = h - margin["top"] - margin["bottom"]

        if not data_dict:
            canvas.create_text(w / 2, h / 2, text="No signal selected",
                               font=("Arial", 11), fill="#999")
            return

        x_vals = None
        traces = []
        for label, (time, vals) in data_dict.items():
            if vals is None or len(vals) == 0:
                continue
            if time is not None and len(time) > 0:
                x_vals = time
            traces.append((label, vals))

        if not traces:
            canvas.create_text(w / 2, h / 2, text="No signal selected",
                               font=("Arial", 11), fill="#999")
            return

        if x_vals is None or len(x_vals) == 0:
            x_vals = list(range(len(traces[0][1])))

        x_min, x_max = min(x_vals), max(x_vals)
        if x_max == x_min:
            x_max = x_min + 1

        all_y = []
        for _, vals in traces:
            all_y.extend(vals)
        if not all_y:
            return
        y_min, y_max = min(all_y), max(all_y)
        if y_max == y_min:
            y_max = y_min + 1

        def xf(v):
            return margin["left"] + pw * (v - x_min) / (x_max - x_min)

        def yf(v):
            return margin["top"] + ph * (1 - (v - y_min) / (y_max - y_min))

        canvas.create_line(margin["left"], margin["top"],
                           margin["left"], h - margin["bottom"],
                           fill="black", width=1)
        canvas.create_line(margin["left"], h - margin["bottom"],
                           w - margin["right"], h - margin["bottom"],
                           fill="black", width=1)

        ny = 5
        for i in range(ny + 1):
            vy = y_min + (y_max - y_min) * i / ny
            cy = yf(vy)
            canvas.create_line(margin["left"] - 3, cy, margin["left"], cy, fill="black")
            canvas.create_text(margin["left"] - 5, cy, text=f"{vy:.3g}",
                               anchor=tk.E, font=("Arial", 7), fill="#333")

        nx = 4
        for i in range(nx + 1):
            vx = x_min + (x_max - x_min) * i / nx
            cx = xf(vx)
            canvas.create_line(cx, h - margin["bottom"], cx, h - margin["bottom"] + 3,
                               fill="black")
            if abs(vx) < 1e-9 and vx == 0:
                txt = "0"
            elif abs(vx) >= 1:
                txt = f"{vx:.3g}"
            elif abs(vx) >= 1e-3:
                txt = f"{vx * 1e3:.3g}m"
            elif abs(vx) >= 1e-6:
                txt = f"{vx * 1e6:.3g}u"
            else:
                txt = f"{vx:.3e}"
            canvas.create_text(cx, h - margin["bottom"] + 14, text=txt,
                               anchor=tk.N, font=("Arial", 8), fill="#333")

        canvas.create_text(w / 2, 10, text=f"{tab_name} Waveforms",
                           font=("Arial", 10, "bold"), fill="#222")
        canvas.create_text(margin["left"] - 15, h / 2, text=ylabel,
                           font=("Arial", 9), fill="#444", angle=90)
        canvas.create_text(w / 2, h - 5, text="Time (s)",
                           font=("Arial", 9), fill="#444")

        for idx, (label, vals) in enumerate(traces):
            color = self.COLORS[idx % len(self.COLORS)]
            n = min(len(x_vals), len(vals))
            if n == 1:
                px = xf(x_vals[0])
                py = yf(vals[0])
                canvas.create_oval(px - 4, py - 4, px + 4, py + 4,
                                   fill=color, outline=color)
                label_y = margin["top"] + 14 * idx
                canvas.create_text(w - margin["right"] + 5, label_y,
                                   text=f"{label}={vals[0]:.4g}",
                                   anchor=tk.NW, font=("Consolas", 7), fill=color)
            elif n >= 2:
                pts = []
                for j in range(n):
                    pts.extend([xf(x_vals[j]), yf(vals[j])])
                canvas.create_line(*pts, fill=color, width=1.5)
                label_y = margin["top"] + 14 * idx
                last_val = vals[-1]
                canvas.create_text(w - margin["right"] + 5, label_y,
                                   text=f"{label}={last_val:.4g}",
                                   anchor=tk.NW, font=("Consolas", 7), fill=color)

    def plot_selected(self, result, selected):
        v_data = {}
        c_data = {}
        for label, (stype, key) in selected.items():
            if stype in ("voltage", "comp_voltage"):
                vals = result.raw_data["values"].get(key, None) if result.raw_data else None
                time = result.raw_data["values"].get("time", None) if result.raw_data else None
                if vals:
                    v_data[label] = (time, vals)
            elif stype == "current":
                vals = result.raw_data["values"].get(key, None) if result.raw_data else None
                time = result.raw_data["values"].get("time", None) if result.raw_data else None
                if vals:
                    c_data[label] = (time, vals)

        self._plot("Voltage", v_data, "Voltage (V)")
        self._plot("Current", c_data, "Current (A)")

        if not selected:
            self._status_label.config(text="No signals selected. Check signals to plot.", fg="#666")
        else:
            n = len(selected)
            self._status_label.config(text=f"Plotting {n} signal(s).", fg="#080")

    def clear(self):
        self._result = None
        for canvas in self._canvases.values():
            canvas.delete("all")
        self._status_label.config(text="Ready", fg="#666")
