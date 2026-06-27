COMPONENT_DEFS = {
    "resistor": {
        "name": "Resistor",
        "default_name": "R",
        "params": {"resistance": 1000},
        "terminals": [(-60, 0, "1"), (60, 0, "2")],
        "width": 130, "height": 60,
    },
    "capacitor": {
        "name": "Capacitor",
        "default_name": "C",
        "params": {"capacitance": 1e-6},
        "terminals": [(-40, 0, "1"), (40, 0, "2")],
        "width": 90, "height": 60,
    },
    "inductor": {
        "name": "Inductor",
        "default_name": "L",
        "params": {"inductance": 1e-3},
        "terminals": [(-60, 0, "1"), (60, 0, "2")],
        "width": 130, "height": 60,
    },
    "vsource_dc": {
        "name": "DC Voltage",
        "default_name": "V",
        "params": {"voltage": 5},
        "terminals": [(0, -40, "+"), (0, 40, "-")],
        "width": 70, "height": 100,
    },
    "vsource_ac": {
        "name": "AC Voltage",
        "default_name": "V",
        "params": {"amplitude": 5, "frequency": 1000},
        "terminals": [(0, -40, "+"), (0, 40, "-")],
        "width": 70, "height": 100,
    },
    "ground": {
        "name": "Ground",
        "default_name": "",
        "params": {},
        "terminals": [(0, 0, "GND")],
        "width": 36, "height": 28,
    },
    "diode": {
        "name": "Diode",
        "default_name": "D",
        "params": {"model": "1N4148"},
        "terminals": [(-40, 0, "A"), (40, 0, "K")],
        "width": 90, "height": 60,
    },
    "switch_spst": {
        "name": "Switch",
        "default_name": "SW",
        "params": {"state": 0},
        "terminals": [(-40, 0, "1"), (40, 0, "2")],
        "width": 90, "height": 60,
    },
    "switch_spdt": {
        "name": "SPDT Switch",
        "default_name": "SW",
        "params": {"state": 0},
        "terminals": [(-40, 0, "COM"), (40, -20, "1"), (40, 20, "2")],
        "width": 100, "height": 80,
    },
    "mosfet_n": {
        "name": "N-MOSFET",
        "default_name": "M",
        "params": {"model": "NMOS"},
        "terminals": [(0, -40, "D"), (-40, 0, "G"), (0, 40, "S")],
        "width": 90, "height": 120,
    },
    "node": {
        "name": "Node",
        "default_name": "",
        "params": {},
        "terminals": [(0, 0, "L"), (0, 0, "R"), (0, 0, "T"), (0, 0, "B")],
        "width": 12, "height": 12,
    },
    "isource_dc": {
        "name": "DC Current",
        "default_name": "I",
        "params": {"current": 0.001},
        "terminals": [(0, -40, "+"), (0, 40, "-")],
        "width": 70, "height": 100,
    },
    "isource_ac": {
        "name": "AC Current",
        "default_name": "I",
        "params": {"amplitude": 0.001, "frequency": 1000},
        "terminals": [(0, -40, "+"), (0, 40, "-")],
        "width": 70, "height": 100,
    },
    "opamp": {
        "name": "Op-Amp",
        "default_name": "E",
        "params": {"gain": 100000},
        "terminals": [(-40, -20, "V-"), (-40, 20, "V+"), (40, 0, "Vout")],
        "width": 100, "height": 80,
    },
    "vcvs": {
        "name": "VCVS",
        "default_name": "E",
        "params": {"gain": 1.0},
        "terminals": [(-40, -20, "out+"), (-40, 20, "out-"), (40, -20, "ctrl+"), (40, 20, "ctrl-")],
        "width": 100, "height": 80,
    },
    "vccs": {
        "name": "VCCS",
        "default_name": "G",
        "params": {"gain": 1.0},
        "terminals": [(-40, -20, "out+"), (-40, 20, "out-"), (40, -20, "ctrl+"), (40, 20, "ctrl-")],
        "width": 100, "height": 80,
    },
}

COMPONENT_ORDER = ["vsource_dc", "vsource_ac", "isource_dc", "isource_ac",
                   "resistor", "capacitor", "inductor", "diode",
                   "switch_spst", "switch_spdt", "mosfet_n",
                   "opamp", "vcvs", "vccs", "node", "ground"]

SPICE_PREFIX = {
    "resistor": "R", "capacitor": "C", "inductor": "L",
    "vsource_dc": "V", "vsource_ac": "V",
    "isource_dc": "I", "isource_ac": "I",
    "ground": "", "diode": "D", "mosfet_n": "M",
    "switch_spst": "S", "switch_spdt": "S",
    "node": "", "opamp": "E", "vcvs": "E", "vccs": "G",
}

