import subprocess
import os
import tempfile
import re


class SpiceEngine:
    def __init__(self, ngspice_path=None):
        if ngspice_path:
            self.ngspice_path = ngspice_path
        else:
            self.ngspice_path = self._find_ngspice()

    def _find_ngspice(self):
        search_paths = [
            "ngspice",
            r"C:\Spice64\Spice64\bin\ngspice.exe",
            r"C:\Spice64\bin\ngspice.exe",
            r"C:\Program Files\ngspice\bin\ngspice.exe",
            r"C:\Program Files (x86)\ngspice\bin\ngspice.exe",
        ]
        for path in search_paths:
            if path == "ngspice":
                try:
                    result = subprocess.run(["ngspice", "--version"],
                                            capture_output=True, timeout=5)
                    return "ngspice"
                except (FileNotFoundError, subprocess.TimeoutExpired):
                    continue
            elif os.path.isfile(path):
                return path
        return "ngspice"

    def run_simulation(self, netlist):
        work_dir = tempfile.mkdtemp()
        netlist_file = os.path.join(work_dir, "circuit.cir")
        raw_path = os.path.join(work_dir, "circuit_output.raw")

        with open(netlist_file, 'w', encoding='utf-8', newline='\n') as f:
            f.write(netlist)

        try:
            cmd = [self.ngspice_path, "-b", netlist_file]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                                    cwd=work_dir)

            raw_data = None
            if os.path.exists(raw_path):
                raw_data = self._parse_raw(raw_path)

            return SpiceResult(result.returncode == 0, result.stdout, result.stderr, raw_data)
        except FileNotFoundError:
            return SpiceResult(False, "", "ngspice not found. Please install ngspice and add to PATH.", None)
        except subprocess.TimeoutExpired:
            return SpiceResult(False, "", "Simulation timed out.", None)
        finally:
            import shutil
            try:
                shutil.rmtree(work_dir)
            except Exception:
                pass

    def _parse_raw(self, raw_path):
        try:
            with open(raw_path, 'r') as f:
                content = f.read()
        except Exception:
            return None

        data = {"title": "", "variables": [], "values": {}}
        lines = content.split('\n')
        i = 0
        while i < len(lines):
            line = lines[i].strip()

            if line.startswith("Title:"):
                data["title"] = line[len("Title:"):].strip()
            elif line.startswith("No. Variables:"):
                data["no_variables"] = int(line.split(':')[1].strip())
            elif line.startswith("No. Points:"):
                data["no_points"] = int(line.split(':')[1].strip())
            elif line.startswith("Variables:"):
                i += 1
                for j in range(data.get("no_variables", 0)):
                    if i >= len(lines):
                        break
                    var_line = lines[i].strip()
                    parts = var_line.split()
                    if len(parts) >= 3:
                        var_info = {"index": int(parts[0]), "name": parts[1], "type": parts[2]}
                        data["variables"].append(var_info)
                        data["values"][var_info["name"]] = []
                    i += 1
                continue
            elif line.startswith("Values:"):
                break
            i += 1

        n_vars = data.get("no_variables", 0)
        if n_vars == 0 or not data["variables"]:
            return data

        if "Values:" in content:
            values_section = content.split("Values:", 1)[1]
            value_lines = values_section.strip().split('\n')

            point_values = []
            current_point = []

            for vline in value_lines:
                stripped = vline.strip()
                if not stripped:
                    continue
                parts = stripped.split()
                try:
                    floats = [float(x) for x in parts]
                except ValueError:
                    continue

                if len(current_point) == 0:
                    current_point.extend(floats[1:])
                else:
                    current_point.extend(floats)

                if len(current_point) >= n_vars:
                    point_values.append(current_point[:n_vars])
                    current_point = []

            for pt in point_values:
                for j in range(min(n_vars, len(pt))):
                    if j < len(data["variables"]):
                        data["values"][data["variables"][j]["name"]].append(pt[j])

        return data


class SpiceResult:
    def __init__(self, success, stdout, stderr, raw_data):
        self.success = success
        self.stdout = stdout
        self.stderr = stderr
        self.raw_data = raw_data

    def get_voltage(self, node, reference="time"):
        if self.raw_data is None:
            return None, None
        time = self.raw_data["values"].get(reference, None)
        vname = f"v({node})"
        if vname in self.raw_data["values"]:
            return time, self.raw_data["values"][vname]
        for key in self.raw_data["values"]:
            if key.lower() == node.lower():
                return time, self.raw_data["values"][key]
        return time, None

    def get_current(self, branch, reference="time"):
        if self.raw_data is None:
            return None, None
        time = self.raw_data["values"].get(reference, None)
        cname = f"i({branch})"
        if cname in self.raw_data["values"]:
            return time, self.raw_data["values"][cname]
        for key in self.raw_data["values"]:
            if key.startswith("i(v"):
                src_name = key[2:-1]
                if src_name == branch or branch in src_name:
                    return time, self.raw_data["values"][key]
        return time, None

    def get_all_voltages(self, reference="time"):
        if self.raw_data is None:
            return {}
        time = self.raw_data["values"].get(reference, None)
        voltages = {}
        for var in self.raw_data["variables"]:
            name = var["name"]
            if name.startswith("v(") and name != "v(time)":
                node = name[2:-1]
                vdata = self.raw_data["values"].get(name, None)
                voltages[node] = (time, vdata)
        return voltages

    def get_all_currents(self, reference="time"):
        if self.raw_data is None:
            return {}
        time = self.raw_data["values"].get(reference, None)
        currents = {}
        for var in self.raw_data["variables"]:
            name = var["name"]
            if name.startswith("i("):
                branch = name[2:-1]
                cdata = self.raw_data["values"].get(name, None)
                currents[branch] = (time, cdata)
        return currents

    def get_component_data(self, reference="time"):
        if self.raw_data is None:
            return {}, {}
        time = self.raw_data["values"].get(reference, None)
        comp_v = {}
        comp_i = {}
        for var in self.raw_data["variables"]:
            name = var["name"]
            vals = self.raw_data["values"].get(name, None)
            if name.startswith("v(") and "," in name:
                nodes = name[2:-1]
                comp_v[nodes] = (time, vals)
            elif name.startswith("i("):
                branch = name[2:-1]
                comp_i[branch] = (time, vals)
        return comp_v, comp_i

    def get_all_component_data(self, reference="time"):
        if self.raw_data is None:
            return {}, {}
        time = self.raw_data["values"].get(reference, None)
        comp_v = {}
        comp_i = {}
        for var in self.raw_data["variables"]:
            name = var["name"]
            vals = self.raw_data["values"].get(name, None)
            if name.startswith("v_"):
                cname = name[2:]
                comp_v[cname] = (time, vals)
            elif name.startswith("i_"):
                cname = name[2:]
                comp_i[cname] = (time, vals)
            elif name.startswith("i("):
                branch = name[2:-1]
                comp_i[branch] = (time, vals)
        return comp_v, comp_i