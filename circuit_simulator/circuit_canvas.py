import tkinter as tk
import math
import traceback

from component_items import COMPONENT_DEFS, ComponentModel, WireModel, COMPONENT_ORDER, SPICE_PREFIX
from netlist_generator import NodeManager, NetlistGenerator

GRID = 20
TERMINAL_R = 5
GHOST_COLOR = "#8888cc"
SELECT_COLOR = "#2266dd"
SELECT_FILL = "#ddeeff"
HIT_TOLERANCE = 12


class CircuitCanvas(tk.Canvas):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, bg="#fafafa", highlightthickness=0, **kwargs)
        self._scale = 1.0
        self._offset_x = 0
        self._offset_y = 0

        self.components = {}
        self.wires = []
        self.next_comp_id = 1
        self.next_wire_id = 1
        self.node_manager = NodeManager()

        self._mode = "select"
        self._pending_type = None

        self._drag_comp_id = None
        self._drag_start_wx = None
        self._drag_start_wy = None
        self._drag_moved = False
        self._click_is_double = False

        self._wire_start_terminal = None
        self._wire_preview_line = None

        self._selected_comp = None
        self._selected_wire = None

        self._wire_segments = set()
        self._ghost_rotation = 0
        self._type_counters = {}
        self._type_used_nums = {}

        self._draw_grid()

        self.bind("<Button-1>", self._on_click)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Motion>", self._on_motion)
        self.bind("<MouseWheel>", self._on_scroll)
        self.bind("<Button-3>", self._on_right_click)
        self.bind("<B3-Motion>", self._on_right_drag)
        self.bind("<ButtonRelease-3>", self._on_right_release)
        self.bind("<Double-Button-1>", self._on_double_click)

        self._right_drag_start = None

    def _snap_number(self, v):
        return int(math.floor(v / GRID + 0.5)) * GRID

    def _to_canvas(self, wx, wy):
        return (wx * self._scale + self._offset_x,
                wy * self._scale + self._offset_y)

    def _to_world(self, cx, cy):
        return ((cx - self._offset_x) / self._scale,
                (cy - self._offset_y) / self._scale)

    def _snap(self, wx, wy):
        return (self._snap_number(wx), self._snap_number(wy))

    def _rotate_offset(self, dx, dy, rotation):
        times = (rotation % 360) // 90
        for _ in range(times):
            dx, dy = dy, -dx
        return dx, dy

    def _draw_grid(self):
        self.delete("grid")
        spacing = GRID * self._scale
        if spacing < 5:
            return

        vw = int(self.winfo_width()) if self.winfo_width() > 1 else 800
        vh = int(self.winfo_height()) if self.winfo_height() > 1 else 600
        margin = max(vw, vh) * 3

        lx = self._offset_x % spacing
        if lx > 0:
            lx -= spacing
        ly = self._offset_y % spacing
        if ly > 0:
            ly -= spacing

        x = lx
        while x < vw + margin:
            self.create_line(x, -margin, x, vh + margin,
                             fill="#e0e0e0", tags="grid")
            x += spacing

        y = ly
        while y < vh + margin:
            self.create_line(-margin, y, vw + margin, y,
                             fill="#e0e0e0", tags="grid")
            y += spacing

        self.tag_lower("grid")

    def set_mode(self, mode, comp_type=None):
        self._ghost_rotation = 0
        self._mode = mode
        self._pending_type = comp_type
        self._cancel_wire()
        self._clear_ghost()
        if self._selected_comp is not None or self._selected_wire is not None:
            self._selected_comp = None
            self._selected_wire = None
            self._redraw_all()
        if mode == "select":
            self.config(cursor="")
        elif mode == "wire":
            self.config(cursor="crosshair")
        elif mode == "place":
            self.config(cursor="tcross")

    def _on_click(self, event):
        self.focus_set()
        self._click_is_double = False

        if self._mode == "place" and self._pending_type:
            self._place_component(event.x, event.y)
            return

        if self._mode == "wire":
            self._handle_wire_click(event.x, event.y)
            return

        self._handle_select_click(event.x, event.y)

    def _on_double_click(self, event):
        self._click_is_double = True

        if self._selected_comp is None:
            self._handle_select_click(event.x, event.y)

        if self._selected_comp is not None:
            comp = self.components.get(self._selected_comp)
            if comp and comp.comp_type in ("switch_spst", "switch_spdt"):
                self._toggle_switch(comp)
            else:
                self.event_generate("<<EditParams>>")

    def _toggle_switch(self, comp):
        if comp.comp_type == "switch_spst":
            comp.params["state"] = 0 if comp.params.get("state", 0) else 1
        elif comp.comp_type == "switch_spdt":
            comp.params["state"] = 1 if comp.params.get("state", 0) == 0 else 0
        self._redraw_all()

    def _handle_select_click(self, cx, cy):
        wx, wy = self._to_world(cx, cy)

        tid = self._find_terminal(cx, cy)
        if tid is not None:
            self._clear_selection()
            self._select_component_by_terminal(tid)
            self._start_drag_from_terminal(tid)
            return

        hit_id = self._find_component_at_world(wx, wy)
        if hit_id is not None:
            self._clear_selection()
            self._select_component(hit_id)
            self._drag_comp_id = hit_id
            self._drag_moved = False
            comp = self.components[hit_id]
            self._drag_start_wx = comp.x
            self._drag_start_wy = comp.y
            return

        hit_wire = self._find_wire_at_canvas(cx, cy)
        if hit_wire is not None:
            self._clear_selection()
            self._select_wire(hit_wire)
            return

        self._clear_selection()
        self._drag_comp_id = None

    def _find_component_at_world(self, wx, wy):
        for comp_id, comp in self.components.items():
            info = COMPONENT_DEFS.get(comp.comp_type, {})
            hw = info.get("width", 80) / 2 + HIT_TOLERANCE
            hh = info.get("height", 80) / 2 + HIT_TOLERANCE
            if abs(wx - comp.x) <= hw and abs(wy - comp.y) <= hh:
                return comp_id
        return None

    def _find_wire_at_canvas(self, cx, cy):
        best_wire = None
        best_dist = HIT_TOLERANCE
        for wire in self.wires:
            tag = f"wire_{wire.wire_id}"
            for item in self.find_withtag(tag):
                coords = self.coords(item)
                if len(coords) >= 4:
                    d = self._point_to_segment_dist(cx, cy,
                                                     coords[0], coords[1],
                                                     coords[2], coords[3])
                    if d < best_dist:
                        best_dist = d
                        best_wire = wire.wire_id
        return best_wire

    def _point_to_segment_dist(self, px, py, x1, y1, x2, y2):
        dx = x2 - x1
        dy = y2 - y1
        if dx == 0 and dy == 0:
            return math.hypot(px - x1, py - y1)
        t = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
        proj_x = x1 + t * dx
        proj_y = y1 + t * dy
        return math.hypot(px - proj_x, py - proj_y)

    def _select_wire(self, wire_id):
        self._selected_wire = wire_id
        tag = f"wire_{wire_id}"
        for item in self.find_withtag(tag):
            self.itemconfig(item, fill="#dd3333", width=3)

    def _start_drag_from_terminal(self, tid):
        parts = tid.split("_")
        comp_id = int(parts[1])
        self._drag_comp_id = comp_id
        self._drag_moved = False
        comp = self.components[comp_id]
        self._drag_start_wx = comp.x
        self._drag_start_wy = comp.y

    def _handle_wire_click(self, cx, cy):
        tid = self._find_terminal(cx, cy, wire_start=self._wire_start_terminal)
        if tid is None:
            self._cancel_wire()
            return

        if self._wire_start_terminal is None:
            self._wire_start_terminal = tid
            wx, wy = self._get_terminal_world_pos(tid)
            cx1, cy1 = self._to_canvas(wx, wy)
            self._wire_preview_line = self.create_line(
                cx1, cy1, cx, cy, fill="#ff6600", width=2, tags="preview")
        elif tid != self._wire_start_terminal:
            pair = tuple(sorted([self._wire_start_terminal, tid]))
            for w in self.wires:
                wpair = tuple(sorted([w.start_terminal_id, w.end_terminal_id]))
                if wpair == pair:
                    self._cancel_wire()
                    return
            self._complete_wire(tid)
        else:
            self._cancel_wire()

    def _complete_wire(self, end_tid):
        if self._wire_preview_line:
            self.delete(self._wire_preview_line)
            self._wire_preview_line = None

        wire = WireModel(self.next_wire_id, self._wire_start_terminal, end_tid)
        self.next_wire_id += 1
        self.wires.append(wire)
        self._draw_wire(wire)
        self._wire_start_terminal = None

    def _cancel_wire(self):
        if self._wire_preview_line:
            self.delete(self._wire_preview_line)
            self._wire_preview_line = None
        self._wire_start_terminal = None

    def _on_drag(self, event):
        if self._drag_comp_id is not None:
            wx, wy = self._to_world(event.x, event.y)
            swx, swy = self._snap(wx, wy)

            if swx != self._drag_start_wx or swy != self._drag_start_wy:
                self._drag_moved = True
                comp = self.components[self._drag_comp_id]
                old_wx, old_wy = comp.x, comp.y
                comp.x = swx
                comp.y = swy

                old_cx, old_cy = self._to_canvas(old_wx, old_wy)
                new_cx, new_cy = self._to_canvas(swx, swy)
                dx = new_cx - old_cx
                dy = new_cy - old_cy

                tag = f"comp_{self._drag_comp_id}"
                self.move(tag, dx, dy)

                for wire in self.wires:
                    sid = wire.start_terminal_id
                    eid = wire.end_terminal_id
                    cid = self._drag_comp_id
                    if sid.startswith(f"term_{cid}_") or eid.startswith(f"term_{cid}_"):
                        self.delete(f"wire_{wire.wire_id}")
                        self._draw_wire(wire)
            return

        if self._wire_preview_line and self._wire_start_terminal:
            wx, wy = self._get_terminal_world_pos(self._wire_start_terminal)
            cx1, cy1 = self._to_canvas(wx, wy)
            self.coords(self._wire_preview_line, cx1, cy1, event.x, event.y)
            return

    def _on_release(self, event):
        if self._drag_comp_id is not None and not self._drag_moved and self._click_is_double:
            self._drag_comp_id = None
            return
        self._drag_comp_id = None
        self._drag_start_wx = None
        self._drag_start_wy = None
        self._drag_moved = False

    def _on_motion(self, event):
        if self._mode == "place" and self._pending_type:
            wx, wy = self._to_world(event.x, event.y)
            swx, swy = self._snap(wx, wy)
            self._update_ghost(swx, swy)
        else:
            self._clear_ghost()

    def _on_scroll(self, event):
        factor = 1.1 if event.delta > 0 else 0.9
        new_scale = self._scale * factor
        if 0.1 <= new_scale <= 10.0:
            self._scale = new_scale
            self._draw_grid()
            self._rebuild_wire_segments()
            self._redraw_all()

    def _on_right_click(self, event):
        if self._mode == "place" and self._pending_type:
            self._ghost_rotation = (self._ghost_rotation + 90) % 360
            wx, wy = self._to_world(event.x, event.y)
            swx, swy = self._snap(wx, wy)
            self._update_ghost(swx, swy)
            return
        if self._mode == "wire":
            self._cancel_wire()
            self._mode = "select"
            self.config(cursor="")
            return
        self._right_drag_start = (event.x, event.y)
        self.config(cursor="fleur")

    def _on_right_drag(self, event):
        if self._right_drag_start:
            dx = event.x - self._right_drag_start[0]
            dy = event.y - self._right_drag_start[1]
            self._offset_x += dx
            self._offset_y += dy
            self._right_drag_start = (event.x, event.y)
            self._draw_grid()
            self._rebuild_wire_segments()
            self._redraw_all()

    def _on_right_release(self, event):
        self._right_drag_start = None
        self.config(cursor="")

    def _update_ghost(self, wx, wy):
        self._clear_ghost()
        info = COMPONENT_DEFS.get(self._pending_type, {})
        if not info:
            return

        if self._pending_type == "node":
            if not self._is_near_wire(wx, wy):
                return

        ghost_style = {"fill": "", "outline": GHOST_COLOR, "width": 2,
                       "dash": (4, 3), "stipple": "gray50"}

        if self._pending_type == "ground" and self._is_near_wire(wx, wy):
            ghost_style["outline"] = "#22aa22"

        if self._pending_type == "resistor":
            self._draw_resistor_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "capacitor":
            self._draw_capacitor_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "inductor":
            self._draw_inductor_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "vsource_dc":
            self._draw_dc_source_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "vsource_ac":
            self._draw_ac_source_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "ground":
            self._draw_ground_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "diode":
            self._draw_diode_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "mosfet_n":
            self._draw_mosfet_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "node":
            self._draw_node_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "switch_spst":
            self._draw_switch_spst_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation, 0)
        elif self._pending_type == "switch_spdt":
            self._draw_switch_spdt_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation, 0)
        elif self._pending_type == "isource_dc":
            self._draw_isource_dc_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "isource_ac":
            self._draw_isource_ac_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "opamp":
            self._draw_opamp_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "vcvs":
            self._draw_vcvs_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        elif self._pending_type == "vccs":
            self._draw_vccs_shape(wx, wy, ghost_style, "ghost", self._ghost_rotation)
        else:
            cx, cy = self._to_canvas(wx, wy)
            r = 20 * self._scale
            self.create_rectangle(cx - r, cy - r, cx + r, cy + r,
                                  outline=GHOST_COLOR, dash=(4, 3),
                                  tags="ghost")

        if self._pending_type != "node":
            for dx, dy, name in info.get("terminals", []):
                rdx, rdy = self._rotate_offset(dx, dy, self._ghost_rotation)
                tcx, tcy = self._to_canvas(wx + rdx, wy + rdy)
                r = TERMINAL_R
                self.create_oval(tcx - r, tcy - r, tcx + r, tcy + r,
                                 fill="", outline=GHOST_COLOR, dash=(2, 2),
                                 tags="ghost")

    def _clear_ghost(self):
        self.delete("ghost")

    def _place_component(self, cx, cy):
        wx, wy = self._to_world(cx, cy)
        wx, wy = self._snap(wx, wy)
        self._clear_ghost()

        if self._pending_type == "node":
            if not self._is_near_wire(wx, wy):
                self._pending_type = None
                self._mode = "select"
                self._ghost_rotation = 0
                self.config(cursor="")
                return

        prefix = SPICE_PREFIX.get(self._pending_type, "X")
        if prefix:
            used = self._type_used_nums.get(prefix, set())
            type_num = 1
            while type_num in used:
                type_num += 1
            used.add(type_num)
            self._type_used_nums[prefix] = used
        else:
            type_num = 0

        comp = ComponentModel(self._pending_type, self.next_comp_id, wx, wy, type_num)
        for _ in range(self._ghost_rotation // 90):
            comp.rotate_terminals()
        self.next_comp_id += 1
        self.components[comp.comp_id] = comp
        self._draw_component(comp)

        if self._pending_type == "node":
            nearest = self._find_nearest_wire(wx, wy)
            if nearest:
                self._split_wire_at_component(nearest, comp)
        elif self._pending_type == "ground":
            nearest = self._find_nearest_wire(wx, wy)
            if nearest:
                self._split_wire_at_component(nearest, comp)

        self._pending_type = None
        self._mode = "select"
        self._ghost_rotation = 0
        self.config(cursor="")

    def _find_terminal(self, cx, cy, wire_start=None):
        r = TERMINAL_R + 6
        items = self.find_overlapping(cx - r, cy - r, cx + r, cy + r)
        found = []
        for item in items:
            tags = self.gettags(item)
            for tag in tags:
                if tag.startswith("term_") and "ghost" not in tags:
                    found.append(tag)

        if found:
            if wire_start is None:
                return found[0]
            for tid in found:
                pair = tuple(sorted([wire_start, tid]))
                if not any(tuple(sorted([w.start_terminal_id, w.end_terminal_id])) == pair
                           for w in self.wires):
                    return tid
            return found[0]

        for comp_id, comp in self.components.items():
            if comp.comp_type not in ("node", "ground"):
                continue
            ncx, ncy = self._to_canvas(comp.x, comp.y)
            if abs(cx - ncx) <= TERMINAL_R + 10 and abs(cy - ncy) <= TERMINAL_R + 10:
                return self._find_available_comp_terminal(comp, wire_start)

        return None

    def _find_available_comp_terminal(self, comp, wire_start=None):
        for i in range(len(comp.terminal_defs)):
            tid = comp.get_terminal_id(i)
            if wire_start is not None:
                pair = tuple(sorted([wire_start, tid]))
                if not any(tuple(sorted([w.start_terminal_id, w.end_terminal_id])) == pair
                           for w in self.wires):
                    return tid
            else:
                return tid
        return comp.get_terminal_id(0)

    def _is_near_wire(self, wx, wy):
        return self._find_nearest_wire(wx, wy) is not None

    def _find_nearest_wire(self, wx, wy):
        best_wire = None
        best_dist = float('inf')
        for wire in self.wires:
            p1 = self._get_terminal_world_pos(wire.start_terminal_id)
            p2 = self._get_terminal_world_pos(wire.end_terminal_id)
            d = self._point_to_wire_world_dist(wx, wy, p1[0], p1[1], p2[0], p2[1])
            if d < best_dist:
                best_dist = d
                best_wire = wire
        if best_dist < GRID and best_wire is not None:
            return best_wire
        return None

    def _split_wire_at_component(self, wire, comp):
        self.delete(f"wire_{wire.wire_id}")
        self.wires.remove(wire)

        if comp.comp_type == "node":
            tid_a = comp.get_terminal_id(0)
            tid_b = comp.get_terminal_id(1)
        else:
            tid_a = comp.get_terminal_id(0)
            tid_b = comp.get_terminal_id(0)

        wire1 = WireModel(self.next_wire_id, wire.start_terminal_id, tid_a)
        self.next_wire_id += 1
        self.wires.append(wire1)
        self._draw_wire(wire1)

        if tid_a != tid_b:
            wire2 = WireModel(self.next_wire_id, tid_b, wire.end_terminal_id)
        else:
            wire2 = WireModel(self.next_wire_id, tid_a, wire.end_terminal_id)
        self.next_wire_id += 1
        self.wires.append(wire2)
        self._draw_wire(wire2)

    def _point_to_wire_world_dist(self, wx, wy, wx1, wy1, wx2, wy2):
        cx1, cy1 = self._to_canvas(wx1, wy1)
        cx2, cy2 = self._to_canvas(wx2, wy2)
        mid_cx = (cx1 + cx2) / 2
        mid_cy = (cy1 + cy2) / 2
        points = [(cx1, cy1), (mid_cx, cy1), (mid_cx, cy2), (cx2, cy2)]
        cx, cy = self._to_canvas(wx, wy)
        best = float('inf')
        for i in range(len(points) - 1):
            d = self._point_to_segment_dist(cx, cy,
                                             points[i][0], points[i][1],
                                             points[i + 1][0], points[i + 1][1])
            if d < best:
                best = d
        return best

    def _get_terminal_world_pos(self, tid):
        parts = tid.split("_")
        comp_id = int(parts[1])
        term_idx = int(parts[2])
        if comp_id in self.components:
            return self.components[comp_id].get_terminal_world_pos(term_idx)
        return (0, 0)

    def _select_component_by_terminal(self, tid):
        parts = tid.split("_")
        comp_id = int(parts[1])
        self._select_component(comp_id)

    def _select_component(self, comp_id):
        self._clear_selection()
        self._selected_comp = comp_id
        tag = f"comp_{comp_id}"
        for item in self.find_withtag(tag):
            tags = self.gettags(item)
            if "term" in tags or "grid" in tags or "label" in tags:
                continue
            itype = self.type(item)
            if itype == "oval":
                self.itemconfig(item, outline=SELECT_COLOR, fill=SELECT_FILL)
            elif itype == "polygon":
                self.itemconfig(item, outline=SELECT_COLOR, fill=SELECT_FILL)
            else:
                self.itemconfig(item, fill=SELECT_COLOR)

    def _clear_selection(self):
        self._selected_comp = None
        self._selected_wire = None
        self._redraw_all()

    def delete_selected(self):
        if self._selected_comp is not None:
            comp_id = self._selected_comp
            if comp_id in self.components:
                comp = self.components[comp_id]
                name = comp.params.get("name", "")
                prefix = SPICE_PREFIX.get(comp.comp_type, "")
                if name and prefix and name.startswith(prefix):
                    num_str = name[len(prefix):]
                    if num_str.isdigit():
                        num = int(num_str)
                        used = self._type_used_nums.get(prefix, set())
                        used.discard(num)
                        self._type_used_nums[prefix] = used
                for i in range(len(comp.terminal_defs)):
                    tid = comp.get_terminal_id(i)
                    self._remove_connected_wires(tid)
                del self.components[comp_id]
            self._selected_comp = None
            self._rebuild_wire_segments()
            self._redraw_all()
        elif self._selected_wire is not None:
            wire_id = self._selected_wire
            self.wires = [w for w in self.wires if w.wire_id != wire_id]
            self._selected_wire = None
            self._rebuild_wire_segments()
            self._redraw_all()

    def _remove_connected_wires(self, tid):
        self.wires = [w for w in self.wires
                      if w.start_terminal_id != tid and w.end_terminal_id != tid]

    def _redraw_all(self):
        self._wire_segments.clear()
        self.delete("_comp")
        self.delete("_wire")
        self.delete("_term")
        self.delete("ghost")

        for comp in self.components.values():
            self._draw_component(comp)

        for wire in self.wires:
            self._draw_wire(wire)

        if self._selected_comp is not None and self._selected_comp in self.components:
            self._select_component(self._selected_comp)

        if self._selected_wire is not None:
            tag = f"wire_{self._selected_wire}"
            if self.find_withtag(tag):
                for item in self.find_withtag(tag):
                    self.itemconfig(item, fill="#dd3333", width=3)

    def _draw_component(self, comp):
        tag = f"comp_{comp.comp_id}"
        comp_tag = f"_comp {tag}"
        wx, wy = comp.x, comp.y

        style = {"outline": "black", "width": 2, "fill": ""}

        if comp.comp_type == "resistor":
            self._draw_resistor_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "capacitor":
            self._draw_capacitor_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "inductor":
            self._draw_inductor_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "vsource_dc":
            self._draw_dc_source_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "vsource_ac":
            self._draw_ac_source_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "ground":
            self._draw_ground_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "diode":
            self._draw_diode_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "mosfet_n":
            self._draw_mosfet_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "node":
            self._draw_node_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "switch_spst":
            self._draw_switch_spst_shape(wx, wy, style, comp_tag, comp.rotation,
                                         comp.params.get("state", 0))
        elif comp.comp_type == "switch_spdt":
            self._draw_switch_spdt_shape(wx, wy, style, comp_tag, comp.rotation,
                                         comp.params.get("state", 0))
        elif comp.comp_type == "isource_dc":
            self._draw_isource_dc_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "isource_ac":
            self._draw_isource_ac_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "opamp":
            self._draw_opamp_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "vcvs":
            self._draw_vcvs_shape(wx, wy, style, comp_tag, comp.rotation)
        elif comp.comp_type == "vccs":
            self._draw_vccs_shape(wx, wy, style, comp_tag, comp.rotation)
        else:
            cx, cy = self._to_canvas(wx, wy)
            r = 20 * self._scale
            self.create_rectangle(cx - r, cy - r, cx + r, cy + r,
                                  outline="black", width=2, tags=comp_tag)

        cx, cy = self._to_canvas(wx, wy)
        if comp.comp_type != "node":
            self.create_text(cx, cy + 22 * self._scale,
                             text=comp.get_display_label(),
                             font=("Arial", 8, "bold"),
                             tags=comp_tag + " label")
            val = comp.get_value_text()
            if val:
                self.create_text(cx, cy - 22 * self._scale,
                                 text=val,
                                 font=("Arial", 7), fill="#444",
                                 tags=comp_tag + " label")

        if comp.comp_type != "node":
            for i, (dx, dy, name) in enumerate(comp.terminal_defs):
                tcx, tcy = self._to_canvas(wx + dx, wy + dy)
                r = TERMINAL_R
                tid_tag = f"term_{comp.comp_id}_{i}"
                self.create_oval(tcx - r, tcy - r, tcx + r, tcy + r,
                                 fill="#cccccc", outline="black",
                                 tags=comp_tag + f" _term {tid_tag}")

    def _draw_line_world(self, wx1, wy1, wx2, wy2, style, tag):
        cx1, cy1 = self._to_canvas(wx1, wy1)
        cx2, cy2 = self._to_canvas(wx2, wy2)
        self.create_line(cx1, cy1, cx2, cy2,
                         fill=style.get("outline", "black"),
                         width=style.get("width", 2),
                         tags=tag, dash=style.get("dash", ()))

    def _draw_resistor_shape(self, wx, wy, style, tag, rotation=0):
        pts = [(-60, 0), (-48, 0), (-42, -12), (-30, 12),
               (-18, -12), (-6, 12), (6, -12), (18, 12),
               (30, -12), (42, 12), (48, 0), (60, 0)]
        for i in range(len(pts) - 1):
            dx1, dy1 = self._rotate_offset(pts[i][0], pts[i][1], rotation)
            dx2, dy2 = self._rotate_offset(pts[i + 1][0], pts[i + 1][1], rotation)
            cx1, cy1 = self._to_canvas(wx + dx1, wy + dy1)
            cx2, cy2 = self._to_canvas(wx + dx2, wy + dy2)
            self.create_line(cx1, cy1, cx2, cy2,
                             fill=style.get("outline", "black"),
                             width=style.get("width", 2),
                             tags=tag, dash=style.get("dash", ()))

    def _draw_capacitor_shape(self, wx, wy, style, tag, rotation=0):
        segs = [(-40, 0, -8, 0), (-8, -18, -8, 18),
                (8, -18, 8, 18), (8, 0, 40, 0)]
        for x1, y1, x2, y2 in segs:
            dx1, dy1 = self._rotate_offset(x1, y1, rotation)
            dx2, dy2 = self._rotate_offset(x2, y2, rotation)
            self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)

    def _draw_inductor_shape(self, wx, wy, style, tag, rotation=0):
        dx1, dy1 = self._rotate_offset(-60, 0, rotation)
        dx2, dy2 = self._rotate_offset(-36, 0, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        r = 9
        arc_h = 11
        for i in range(4):
            cx_off = -36 + i * 18
            rdx, rdy = self._rotate_offset(cx_off, 0, rotation)
            if rotation % 180 == 0:
                cl, ct = self._to_canvas(wx + rdx - r, wy + rdy - arc_h)
                cr, cb = self._to_canvas(wx + rdx + r, wy + rdy + arc_h)
                start_angle = 0 if rotation == 0 else 180
            else:
                cl, ct = self._to_canvas(wx + rdx - arc_h, wy + rdy - r)
                cr, cb = self._to_canvas(wx + rdx + arc_h, wy + rdy + r)
                start_angle = 270 if rotation == 90 else 90
            self.create_arc(cl, ct, cr, cb, start=start_angle, extent=180,
                            style=tk.ARC,
                            outline=style.get("outline", "black"),
                            width=style.get("width", 2),
                            tags=tag, dash=style.get("dash", ()))
        dx1, dy1 = self._rotate_offset(36, 0, rotation)
        dx2, dy2 = self._rotate_offset(60, 0, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)

    def _draw_dc_source_shape(self, wx, wy, style, tag, rotation=0):
        r = 20
        cl, ct = self._to_canvas(wx - r, wy - r)
        cr, cb = self._to_canvas(wx + r, wy + r)
        self.create_oval(cl, ct, cr, cb,
                         outline=style.get("outline", "black"),
                         width=style.get("width", 2),
                         tags=tag, dash=style.get("dash", ()))
        dx1, dy1 = self._rotate_offset(0, -40, rotation)
        dx2, dy2 = self._rotate_offset(0, -r, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        dx1, dy1 = self._rotate_offset(0, r, rotation)
        dx2, dy2 = self._rotate_offset(0, 40, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        cx, cy = self._to_canvas(wx, wy)
        self.create_text(cx, cy, text="+",
                         font=("Arial", 12, "bold"), tags=tag)

    def _draw_ac_source_shape(self, wx, wy, style, tag, rotation=0):
        r = 20
        cl, ct = self._to_canvas(wx - r, wy - r)
        cr, cb = self._to_canvas(wx + r, wy + r)
        self.create_oval(cl, ct, cr, cb,
                         outline=style.get("outline", "black"),
                         width=style.get("width", 2),
                         tags=tag, dash=style.get("dash", ()))
        dx1, dy1 = self._rotate_offset(0, -40, rotation)
        dx2, dy2 = self._rotate_offset(0, -r, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        dx1, dy1 = self._rotate_offset(0, r, rotation)
        dx2, dy2 = self._rotate_offset(0, 40, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        spts = [(-10, 10), (-5, -10), (0, 10), (5, -10), (10, 10)]
        for i in range(len(spts) - 1):
            dx1, dy1 = self._rotate_offset(spts[i][0], spts[i][1], rotation)
            dx2, dy2 = self._rotate_offset(spts[i + 1][0], spts[i + 1][1], rotation)
            cx1, cy1 = self._to_canvas(wx + dx1, wy + dy1)
            cx2, cy2 = self._to_canvas(wx + dx2, wy + dy2)
            self.create_line(cx1, cy1, cx2, cy2,
                             fill=style.get("outline", "black"),
                             width=style.get("width", 1),
                             tags=tag, dash=style.get("dash", ()))

    def _draw_ground_shape(self, wx, wy, style, tag, rotation=0):
        dx1, dy1 = self._rotate_offset(0, 0, rotation)
        dx2, dy2 = self._rotate_offset(0, 10, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        for offset, half_w in [(10, 15), (16, 10), (22, 5)]:
            dx1, dy1 = self._rotate_offset(-half_w, offset, rotation)
            dx2, dy2 = self._rotate_offset(half_w, offset, rotation)
            cx1, cy1 = self._to_canvas(wx + dx1, wy + dy1)
            cx2, cy2 = self._to_canvas(wx + dx2, wy + dy2)
            self.create_line(cx1, cy1, cx2, cy2,
                             fill=style.get("outline", "black"),
                             width=style.get("width", 2),
                             tags=tag, dash=style.get("dash", ()))

    def _draw_diode_shape(self, wx, wy, style, tag, rotation=0):
        dx1, dy1 = self._rotate_offset(-40, 0, rotation)
        dx2, dy2 = self._rotate_offset(-10, 0, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        pts = [(-10, -15), (-10, 15), (10, 0)]
        rpts = [self._rotate_offset(p[0], p[1], rotation) for p in pts]
        cpts = [self._to_canvas(wx + p[0], wy + p[1]) for p in rpts]
        flat = [v for cp in cpts for v in cp]
        self.create_polygon(*flat,
                            outline=style.get("outline", "black"),
                            fill=style.get("fill", ""),
                            width=style.get("width", 2),
                            tags=tag, dash=style.get("dash", ()))
        dx1, dy1 = self._rotate_offset(10, -15, rotation)
        dx2, dy2 = self._rotate_offset(10, 15, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        dx1, dy1 = self._rotate_offset(10, 0, rotation)
        dx2, dy2 = self._rotate_offset(40, 0, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)

    def _draw_mosfet_shape(self, wx, wy, style, tag, rotation=0):
        segments = [
            (0, -40, 0, -15), (0, 15, 0, 40),
            (-40, 0, -12, 0), (-12, -12, -12, 12),
            (-5, -15, -5, 15), (5, -12, 5, 12),
            (-10, -15, 0, -15), (-10, 15, 0, 15),
        ]
        for x1, y1, x2, y2 in segments:
            dx1, dy1 = self._rotate_offset(x1, y1, rotation)
            dx2, dy2 = self._rotate_offset(x2, y2, rotation)
            self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)

    def _draw_node_shape(self, wx, wy, style, tag, rotation=0):
        cx, cy = self._to_canvas(wx, wy)
        r = 5
        fill_color = style.get("outline", "black")
        if style.get("fill"):
            fill_color = style["fill"]
        self.create_oval(cx - r, cy - r, cx + r, cy + r,
                         fill=fill_color, outline=style.get("outline", "black"),
                         width=style.get("width", 1), tags=tag,
                         dash=style.get("dash", ()))

    def _draw_switch_spst_shape(self, wx, wy, style, tag, rotation=0, state=0):
        dx1, dy1 = self._rotate_offset(-40, 0, rotation)
        dx2, dy2 = self._rotate_offset(-10, 0, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        cx1, cy1 = self._to_canvas(wx + dx2, wy + dy2)
        r = 4
        self.create_oval(cx1 - r, cy1 - r, cx1 + r, cy1 + r,
                         fill=style.get("outline", "black"), outline=style.get("outline", "black"),
                         width=style.get("width", 1), tags=tag, dash=style.get("dash", ()))
        dx3, dy3 = self._rotate_offset(10, 0, rotation)
        cx2, cy2 = self._to_canvas(wx + dx3, wy + dy3)
        self.create_oval(cx2 - r, cy2 - r, cx2 + r, cy2 + r,
                         fill=style.get("outline", "black"), outline=style.get("outline", "black"),
                         width=style.get("width", 1), tags=tag, dash=style.get("dash", ()))
        dx4, dy4 = self._rotate_offset(40, 0, rotation)
        self._draw_line_world(wx + dx3, wy + dy3, wx + dx4, wy + dy4, style, tag)
        if state:
            self._draw_line_world(wx + dx2, wy + dy2, wx + dx3, wy + dy3, style, tag)
        else:
            dx5, dy5 = self._rotate_offset(10, -18, rotation)
            self._draw_line_world(wx + dx2, wy + dy2, wx + dx5, wy + dy5, style, tag)

    def _draw_switch_spdt_shape(self, wx, wy, style, tag, rotation=0, state=0):
        dx1, dy1 = self._rotate_offset(-40, 0, rotation)
        dx2, dy2 = self._rotate_offset(-10, 0, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        cx1, cy1 = self._to_canvas(wx + dx2, wy + dy2)
        r = 4
        self.create_oval(cx1 - r, cy1 - r, cx1 + r, cy1 + r,
                         fill=style.get("outline", "black"), outline=style.get("outline", "black"),
                         width=style.get("width", 1), tags=tag, dash=style.get("dash", ()))
        for tdx, tdy in [(10, -20), (10, 20)]:
            dx3, dy3 = self._rotate_offset(tdx, tdy, rotation)
            cx2, cy2 = self._to_canvas(wx + dx3, wy + dy3)
            self.create_oval(cx2 - r, cy2 - r, cx2 + r, cy2 + r,
                             fill=style.get("outline", "black"), outline=style.get("outline", "black"),
                             width=style.get("width", 1), tags=tag, dash=style.get("dash", ()))
        dx3a, dy3a = self._rotate_offset(10, -20, rotation)
        dx4a, dy4a = self._rotate_offset(40, -20, rotation)
        self._draw_line_world(wx + dx3a, wy + dy3a, wx + dx4a, wy + dy4a, style, tag)
        dx3b, dy3b = self._rotate_offset(10, 20, rotation)
        dx4b, dy4b = self._rotate_offset(40, 20, rotation)
        self._draw_line_world(wx + dx3b, wy + dy3b, wx + dx4b, wy + dy4b, style, tag)
        if state == 0:
            self._draw_line_world(wx + dx2, wy + dy2, wx + dx3a, wy + dy3a, style, tag)
        else:
            self._draw_line_world(wx + dx2, wy + dy2, wx + dx3b, wy + dy3b, style, tag)

    def _draw_isource_dc_shape(self, wx, wy, style, tag, rotation=0):
        r = 20
        cl, ct = self._to_canvas(wx - r, wy - r)
        cr, cb = self._to_canvas(wx + r, wy + r)
        self.create_oval(cl, ct, cr, cb,
                         outline=style.get("outline", "black"),
                         width=style.get("width", 2),
                         tags=tag, dash=style.get("dash", ()))
        dx1, dy1 = self._rotate_offset(0, -40, rotation)
        dx2, dy2 = self._rotate_offset(0, -r, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        dx1, dy1 = self._rotate_offset(0, r, rotation)
        dx2, dy2 = self._rotate_offset(0, 40, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        adx, ady = self._rotate_offset(0, -8, rotation)
        bdx, bdy = self._rotate_offset(0, 8, rotation)
        cx1, cy1 = self._to_canvas(wx + adx, wy + ady)
        cx2, cy2 = self._to_canvas(wx + bdx, wy + bdy)
        self.create_line(cx1, cy1, cx2, cy2,
                         fill=style.get("outline", "black"),
                         width=style.get("width", 2),
                         arrow=tk.LAST, arrowshape=(8, 10, 4),
                         tags=tag, dash=style.get("dash", ()))

    def _draw_isource_ac_shape(self, wx, wy, style, tag, rotation=0):
        r = 20
        cl, ct = self._to_canvas(wx - r, wy - r)
        cr, cb = self._to_canvas(wx + r, wy + r)
        self.create_oval(cl, ct, cr, cb,
                         outline=style.get("outline", "black"),
                         width=style.get("width", 2),
                         tags=tag, dash=style.get("dash", ()))
        dx1, dy1 = self._rotate_offset(0, -40, rotation)
        dx2, dy2 = self._rotate_offset(0, -r, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        dx1, dy1 = self._rotate_offset(0, r, rotation)
        dx2, dy2 = self._rotate_offset(0, 40, rotation)
        self._draw_line_world(wx + dx1, wy + dy1, wx + dx2, wy + dy2, style, tag)
        spts = [(-8, 6), (-4, -6), (0, 6), (4, -6), (8, 6)]
        for i in range(len(spts) - 1):
            dx1, dy1 = self._rotate_offset(spts[i][0], spts[i][1], rotation)
            dx2, dy2 = self._rotate_offset(spts[i + 1][0], spts[i + 1][1], rotation)
            cx1, cy1 = self._to_canvas(wx + dx1, wy + dy1)
            cx2, cy2 = self._to_canvas(wx + dx2, wy + dy2)
            self.create_line(cx1, cy1, cx2, cy2,
                             fill=style.get("outline", "black"),
                             width=style.get("width", 1),
                             tags=tag, dash=style.get("dash", ()))

    def _draw_opamp_shape(self, wx, wy, style, tag, rotation=0):
        pts = [(-20, -25), (20, 0), (-20, 25)]
        rpts = [self._rotate_offset(p[0], p[1], rotation) for p in pts]
        cpts = [self._to_canvas(wx + p[0], wy + p[1]) for p in rpts]
        flat = [v for cp in cpts for v in cp]
        self.create_polygon(*flat,
                            outline=style.get("outline", "black"),
                            fill=style.get("fill", ""),
                            width=style.get("width", 2),
                            tags=tag, dash=style.get("dash", ()))
        for label, idx in [("-", 0), ("+", 1)]:
            tdx, tdy = self._rotate_offset(-30, -20 if idx == 0 else 20, rotation)
            tcx, tcy = self._to_canvas(wx + tdx, wy + tdy)
            self.create_text(tcx, tcy, text=label,
                             font=("Arial", 10, "bold"),
                             fill=style.get("outline", "black"),
                             tags=tag)

    def _draw_vcvs_shape(self, wx, wy, style, tag, rotation=0):
        pts = [(-20, -25), (20, 0), (-20, 25)]
        rpts = [self._rotate_offset(p[0], p[1], rotation) for p in pts]
        cpts = [self._to_canvas(wx + p[0], wy + p[1]) for p in rpts]
        flat = [v for cp in cpts for v in cp]
        self.create_polygon(*flat,
                            outline=style.get("outline", "black"),
                            fill=style.get("fill", ""),
                            width=style.get("width", 2),
                            tags=tag, dash=style.get("dash", ()))
        for label, tdx, tdy in [("out+", -30, -20), ("out-", -30, 20),
                                  ("ctrl+", 30, -20), ("ctrl-", 30, 20)]:
            rdx, rdy = self._rotate_offset(tdx, tdy, rotation)
            tcx, tcy = self._to_canvas(wx + rdx, wy + rdy)
            self.create_text(tcx, tcy, text=label,
                             font=("Arial", 6),
                             fill=style.get("outline", "black"),
                             tags=tag)

    def _draw_vccs_shape(self, wx, wy, style, tag, rotation=0):
        pts = [(-20, -25), (20, 0), (-20, 25)]
        rpts = [self._rotate_offset(p[0], p[1], rotation) for p in pts]
        cpts = [self._to_canvas(wx + p[0], wy + p[1]) for p in rpts]
        flat = [v for cp in cpts for v in cp]
        self.create_polygon(*flat,
                            outline=style.get("outline", "black"),
                            fill=style.get("fill", ""),
                            width=style.get("width", 2),
                            tags=tag, dash=style.get("dash", ()))
        adx, ady = self._rotate_offset(0, -10, rotation)
        bdx, bdy = self._rotate_offset(0, 10, rotation)
        cx1, cy1 = self._to_canvas(wx + adx, wy + ady)
        cx2, cy2 = self._to_canvas(wx + bdx, wy + bdy)
        self.create_line(cx1, cy1, cx2, cy2,
                         fill=style.get("outline", "black"),
                         width=style.get("width", 1),
                         arrow=tk.LAST, arrowshape=(6, 8, 3),
                         tags=tag, dash=style.get("dash", ()))
        for label, tdx, tdy in [("out+", -30, -20), ("out-", -30, 20),
                                  ("ctrl+", 30, -20), ("ctrl-", 30, 20)]:
            rdx, rdy = self._rotate_offset(tdx, tdy, rotation)
            tcx, tcy = self._to_canvas(wx + rdx, wy + rdy)
            self.create_text(tcx, tcy, text=label,
                             font=("Arial", 6),
                             fill=style.get("outline", "black"),
                             tags=tag)

    def _get_comp_bbox(self, comp, margin=0):
        info = COMPONENT_DEFS.get(comp.comp_type, {})
        hw = info.get("width", 80) / 2 + margin
        hh = info.get("height", 80) / 2 + margin
        cx1, cy1 = self._to_canvas(comp.x - hw, comp.y - hh)
        cx2, cy2 = self._to_canvas(comp.x + hw, comp.y + hh)
        return (cx1, cy1, cx2, cy2)

    def _segment_hits_comp(self, x1, y1, x2, y2, exclude_ids):
        for comp_id, comp in self.components.items():
            if comp_id in exclude_ids:
                continue
            bx1, by1, bx2, by2 = self._get_comp_bbox(comp, margin=4)
            if x1 == x2:
                if x1 <= bx1 or x1 >= bx2:
                    continue
                if max(y1, y2) <= by1 or min(y1, y2) >= by2:
                    continue
                seg_top = min(y1, y2)
                seg_bot = max(y1, y2)
                if max(seg_top, by1) < min(seg_bot, by2):
                    return True
            elif y1 == y2:
                if y1 <= by1 or y1 >= by2:
                    continue
                if max(x1, x2) <= bx1 or min(x1, x2) >= bx2:
                    continue
                seg_left = min(x1, x2)
                seg_right = max(x1, x2)
                if max(seg_left, bx1) < min(seg_right, bx2):
                    return True
        return False

    def _route_score(self, segments, exclude_ids):
        score = 0
        for x1, y1, x2, y2 in segments:
            key = self._make_segment_key(x1, y1, x2, y2)
            if self._segments_overlap(key, self._wire_segments):
                score += 10
            if self._segment_hits_comp(x1, y1, x2, y2, exclude_ids):
                score += 100
            for wx1, wy1, wx2, wy2 in self._wire_segments:
                if self._segments_cross(x1, y1, x2, y2, wx1, wy1, wx2, wy2):
                    score += 50
        return score

    def _make_segment_key(self, cx1, cy1, cx2, cy2):
        if cx1 < cx2 or (cx1 == cx2 and cy1 < cy2):
            return (cx1, cy1, cx2, cy2)
        return (cx2, cy2, cx1, cy1)

    def _segments_overlap(self, key, existing):
        x1, y1, x2, y2 = key
        for ex1, ey1, ex2, ey2 in existing:
            if x1 == x2 and ex1 == ex2:
                if x1 != ex1:
                    continue
                if max(y1, y2) <= min(ey1, ey2) or max(ey1, ey2) <= min(y1, y2):
                    continue
                return True
            if y1 == y2 and ey1 == ey2:
                if y1 != ey1:
                    continue
                if max(x1, x2) <= min(ex1, ex2) or max(ex1, ex2) <= min(x1, x2):
                    continue
                return True
        return False

    def _segments_cross(self, x1, y1, x2, y2, ex1, ey1, ex2, ey2):
        if x1 == x2 and ey1 == ey2:
            if min(x1, x2) < ex1 < max(x1, x2) and min(ey1, ey2) < y1 < max(ey1, ey2):
                return True
        if y1 == y2 and ex1 == ex2:
            if min(y1, y2) < ey1 < max(y1, y2) and min(ex1, ex2) < x1 < max(ex1, ex2):
                return True
        return False

    def _draw_wire(self, wire):
        tag = f"_wire wire_{wire.wire_id}"
        p1 = self._get_terminal_world_pos(wire.start_terminal_id)
        p2 = self._get_terminal_world_pos(wire.end_terminal_id)
        c1 = self._to_canvas(p1[0], p1[1])
        c2 = self._to_canvas(p2[0], p2[1])

        sid_parts = wire.start_terminal_id.split("_")
        eid_parts = wire.end_terminal_id.split("_")
        exclude_ids = {int(sid_parts[1]), int(eid_parts[1])}

        route_h = [(c1[0], c1[1], c2[0], c1[1]),
                   (c2[0], c1[1], c2[0], c2[1])]
        route_v = [(c1[0], c1[1], c1[0], c2[1]),
                   (c1[0], c2[1], c2[0], c2[1])]

        score_h = self._route_score(route_h, exclude_ids)
        score_v = self._route_score(route_v, exclude_ids)

        if score_h == 0 or score_v == 0:
            route = route_h if score_h == 0 else route_v
        elif score_h <= score_v:
            route = route_h
        else:
            route = route_v

        for x1, y1, x2, y2 in route:
            self.create_line(x1, y1, x2, y2, fill="#287828", width=2, tags=tag)
            key = self._make_segment_key(x1, y1, x2, y2)
            self._wire_segments.add(key)

    def _rebuild_wire_segments(self):
        self._wire_segments.clear()
        for wire in self.wires:
            p1 = self._get_terminal_world_pos(wire.start_terminal_id)
            p2 = self._get_terminal_world_pos(wire.end_terminal_id)
            c1 = self._to_canvas(p1[0], p1[1])
            c2 = self._to_canvas(p2[0], p2[1])

            sid_parts = wire.start_terminal_id.split("_")
            eid_parts = wire.end_terminal_id.split("_")
            exclude_ids = {int(sid_parts[1]), int(eid_parts[1])}

            route_h = [(c1[0], c1[1], c2[0], c1[1]),
                       (c2[0], c1[1], c2[0], c2[1])]
            route_v = [(c1[0], c1[1], c1[0], c2[1]),
                       (c1[0], c2[1], c2[0], c2[1])]

            score_h = self._route_score(route_h, exclude_ids)
            score_v = self._route_score(route_v, exclude_ids)

            if score_h == 0 or score_v == 0:
                route = route_h if score_h == 0 else route_v
            elif score_h <= score_v:
                route = route_h
            else:
                route = route_v
            for x1, y1, x2, y2 in route:
                self._wire_segments.add(self._make_segment_key(x1, y1, x2, y2))

    def clear_circuit(self):
        self.components.clear()
        self.wires.clear()
        self._wire_segments.clear()
        self.next_comp_id = 1
        self.next_wire_id = 1
        self._clear_selection()
        self.delete("_comp")
        self.delete("_wire")
        self.delete("_term")
        self.delete("preview")
        self.delete("ghost")

    def generate_netlist(self, sim_type="op", **kwargs):
        try:
            self.node_manager.clear()

            for comp in self.components.values():
                if comp.comp_type == "ground":
                    for i in range(len(comp.terminal_defs)):
                        self.node_manager.set_ground(comp.get_terminal_id(i))

            for comp in self.components.values():
                for i in range(len(comp.terminal_defs)):
                    tid = comp.get_terminal_id(i)
                    if tid in self.node_manager.terminal_node_map:
                        continue
                    connected = [tid]
                    for wire in self.wires:
                        s, e = wire.get_connected_node_ids()
                        if s == tid:
                            connected.append(e)
                        if e == tid:
                            connected.append(s)
                    if comp.comp_type == "node":
                        for j in range(len(comp.terminal_defs)):
                            other_tid = comp.get_terminal_id(j)
                            if other_tid != tid:
                                connected.append(other_tid)
                    self.node_manager.assign_node(connected)

            for comp in self.components.values():
                comp.node_manager = self.node_manager

            generator = NetlistGenerator(self.components, self.wires, self.node_manager)

            if sim_type == "op":
                return generator.generate_op_netlist()
            elif sim_type == "tran":
                return generator.generate_transient_netlist(
                    kwargs.get("tstop", 0.001), kwargs.get("tstep", 1e-6))
            elif sim_type == "dc":
                return generator.generate_dc_sweep_netlist(
                    kwargs.get("sweep_source", "V1"),
                    kwargs.get("start", 0), kwargs.get("stop", 10),
                    kwargs.get("step", 0.1))
            elif sim_type == "ac":
                return generator.generate_ac_netlist()
            else:
                return generator.generate_op_netlist()
        except Exception as e:
            raise RuntimeError(
                f"Netlist error ({type(e).__name__}): {e}\n\n"
                f"Components: {list(self.components.keys())}\n"
                f"Wires: {len(self.wires)}\n"
                f"Traceback:\n{traceback.format_exc()[-800:]}"
            )

    def has_ground(self):
        for comp in self.components.values():
            if comp.comp_type == "ground":
                return True
        return False

    def has_components(self):
        return len(self.components) > 0