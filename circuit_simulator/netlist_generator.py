class NodeManager:
    def __init__(self):
        self.next_node = 1
        self.terminal_node_map = {}

    def assign_node(self, terminal_ids):
        existing = set()
        for tid in terminal_ids:
            if tid in self.terminal_node_map:
                existing.add(self.terminal_node_map[tid])

        if len(existing) == 1:
            node = existing.pop()
        elif len(existing) > 1:
            target = existing.pop()
            for tid in terminal_ids:
                old = self.terminal_node_map.get(tid)
                if old and old != target:
                    for t, n in self.terminal_node_map.items():
                        if n == old:
                            self.terminal_node_map[t] = target
            node = target
        else:
            node = self.next_node
            self.next_node += 1

        for tid in terminal_ids:
            self.terminal_node_map[tid] = node
        return node

    def get_node(self, terminal_id):
        return self.terminal_node_map.get(terminal_id, 0)

    def set_ground(self, terminal_id):
        self.terminal_node_map[terminal_id] = 0
        return 0

    def clear(self):
        self.next_node = 1
        self.terminal_node_map.clear()


class NetlistGenerator:
    def __init__(self, components, wires, node_manager):
        self.components = components
        self.wires = wires
        self.node_manager = node_manager

    def _get_node_list(self):
        nodes = set()
        for comp in self.components.values():
            for i in range(len(comp.terminal_defs)):
                tid = comp.get_terminal_id(i)
                n = self.node_manager.get_node(tid)
                nodes.add(n)
        return sorted(nodes)

    def _generate_common(self):
        lines = ["* Circuit Simulation"]
        lines.append(".title Circuit Simulation")

        model_lines = set()
        comp_lines = []
        for comp in self.components.values():
            for sl in comp.to_spice():
                if sl.startswith(".model"):
                    model_lines.add(sl)
                elif sl.strip() and not sl.startswith("*"):
                    comp_lines.append(sl)

        for ml in sorted(model_lines):
            lines.append(ml)
        for cl in comp_lines:
            lines.append(cl)

        return lines

    def _get_measure_lines(self):
        lines = []
        for comp in self.components.values():
            if comp.comp_type in ("ground", "node"):
                continue
            name = comp.params.get("name", "")
            if not name:
                continue

            n1 = comp._get_node(0)
            n2 = comp._get_node(1) if len(comp.terminal_defs) > 1 else n1

            if n1 != n2:
                lines.append(f"let v_{name} = v({n1}) - v({n2})")
            else:
                lines.append(f"let v_{name} = v({n1})")

            if comp.comp_type in ("vsource_dc", "vsource_ac"):
                lines.append(f"let i_{name} = i({name})")
            elif comp.comp_type in ("isource_dc", "isource_ac"):
                lines.append(f"let i_{name} = i({name})")
            elif comp.comp_type in ("resistor", "capacitor", "inductor", "diode"):
                lines.append(f"let i_{name} = @{name}[i]")

        return lines

    def generate_op_netlist(self):
        lines = self._generate_common()
        measure_lines = self._get_measure_lines()
        lines.append(".control")
        lines.append("op")
        for ml in measure_lines:
            lines.append(ml)
        lines.append("write circuit_output.raw")
        lines.append("quit")
        lines.append(".endc")
        lines.append(".end")
        return "\n".join(lines)

    def generate_dc_sweep_netlist(self, sweep_source, start, stop, step):
        lines = self._generate_common()
        measure_lines = self._get_measure_lines()
        lines.append(".control")
        lines.append(f"dc {sweep_source} {start} {stop} {step}")
        for ml in measure_lines:
            lines.append(ml)
        lines.append("write circuit_output.raw")
        lines.append("quit")
        lines.append(".endc")
        lines.append(".end")
        return "\n".join(lines)

    def generate_transient_netlist(self, tstop, tstep=1e-6, tstart=0, uic=False):
        lines = self._generate_common()
        measure_lines = self._get_measure_lines()
        opt = " uic" if uic else ""
        lines.append(".control")
        lines.append(f"tran {tstep} {tstop} {tstart}{opt}")
        for ml in measure_lines:
            lines.append(ml)
        lines.append("write circuit_output.raw")
        lines.append("quit")
        lines.append(".endc")
        lines.append(".end")
        return "\n".join(lines)

    def generate_ac_netlist(self, npts=100, fstart=1, fstop=1e6, ac_type="dec"):
        lines = self._generate_common()
        measure_lines = self._get_measure_lines()
        lines.append(".control")
        lines.append(f"ac {ac_type} {npts} {fstart} {fstop}")
        for ml in measure_lines:
            lines.append(ml)
        lines.append("write circuit_output.raw")
        lines.append("quit")
        lines.append(".endc")
        lines.append(".end")
        return "\n".join(lines)
