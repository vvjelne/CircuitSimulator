import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

from circuit_canvas import CircuitCanvas
from waveform_viewer import WaveformViewer
from monitor_panel import MonitorPanel
from spice_engine import SpiceEngine
from component_items import COMPONENT_DEFS, COMPONENT_ORDER


class SimConfigDialog(tk.Toplevel):
    def __init__(self, parent, components=None):
        super().__init__(parent)
        self.title("Simulation Configuration")
        self.resizable(False, False)
        self._result = None
        self._components = components or {}
        self._calc_defaults()
        self._setup_ui()

    def _calc_defaults(self):
        self._default_tstop = 0.001
        self._default_tstep = 1e-6
        self._has_ac = False
        freqs = []
        for comp in self._components.values():
            if comp.comp_type in ("vsource_ac", "isource_ac"):
                freq = comp.params.get("frequency", 1000)
                freqs.append(freq)
                self._has_ac = True
        if freqs:
            freq_min = min(freqs)
            freq_max = max(freqs)
            self._default_tstop = 5.0 / freq_min
            self._default_tstep = 1.0 / (100 * freq_max)
            if self._default_tstep < 1e-9:
                self._default_tstep = 1e-9

    def _setup_ui(self):
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="Type:").grid(row=0, column=0, sticky=tk.W, pady=2)
        self._sim_type = ttk.Combobox(frame, values=["Operating Point", "Transient", "DC Sweep", "AC"],
                                      state="readonly", width=25)
        if self._has_ac:
            self._sim_type.current(1)
        else:
            self._sim_type.current(0)
        self._sim_type.grid(row=0, column=1, sticky=tk.W, pady=2)
        self._sim_type.bind("<<ComboboxSelected>>", self._on_type_change)

        ttk.Label(frame, text="Stop Time (s):").grid(row=1, column=0, sticky=tk.W, pady=2)
        self._tstop = ttk.Entry(frame, width=27)
        self._tstop.insert(0, f"{self._default_tstop:.6g}")
        self._tstop.grid(row=1, column=1, sticky=tk.W, pady=2)

        ttk.Label(frame, text="Time Step (s):").grid(row=2, column=0, sticky=tk.W, pady=2)
        self._tstep = ttk.Entry(frame, width=27)
        self._tstep.insert(0, f"{self._default_tstep:.6g}")
        self._tstep.grid(row=2, column=1, sticky=tk.W, pady=2)

        ttk.Label(frame, text="Sweep Source:").grid(row=3, column=0, sticky=tk.W, pady=2)
        self._sweep_src = ttk.Entry(frame, width=27)
        self._sweep_src.insert(0, "V1")
        self._sweep_src.grid(row=3, column=1, sticky=tk.W, pady=2)

        ttk.Label(frame, text="Start:").grid(row=4, column=0, sticky=tk.W, pady=2)
        self._sweep_start = ttk.Entry(frame, width=27)
        self._sweep_start.insert(0, "0")
        self._sweep_start.grid(row=4, column=1, sticky=tk.W, pady=2)

        ttk.Label(frame, text="Stop:").grid(row=5, column=0, sticky=tk.W, pady=2)
        self._sweep_stop = ttk.Entry(frame, width=27)
        self._sweep_stop.insert(0, "10")
        self._sweep_stop.grid(row=5, column=1, sticky=tk.W, pady=2)

        ttk.Label(frame, text="Step:").grid(row=6, column=0, sticky=tk.W, pady=2)
        self._sweep_step = ttk.Entry(frame, width=27)
        self._sweep_step.insert(0, "0.1")
        self._sweep_step.grid(row=6, column=1, sticky=tk.W, pady=2)

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=7, column=0, columnspan=2, pady=(10, 0))
        ttk.Button(btn_frame, text="Run", command=self._on_run).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Cancel", command=self.destroy).pack(side=tk.LEFT, padx=5)

        self.transient = self  # make this modal-like

    def _on_type_change(self, event=None):
        pass

    def _on_run(self):
        self._result = self.get_config()
        self.destroy()

    def get_config(self):
        sim_map = {"Operating Point": "op", "Transient": "tran",
                   "DC Sweep": "dc", "AC": "ac"}
        config = {"sim_type": sim_map[self._sim_type.get()]}
        try:
            config["tstop"] = float(self._tstop.get())
            config["tstep"] = float(self._tstep.get())
        except ValueError:
            config["tstop"] = 0.001
            config["tstep"] = 1e-6
        config["sweep_source"] = self._sweep_src.get()
        try:
            config["start"] = float(self._sweep_start.get())
            config["stop"] = float(self._sweep_stop.get())
            config["step"] = float(self._sweep_step.get())
        except ValueError:
            config["start"] = 0
            config["stop"] = 10
            config["step"] = 0.1
        return config