DISPLAY_TYPE = {
    "resistor": "Resistor", "capacitor": "Capacitor", "inductor": "Inductor",
    "vsource_dc": "DC Src", "vsource_ac": "AC Src",
    "isource_dc": "DC I-Src", "isource_ac": "AC I-Src",
    "ground": "GND", "diode": "Diode", "mosfet_n": "MOSFET",
    "switch_spst": "Switch", "switch_spdt": "SPDT",
    "node": "Node", "opamp": "OpAmp", "vcvs": "VCVS", "vccs": "VCCS",
}


class ComponentModel:
    def __init__(self, comp_type, comp_id, x, y, type_num=0):
        self.comp_type = comp_type
        self.comp_id = comp_id
        self.x = x
        self.y = y

        info = COMPONENT_DEFS.get(comp_type, {})
        self.params = dict(info.get("params", {}))
        self.terminal_defs = list(info.get("terminals", []))
        prefix = SPICE_PREFIX.get(comp_type, "X")
        if prefix and type_num > 0:
            self.params["name"] = f"{prefix}{type_num}"
        elif comp_type == "ground":
            self.params["name"] = "GND"
        else:
            self.params["name"] = ""

        self.node_manager = None
        self.rotation = 0

    def get_terminal_id(self, idx):
        return f"term_{self.comp_id}_{idx}"

    def get_terminal_world_pos(self, idx):
        if idx < len(self.terminal_defs):
            dx, dy, _ = self.terminal_defs[idx]
            return (self.x + dx, self.y + dy)
        return (self.x, self.y)

    def rotate_terminals(self):
        self.rotation = (self.rotation + 90) % 360
        new_terms = []
        for dx, dy, name in self.terminal_defs:
            new_terms.append((dy, -dx, name))
        self.terminal_defs = new_terms

    def to_spice(self):
        if self.comp_type == "ground":
            return ["* ground node 0"]

        n1 = self._get_node(0)
        n2 = self._get_node(1)

        if self.comp_type == "resistor":
            r = self.params.get("resistance", 1000)
            return [f"{self.params['name']} {n1} {n2} {r}"]
        elif self.comp_type == "capacitor":
            c = self.params.get("capacitance", 1e-6)
            return [f"{self.params['name']} {n1} {n2} {c}"]
        elif self.comp_type == "inductor":
            l = self.params.get("inductance", 1e-3)
            return [f"{self.params['name']} {n1} {n2} {l}"]
        elif self.comp_type == "vsource_dc":
            v = self.params.get("voltage", 5)
            return [f"{self.params['name']} {n1} {n2} dc {v}"]
        elif self.comp_type == "vsource_ac":
            amp = self.params.get("amplitude", 5)
            freq = self.params.get("frequency", 1000)
            return [f"{self.params['name']} {n1} {n2} dc 0 ac 1 sin(0 {amp} {freq})"]
        elif self.comp_type == "diode":
            model = self.params.get("model", "1N4148")
            return [
                f".model {model} D (IS=1e-14 RS=1.0 N=1.0)",
                f"{self.params['name']} {n1} {n2} {model}"
            ]
        elif self.comp_type == "switch_spst":
            state = self.params.get("state", 0)
            r = 0.001 if state else 1e9
            return [f"{self.params['name']} {n1} {n2} {r}"]
        elif self.comp_type == "switch_spdt":
            n_com = self._get_node(0)
            n1 = self._get_node(1)
            n2 = self._get_node(2)
            state = self.params.get("state", 0)
            name = self.params['name']
            if state == 0:
                return [
                    f"{name}_1 {n_com} {n1} 0.001",
                    f"{name}_2 {n_com} {n2} 1e9"
                ]
            else:
                return [
                    f"{name}_1 {n_com} {n1} 1e9",
                    f"{name}_2 {n_com} {n2} 0.001"
                ]
        elif self.comp_type == "mosfet_n":
            n3 = self._get_node(2)
            model = self.params.get("model", "NMOS")
            return [
                f".model {model} NMOS (VTO=1.0 KP=1e-4)",
                f"{self.params['name']} {n1} {n2} {n3} {n3} {model}"
            ]
        elif self.comp_type == "node":
            return ["* junction node"]
        elif self.comp_type == "isource_dc":
            i_val = self.params.get("current", 0.001)
            return [f"{self.params['name']} {n2} {n1} dc {i_val}"]
        elif self.comp_type == "isource_ac":
            amp = self.params.get("amplitude", 0.001)
            freq = self.params.get("frequency", 1000)
            return [f"{self.params['name']} {n2} {n1} dc 0 ac 1 sin(0 {amp} {freq})"]
        elif self.comp_type == "opamp":
            n_vp = self._get_node(1)
            n_vn = self._get_node(0)
            n_out = self._get_node(2)
            gain = self.params.get("gain", 100000)
            return [f"{self.params['name']} {n_out} 0 {n_vp} {n_vn} {gain}"]
        elif self.comp_type == "vcvs":
            n_op = self._get_node(0)
            n_on = self._get_node(1)
            n_cp = self._get_node(2)
            n_cn = self._get_node(3)
            gain = self.params.get("gain", 1.0)
            return [f"{self.params['name']} {n_op} {n_on} {n_cp} {n_cn} {gain}"]
        elif self.comp_type == "vccs":
            n_op = self._get_node(0)
            n_on = self._get_node(1)
            n_cp = self._get_node(2)
            n_cn = self._get_node(3)
            gain = self.params.get("gain", 1.0)
            return [f"{self.params['name']} {n_op} {n_on} {n_cp} {n_cn} {gain}"]
        return [f"* {self.params['name']}"]

    def _get_node(self, idx):
        if self.node_manager:
            tid = self.get_terminal_id(idx)
            return str(self.node_manager.get_node(tid))
        return str(idx + 1)

    def get_label(self):
        return self.params.get("name", "")

    def get_value_text(self):
        if self.comp_type == "resistor":
            return f"{self.params.get('resistance', 1000)}Ω"
        elif self.comp_type == "capacitor":
            return f"{self.params.get('capacitance', 1e-6)}F"
        elif self.comp_type == "inductor":
            return f"{self.params.get('inductance', 1e-3)}H"
        elif self.comp_type == "vsource_dc":
            return f"{self.params.get('voltage', 5)}V"
        elif self.comp_type == "vsource_ac":
            return f"{self.params.get('amplitude', 5)}V {self.params.get('frequency', 1000)}Hz"
        elif self.comp_type == "diode":
            return self.params.get("model", "1N4148")
        elif self.comp_type == "switch_spst":
            return "ON" if self.params.get("state", 0) else "OFF"
        elif self.comp_type == "switch_spdt":
            return "POS1" if self.params.get("state", 0) == 0 else "POS2"
        elif self.comp_type == "mosfet_n":
            return self.params.get("model", "NMOS")
        elif self.comp_type == "node":
            return ""
        elif self.comp_type == "isource_dc":
            return f"{self.params.get('current', 0.001)}A"
        elif self.comp_type == "isource_ac":
            return f"{self.params.get('amplitude', 0.001)}A {self.params.get('frequency', 1000)}Hz"
        elif self.comp_type == "opamp":
            return f"A={self.params.get('gain', 100000)}"
        elif self.comp_type == "vcvs":
            return f"k={self.params.get('gain', 1.0)}"
        elif self.comp_type == "vccs":
            return f"g={self.params.get('gain', 1.0)}"
        return ""

    def get_param_fields(self):
        fields = []
        prefix = SPICE_PREFIX.get(self.comp_type, "")
        if prefix:
            fields.append(("name", "Name", self.params.get("name", "")))
        if self.comp_type == "resistor":
            fields.append(("resistance", "Resistance (Ω)", 1000))
        elif self.comp_type == "capacitor":
            fields.append(("capacitance", "Capacitance (F)", 1e-6))
        elif self.comp_type == "inductor":
            fields.append(("inductance", "Inductance (H)", 1e-3))
        elif self.comp_type == "vsource_dc":
            fields.append(("voltage", "Voltage (V)", 5))
        elif self.comp_type == "vsource_ac":
            fields.append(("amplitude", "Amplitude (V)", 5))
            fields.append(("frequency", "Frequency (Hz)", 1000))
        elif self.comp_type == "diode":
            fields.append(("model", "Model Name", "1N4148"))
        elif self.comp_type == "switch_spst":
            fields.append(("state", "State (0=Off, 1=On)", 0))
        elif self.comp_type == "switch_spdt":
            fields.append(("state", "Position (0/1)", 0))
        elif self.comp_type == "mosfet_n":
            fields.append(("model", "Model Name", "NMOS"))
        elif self.comp_type == "isource_dc":
            fields.append(("current", "Current (A)", 0.001))
        elif self.comp_type == "isource_ac":
            fields.append(("amplitude", "Amplitude (A)", 0.001))
            fields.append(("frequency", "Frequency (Hz)", 1000))
        elif self.comp_type == "opamp":
            fields.append(("gain", "Gain", 100000))
        elif self.comp_type == "vcvs":
            fields.append(("gain", "Gain", 1.0))
        elif self.comp_type == "vccs":
            fields.append(("gain", "Gain", 1.0))
        return fields

    def get_display_label(self):
        dt = DISPLAY_TYPE.get(self.comp_type, "")
        name = self.params.get("name", "")
        if name and dt:
            return f"{name}({dt})"
        return name or dt


class WireModel:
    def __init__(self, wire_id, start_terminal_id, end_terminal_id):
        self.wire_id = wire_id
        self.start_terminal_id = start_terminal_id
        self.end_terminal_id = end_terminal_id

    def get_connected_node_ids(self):
        return self.start_terminal_id, self.end_terminal_id