import tkinter as tk
from tkinter import ttk


class MonitorPanel(tk.Frame):
    def __init__(self, parent, waveform_viewer, **kwargs):
        super().__init__(parent, **kwargs)
        self._waveform = waveform_viewer
        self._result = None
        self._signal_vars = {}
        self._data_labels = {}
        self._setup_ui()

    def _setup_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=1)

        header = tk.Frame(self, bg="#e8e8e8", height=26)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_propagate(False)
        tk.Label(header, text="Monitor / Probe", font=("Arial", 9, "bold"),
                 bg="#e8e8e8").pack(side=tk.LEFT, padx=6)
        tk.Button(header, text="Select All", font=("Arial", 8),
                  command=self._select_all).pack(side=tk.RIGHT, padx=3, pady=1)
        tk.Button(header, text="Deselect All", font=("Arial", 8),
                  command=self._deselect_all).pack(side=tk.RIGHT, padx=3, pady=1)

        self._list_frame = tk.Frame(self)
        self._list_frame.grid(row=1, column=0, sticky="nsew")
        self._list_frame.columnconfigure(0, weight=1)
        self._list_frame.rowconfigure(0, weight=1)

        vsb = ttk.Scrollbar(self._list_frame, orient=tk.VERTICAL)
        vsb.grid(row=0, column=1, sticky="ns")

        self._canvas_list = tk.Canvas(self._list_frame, highlightthickness=0,
                                      yscrollcommand=vsb.set)
        self._canvas_list.grid(row=0, column=0, sticky="nsew")
        vsb.config(command=self._canvas_list.yview)

        self._inner = tk.Frame(self._canvas_list)
        self._canvas_list.create_window((0, 0), window=self._inner, anchor=tk.NW,
                                        tags="inner")
        self._inner.bind("<Configure>",
                         lambda e: self._canvas_list.configure(
                             scrollregion=self._canvas_list.bbox("all")))

    def _fmt_val(self, vals):
        if not vals or len(vals) == 0:
            return "---"
        if len(vals) == 1:
            v = vals[0]
            if abs(v) >= 1e6:
                return f"{v:.3e}"
            if abs(v) >= 1:
                return f"{v:.4g}"
            if abs(v) >= 1e-3:
                return f"{v * 1e3:.4g}m"
            if abs(v) >= 1e-6:
                return f"{v * 1e6:.4g}u"
            return f"{v:.3e}"
        return f"{len(vals)} pts"

    def set_result(self, result):
        self._result = result
        self._clear_signals()
        if not result or not result.success or not result.raw_data:
            tk.Label(self._inner, text="No simulation data",
                     fg="#999", font=("Arial", 9)).pack(anchor=tk.W, padx=6)
            return

        voltages = result.get_all_voltages()
        currents = result.get_all_currents()
        comp_v, comp_i = result.get_all_component_data()

        if voltages:
            tk.Label(self._inner, text="--- Node Voltages ---", fg="#3366cc",
                     font=("Arial", 8, "bold")).pack(anchor=tk.W, padx=6, pady=(4, 0))
            for node in sorted(voltages.keys()):
                t, vals = voltages[node]
                self._add_signal(f"V({node})", "voltage", f"v({node})", vals)

        if currents:
            tk.Label(self._inner, text="--- Source Currents ---", fg="#cc6633",
                     font=("Arial", 8, "bold")).pack(anchor=tk.W, padx=6, pady=(4, 0))
            for branch in sorted(currents.keys()):
                t, vals = currents[branch]
                self._add_signal(f"I({branch})", "current", f"i({branch})", vals)

        if comp_v or comp_i:
            tk.Label(self._inner, text="--- Component Data ---", fg="#226622",
                     font=("Arial", 8, "bold")).pack(anchor=tk.W, padx=6, pady=(4, 0))
            all_names = sorted(set(list(comp_v.keys()) + list(comp_i.keys())))
            for cname in all_names:
                v_vals = comp_v.get(cname, (None, []))[1] if cname in comp_v else []
                i_vals = comp_i.get(cname, (None, []))[1] if cname in comp_i else []

                v_text = self._fmt_val(v_vals) if v_vals else "---"
                i_text = self._fmt_val(i_vals) if i_vals else "---"

                frame = tk.Frame(self._inner)
                frame.pack(anchor=tk.W, padx=6, fill=tk.X)

                v_var = tk.BooleanVar(value=False)
                i_var = tk.BooleanVar(value=False)

                v_key = f"v_{cname}"
                i_key = f"i_{cname}"

                self._signal_vars[f"V({cname})"] = (v_var, "comp_voltage", v_key)
                self._signal_vars[f"I({cname})"] = (i_var, "current", i_key)

                tk.Label(frame, text=f"{cname}", font=("Consolas", 8, "bold"),
                         fg="#226622", width=8, anchor=tk.W).pack(side=tk.LEFT)

                cb_v = tk.Checkbutton(frame, text="V", variable=v_var,
                                      font=("Consolas", 7), command=self._on_signal_toggle)
                cb_v.pack(side=tk.LEFT)

                lbl_v = tk.Label(frame, text=v_text, font=("Consolas", 7),
                                 fg="#005500", width=10, anchor=tk.E)
                lbl_v.pack(side=tk.LEFT, padx=(0, 4))
                self._data_labels[f"V({cname})"] = lbl_v

                cb_i = tk.Checkbutton(frame, text="I", variable=i_var,
                                      font=("Consolas", 7), command=self._on_signal_toggle)
                cb_i.pack(side=tk.LEFT)

                lbl_i = tk.Label(frame, text=i_text, font=("Consolas", 7),
                                 fg="#550055", width=10, anchor=tk.E)
                lbl_i.pack(side=tk.LEFT, padx=(0, 2))
                self._data_labels[f"I({cname})"] = lbl_i

        if not voltages and not currents and not comp_v and not comp_i:
            tk.Label(self._inner, text="(No data available)",
                     fg="#999", font=("Arial", 9)).pack(anchor=tk.W, padx=6)

    def _add_signal(self, label, sig_type, key, vals):
        var = tk.BooleanVar(value=False)
        self._signal_vars[label] = (var, sig_type, key)

        frame = tk.Frame(self._inner)
        frame.pack(anchor=tk.W, padx=6, fill=tk.X)

        cb = tk.Checkbutton(frame, text=label, variable=var,
                            font=("Consolas", 8), anchor=tk.W,
                            command=self._on_signal_toggle)
        cb.pack(side=tk.LEFT)

        val_text = self._fmt_val(vals)
        data_lbl = tk.Label(frame, text=val_text, font=("Consolas", 8),
                            fg="#005500", width=14, anchor=tk.E)
        data_lbl.pack(side=tk.RIGHT, padx=(4, 2))

        self._data_labels[label] = data_lbl

    def _on_signal_toggle(self):
        self._update_plot()

    def _update_plot(self):
        if not self._result:
            return
        selected = {label: (stype, key)
                    for label, (var, stype, key) in self._signal_vars.items()
                    if var.get()}
        self._waveform.plot_selected(self._result, selected)

    def _clear_signals(self):
        for w in self._inner.winfo_children():
            w.destroy()
        self._signal_vars.clear()
        self._data_labels.clear()

    def _select_all(self):
        for var, _, _ in self._signal_vars.values():
            var.set(True)
        self._update_plot()

    def _deselect_all(self):
        for var, _, _ in self._signal_vars.values():
            var.set(False)
        self._update_plot()

    def clear(self):
        self._result = None
        self._clear_signals()
        tk.Label(self._inner, text="Ready \u2014 run simulation to see signals",
                 fg="#999", font=("Arial", 9)).pack(anchor=tk.W, padx=6)