class ParamDialog(tk.Toplevel):
    def __init__(self, parent, component):
        super().__init__(parent)
        self.title(f"Edit: {component.get_label()}")
        self.resizable(False, False)
        self._component = component
        self._result = None
        self._setup_ui()

    def _setup_ui(self):
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)

        self._entries = {}
        row = 0
        for key, label, default in self._component.get_param_fields():
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky=tk.W, pady=3)
            entry = ttk.Entry(frame, width=25)
            val = self._component.params.get(key, default)
            entry.insert(0, str(val))
            entry.grid(row=row, column=1, pady=3)
            self._entries[key] = entry
            row += 1

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=row, column=0, columnspan=2, pady=(10, 0))
        ttk.Button(btn_frame, text="OK", command=self._on_ok).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Cancel", command=self.destroy).pack(side=tk.LEFT, padx=5)

    def _on_ok(self):
        new_params = {}
        for key, label, default in self._component.get_param_fields():
            text = self._entries[key].get()
            if key == "name":
                new_params[key] = text.strip()
            elif key == "model":
                new_params[key] = text.strip()
            else:
                try:
                    val = float(text)
                    new_params[key] = val
                except ValueError:
                    messagebox.showwarning("Invalid Value", f"Invalid value for {label}")
                    return
        self._component.params.update(new_params)
        self._result = new_params
        self.destroy()


class MainWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Circuit Simulator")
        self.geometry("1200x750")

        self._engine = SpiceEngine()

        self._setup_menu()
        self._setup_ui()
        self._setup_status_bar()

        self.bind("<Escape>", lambda e: self._on_select_mode())
        self.bind_all("<Delete>", lambda e: self._on_delete())
        self.bind_all("<Return>", lambda e: self._on_edit_params())
        self.protocol("WM_DELETE_WINDOW", self.quit)

    def _setup_menu(self):
        menubar = tk.Menu(self)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="New", command=self._on_new, accelerator="Ctrl+N")
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.quit, accelerator="Ctrl+Q")
        menubar.add_cascade(label="File", menu=file_menu)

        edit_menu = tk.Menu(menubar, tearoff=0)
        edit_menu.add_command(label="Delete", command=self._on_delete, accelerator="Del")
        edit_menu.add_command(label="Properties...", command=self._on_edit_params, accelerator="Enter")
        menubar.add_cascade(label="Edit", menu=edit_menu)

        view_menu = tk.Menu(menubar, tearoff=0)
        view_menu.add_command(label="Zoom In", command=self._on_zoom_in)
        view_menu.add_command(label="Zoom Out", command=self._on_zoom_out)
        menubar.add_cascade(label="View", menu=view_menu)

        sim_menu = tk.Menu(menubar, tearoff=0)
        sim_menu.add_command(label="Run...", command=self._on_run_sim, accelerator="F5")
        menubar.add_cascade(label="Simulation", menu=sim_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="About", command=self._on_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.config(menu=menubar)

        self.bind_all("<Control-n>", lambda e: self._on_new())
        self.bind_all("<Control-q>", lambda e: self.quit())
        self.bind_all("<F5>", lambda e: self._on_run_sim())

    def _setup_ui(self):
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        left_frame = ttk.Frame(self, width=150)
        left_frame.grid(row=0, column=0, sticky="ns")
        left_frame.grid_propagate(False)

        ttk.Label(left_frame, text="Components", font=("Arial", 10, "bold")).pack(pady=5)

        self._mode_var = tk.StringVar(value="select")

        ttk.Button(left_frame, text="Select (Esc)",
                   command=self._on_select_mode).pack(fill=tk.X, padx=4, pady=2)
        ttk.Button(left_frame, text="Wire",
                   command=self._on_wire_mode).pack(fill=tk.X, padx=4, pady=2)

        for comp_type in COMPONENT_ORDER:
            if comp_type in COMPONENT_DEFS:
                name = COMPONENT_DEFS[comp_type]["name"]
                ttk.Button(left_frame, text=name,
                           command=lambda ct=comp_type: self._on_place_mode(ct)
                           ).pack(fill=tk.X, padx=4, pady=2)

        main_frame = ttk.Frame(self)
        main_frame.grid(row=0, column=1, sticky="nsew")
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(0, weight=3)
        main_frame.rowconfigure(1, weight=2)
        main_frame.rowconfigure(2, weight=1)

        self._canvas = CircuitCanvas(main_frame)
        self._canvas.grid(row=0, column=0, sticky="nsew")
        self._canvas.bind("<<EditParams>>", lambda e: self._on_edit_params())

        self._waveform = WaveformViewer(main_frame)
        self._waveform.grid(row=1, column=0, sticky="nsew")

        self._monitor = MonitorPanel(main_frame, self._waveform)
        self._monitor.grid(row=2, column=0, sticky="nsew")

    def _setup_status_bar(self):
        self._status_var = tk.StringVar(value="Select | Click to select, drag to move")
        status = ttk.Label(self, textvariable=self._status_var, relief=tk.SUNKEN,
                           anchor=tk.W, padding=(5, 2))
        status.grid(row=1, column=0, columnspan=2, sticky="ew")

    def _on_select_mode(self):
        self._canvas.set_mode("select")
        self._status_var.set("Select | Click to select, drag to move")

    def _on_wire_mode(self):
        self._canvas.set_mode("wire")
        self._status_var.set("Wire | Click a terminal to start wiring")

    def _on_place_mode(self, comp_type):
        self._canvas.set_mode("place", comp_type)
        name = COMPONENT_DEFS.get(comp_type, {}).get("name", comp_type)
        self._status_var.set(f"Place | Click to place {name}")

    def _on_new(self):
        if messagebox.askyesno("New Circuit", "Clear current circuit?"):
            self._canvas.clear_circuit()
            self._waveform.clear()
            self._monitor.clear()
            self._on_select_mode()

    def _on_delete(self):
        self._canvas.delete_selected()

    def _on_edit_params(self):
        comp_id = self._canvas._selected_comp
        if comp_id and comp_id in self._canvas.components:
            comp = self._canvas.components[comp_id]
            if comp.get_param_fields():
                dlg = ParamDialog(self, comp)
                self.wait_window(dlg)
                self._canvas._redraw_all()

    def _on_zoom_in(self):
        self._canvas._scale *= 1.15
        self._canvas._redraw_all()

    def _on_zoom_out(self):
        self._canvas._scale /= 1.15
        self._canvas._scale = max(0.1, self._canvas._scale)
        self._canvas._redraw_all()

    def _on_run_sim(self):
        if not self._canvas.has_components():
            messagebox.showwarning("No Components", "Please add components to the circuit first.")
            return

        dlg = SimConfigDialog(self, self._canvas.components)
        self.wait_window(dlg)
        config = dlg._result
        if config is None:
            return

        if not self._canvas.has_ground():
            messagebox.showwarning("No Ground",
                                   "No ground connection found. Please add a ground to the circuit.")
            return

        try:
            sim_type = config.pop("sim_type", "op")
            netlist = self._canvas.generate_netlist(sim_type, **config)
        except Exception as e:
            messagebox.showerror("Netlist Error", f"Failed to generate netlist:\n{str(e)}")
            return

        self._status_var.set("Running simulation...")
        self.update_idletasks()

        result = self._engine.run_simulation(netlist)
        if result.success:
            self._waveform.set_result(result)
            self._monitor.set_result(result)
            self._status_var.set("Simulation completed successfully")
        else:
            self._waveform.clear()
            error_msg = result.stderr or result.stdout or "Unknown error"
            messagebox.showwarning("Simulation Error",
                                   f"Simulation failed:\n{error_msg[:500]}")
            self._status_var.set("Simulation failed")

    def _on_about(self):
        messagebox.showinfo("About Circuit Simulator",
                            "Circuit Simulator v1.0\n\n"
                            "A circuit simulation tool for Circuit Electronics course.\n"
                            "Built with Python & ngspice.\n\n"
                            "UESTC 2026")