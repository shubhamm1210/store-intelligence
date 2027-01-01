"""Local Tk editor for the versioned camera configuration."""

import argparse
import json
from copy import deepcopy
from pathlib import Path

from geometry import polygon
from scene import REGION_TYPES, SceneConfiguration, reject_duplicate_fields


class SceneDraft:
    def __init__(self, data, frame_size):
        scene = SceneConfiguration.from_mapping(data)
        scene.check_source(scene.camera_id, *frame_size)
        self.data = deepcopy(data)

    def change(self, **fields):
        candidate = {**self.data, **fields}
        if candidate == self.data:
            return
        candidate["review"] = {"status": "proposed"}
        SceneConfiguration.from_mapping(candidate)
        self.data = candidate

    def save_region(self, previous_id, region_id, kind, vertices):
        region = {"id": region_id, "type": kind, "polygon": [list(p) for p in polygon(vertices)]}
        regions = self.data["regions"]
        if previous_id is None:
            self.change(regions=[*regions, region])
            return
        boundaries = [
            {**item, "region_id": region_id} if item["region_id"] == previous_id else item
            for item in self.data.get("entrance_boundaries", [])
        ]
        self.change(regions=[region if item["id"] == previous_id else item for item in regions],
                    entrance_boundaries=boundaries)

    def save_boundary(self, region_id, points, inward, tolerance):
        start, end, inside, outside = points
        boundaries = [gate for gate in self.data.get("entrance_boundaries", []) if gate["region_id"] != region_id]
        self.change(entrance_boundaries=[*boundaries, {
            "region_id": region_id, "start": list(start), "end": list(end), "inward": inward,
            "inside_reference": list(inside), "outside_reference": list(outside), "tolerance": tolerance,
        }])

    def remove_region(self, region_id):
        self.change(
            regions=[item for item in self.data["regions"] if item["id"] != region_id],
            entrance_boundaries=[item for item in self.data.get("entrance_boundaries", [])
                                 if item["region_id"] != region_id],
        )

    def remove_boundary(self, region_id):
        self.change(entrance_boundaries=[item for item in self.data.get("entrance_boundaries", [])
                                        if item["region_id"] != region_id])

    def approve(self, reviewer):
        if not any(region["type"] != "unknown" for region in self.data["regions"]):
            raise ValueError("Mark at least one verified semantic region before approval")
        candidate = {**self.data, "review": {"status": "approved", "reviewer": reviewer}}
        SceneConfiguration.from_mapping(candidate)
        self.data = candidate

    def as_json(self):
        SceneConfiguration.from_mapping(self.data)
        return json.dumps(self.data, indent=2, ensure_ascii=False) + "\n"

    def export(self, path):
        payload = self.as_json()
        with Path(path).open("x", encoding="utf-8") as output:
            output.write(payload)


class CalibrationWindow:
    def __init__(self, root, image, draft, output):
        import tkinter as tk
        from tkinter import filedialog, messagebox, simpledialog, ttk
        from PIL import Image, ImageTk

        self.tk, self.dialogs, self.messages, self.prompts = tk, filedialog, messagebox, simpledialog
        self.root, self.draft, self.output = root, draft, output
        self.mode = self.edit_id = self.drag_vertex = None
        self.points = []
        root.title(f"Local camera calibration - {draft.data['camera_id']}")
        ratio = min(1, max(360, root.winfo_screenwidth() - 470) / image.width,
                    max(270, root.winfo_screenheight() - 125) / image.height)
        self.width, self.height = round(image.width * ratio), round(image.height * ratio)
        self.photo = ImageTk.PhotoImage(image.resize((self.width, self.height), Image.Resampling.LANCZOS))
        self.canvas = tk.Canvas(root, width=self.width, height=self.height, highlightthickness=0, bg="black")
        self.canvas.grid(row=0, column=0, sticky="n")
        for binding, callback in [
            ("<Button-1>", self._press), ("<B1-Motion>", self._drag),
            ("<ButtonRelease-1>", self._release), ("<Button-3>", self._undo),
        ]:
            self.canvas.bind(binding, callback)

        form = ttk.Frame(root, padding=10, width=345)
        form.grid(row=0, column=1, sticky="nsew")
        self.selected, self.region_id = tk.StringVar(), tk.StringVar()
        self.kind, self.inward = tk.StringVar(value="unknown"), tk.StringVar(value="positive")
        self.tolerance = tk.StringVar(value="0.015")
        analytics = draft.data.get("analytics", {})
        self.entrance_coverage = tk.BooleanVar(value=analytics.get("entrance_coverage", False))
        self.visit_coverage = tk.BooleanVar(value=analytics.get("visit_coverage", False))
        initial = analytics.get("initial_occupancy")
        self.initial = tk.StringVar(value="" if initial is None else str(initial))
        self.status = tk.StringVar()

        ttk.Label(form, text="Region").pack(anchor="w")
        self.selector = ttk.Combobox(form, textvariable=self.selected, state="readonly", width=25)
        self.selector.pack(fill="x")
        self.selector.bind("<<ComboboxSelected>>", lambda _: self._cancel())
        polygon_buttons = ttk.Frame(form)
        polygon_buttons.pack(fill="x")
        for label, callback in [("New polygon", self._new), ("Edit", self._edit), ("Remove", self._remove_region)]:
            ttk.Button(polygon_buttons, text=label, command=callback).pack(side="left")
        ttk.Label(form, text="Region ID and semantic type").pack(anchor="w")
        ttk.Entry(form, textvariable=self.region_id).pack(fill="x")
        ttk.Combobox(form, textvariable=self.kind, values=sorted(REGION_TYPES), state="readonly").pack(fill="x")
        ttk.Button(form, text="Save polygon", command=self._save_region).pack(fill="x")

        ttk.Separator(form).pack(fill="x", pady=4)
        ttk.Label(form, text="Inward side and tolerance").pack(anchor="w")
        ttk.Combobox(form, textvariable=self.inward, values=("positive", "negative"), state="readonly").pack(fill="x")
        ttk.Entry(form, textvariable=self.tolerance).pack(fill="x")
        boundary_buttons = ttk.Frame(form)
        boundary_buttons.pack(fill="x")
        for label, callback in [("Draw/edit gate", self._gate), ("Save gate", self._save_gate),
                                ("Remove gate", self._remove_boundary)]:
            ttk.Button(boundary_buttons, text=label, command=callback).pack(side="left")

        ttk.Separator(form).pack(fill="x", pady=4)
        ttk.Checkbutton(form, text="Verified coverage of all entrances", variable=self.entrance_coverage).pack(anchor="w")
        ttk.Checkbutton(form, text="Verified within-camera visit coverage", variable=self.visit_coverage).pack(anchor="w")
        ttk.Label(form, text="Known initial occupancy (blank if unknown)").pack(anchor="w")
        ttk.Entry(form, textvariable=self.initial).pack(fill="x")
        action = ttk.Frame(form)
        action.pack(fill="x", pady=4)
        for label, callback in [("Validate", self._validate), ("Preview", self._preview),
                                ("Approve", self._approve), ("Export", self._export)]:
            ttk.Button(action, text=label, command=callback).pack(side="left")
        ttk.Button(form, text="Cancel unsaved drawing", command=self._cancel).pack(fill="x")
        ttk.Label(form, textvariable=self.status, wraplength=330).pack(anchor="w")
        if draft.data.get("notes"):
            ttk.Label(form, text=draft.data["notes"], wraplength=330).pack(anchor="w", pady=4)
        root.bind("<Escape>", lambda _: self._cancel())
        self._update()

    def _point(self, event):
        if 0 <= event.x < self.width and 0 <= event.y < self.height:
            return round(event.x / (self.width - 1), 6), round(event.y / (self.height - 1), 6)
        return None

    def _pixel(self, point):
        return point[0] * (self.width - 1), point[1] * (self.height - 1)

    def _draw_points(self, vertices):
        return [number for point in vertices for number in self._pixel(point)]

    def _draw(self):
        c = self.canvas
        c.delete("all")
        c.create_image(0, 0, image=self.photo, anchor="nw")
        for item in self.draft.data["regions"]:
            color = "#62e8ff" if item["id"] == self.selected.get() else "#8aff6b"
            c.create_polygon(*self._draw_points(item["polygon"]), fill="", outline=color, width=2)
            x, y = self._pixel(item["polygon"][0])
            c.create_text(x + 4, y + 4, text=f"{item['id']} ({item['type']})", anchor="nw", fill=color)
        for gate in self.draft.data.get("entrance_boundaries", []):
            c.create_line(*self._draw_points((gate["start"], gate["end"])), fill="#ffbe55", width=3)
            c.create_line(*self._draw_points((gate["outside_reference"], gate["inside_reference"])),
                          fill="#ffbe55", dash=(4, 3), arrow="last")
        if self.mode == "polygon" and len(self.points) > 1:
            c.create_line(*self._draw_points(self.points + self.points[:1]), fill="white", width=2)
        if self.mode == "gate":
            if len(self.points) >= 2:
                c.create_line(*self._draw_points(self.points[:2]), fill="white", width=3)
            if len(self.points) == 4:
                c.create_line(*self._draw_points(self.points[2:][::-1]), fill="white", arrow="last")
        for index, point in enumerate(self.points, 1):
            x, y = self._pixel(point)
            c.create_oval(x - 5, y - 5, x + 5, y + 5, fill="white")
            c.create_text(x + 7, y - 8, text=str(index), fill="white", anchor="sw")

    def _update(self, message="Select a region or start a new polygon."):
        ids = [item["id"] for item in self.draft.data["regions"]]
        self.selector["values"] = ids
        if self.selected.get() not in ids:
            self.selected.set(ids[0] if ids else "")
        self.status.set(f"{self.draft.data['review']['status'].upper()} | {message}")
        self._draw()

    def _press(self, event):
        point = self._point(event)
        if self.mode is None or point is None:
            return
        for index, existing in enumerate(self.points):
            x, y = self._pixel(existing)
            if (x - event.x) ** 2 + (y - event.y) ** 2 <= 49:
                self.drag_vertex = index
                return
        if self.mode == "polygon" or len(self.points) < 4:
            self.points.append(point)
            self._draw()

    def _drag(self, event):
        point = self._point(event)
        if self.drag_vertex is not None and point is not None:
            self.points[self.drag_vertex] = point
            self._draw()

    def _release(self, _):
        self.drag_vertex = None

    def _undo(self, _):
        if self.points:
            self.points.pop()
            self._draw()

    def _cancel(self):
        self.mode = self.edit_id = self.drag_vertex = None
        self.points = []
        self._update()

    def _new(self):
        self._cancel()
        self.mode = "polygon"
        self.region_id.set("")
        self.kind.set("unknown")
        self._update("Click vertices in order. Drag to edit. Right-click to remove the last vertex.")

    def _edit(self):
        region = next((item for item in self.draft.data["regions"] if item["id"] == self.selected.get()), None)
        if region is None:
            return
        self.mode, self.edit_id = "polygon", region["id"]
        self.region_id.set(region["id"])
        self.kind.set(region["type"])
        self.points = [tuple(point) for point in region["polygon"]]
        self._update("Drag vertices or edit the region fields, then Save polygon.")

    def _do(self, operation):
        try:
            operation()
        except (ValueError, OSError) as exc:
            self.messages.showerror("Calibration", str(exc), parent=self.root)

    def _save_region(self):
        if self.mode != "polygon":
            return

        def save():
            region_id = self.region_id.get().strip()
            self.draft.save_region(self.edit_id, region_id, self.kind.get(), self.points)
            self.selected.set(region_id)
            self._cancel()

        self._do(save)

    def _gate(self):
        region = next((item for item in self.draft.data["regions"] if item["id"] == self.selected.get()), None)
        if region is None or region["type"] != "entrance":
            self.messages.showerror("Calibration", "Select an entrance region first.", parent=self.root)
            return
        self.mode, self.edit_id, self.points = "gate", region["id"], []
        existing = next((item for item in self.draft.data.get("entrance_boundaries", [])
                         if item["region_id"] == self.edit_id), None)
        if existing:
            self.points = [tuple(existing[key]) for key in ("start", "end", "inside_reference", "outside_reference")]
            self.inward.set(existing["inward"])
            self.tolerance.set(str(existing.get("tolerance", 0.015)))
        self._update("Click or drag start, end, inside reference, then outside reference. Set the inward side.")

    def _save_gate(self):
        if self.mode != "gate":
            return

        def save():
            if len(self.points) != 4:
                raise ValueError("Draw all four gate points first")
            self.draft.save_boundary(self.edit_id, self.points, self.inward.get(), float(self.tolerance.get()))
            self._cancel()

        self._do(save)

    def _remove_region(self):
        selected = self.selected.get()
        if selected and self.messages.askyesno("Remove region", "Remove the selected region and any attached gate?",
                                              parent=self.root):
            self._do(lambda: (self.draft.remove_region(selected), self._cancel()))

    def _remove_boundary(self):
        if self.selected.get() and any(item["region_id"] == self.selected.get()
                                       for item in self.draft.data.get("entrance_boundaries", [])):
            self._do(lambda: (self.draft.remove_boundary(self.selected.get()), self._cancel()))

    def _apply_options(self):
        if self.mode is not None:
            raise ValueError("Save or cancel your current drawing first")
        options = dict(self.draft.data.get("analytics", {}))
        initial = self.initial.get().strip()
        submitted = {"entrance_coverage": self.entrance_coverage.get(),
                     "visit_coverage": self.visit_coverage.get(), "initial_occupancy": int(initial) if initial else None}
        defaults = {"entrance_coverage": False, "visit_coverage": False, "initial_occupancy": None}
        for key, value in submitted.items():
            if key in options or value != defaults[key]:
                options[key] = value
        if options or "analytics" in self.draft.data:
            self.draft.change(analytics=options)

    def _validate(self):
        def validate():
            self._apply_options()
            self.draft.as_json()
            self._update("Structure and image dimensions validated. Physical calibration still requires review.")

        self._do(validate)

    def _preview(self):
        def preview():
            self._apply_options()
            contents = self.draft.as_json()
            window = self.tk.Toplevel(self.root)
            window.title("Scene JSON preview")
            text = self.tk.Text(window, width=80, height=28)
            text.pack(fill="both", expand=True)
            text.insert("1.0", contents)
            text.configure(state="disabled")
            self._update("Preview generated.")

        self._do(preview)

    def _approve(self):
        def approve():
            self._apply_options()
            self.draft.as_json()
            if not self.messages.askyesno(
                "Approve calibration",
                "Have you verified the geometry, direction and any coverage assertions against this camera footage?",
                parent=self.root,
            ):
                return
            reviewer = self.prompts.askstring("Reviewer label", "Enter your reviewer label.", parent=self.root)
            if reviewer is not None:
                self.draft.approve(reviewer.strip())
                self._update("Approved in this editor. Export to save the approval.")

        self._do(approve)

    def _export(self):
        def export():
            self._apply_options()
            path = self.dialogs.asksaveasfilename(
                parent=self.root, defaultextension=".json", filetypes=[("JSON", "*.json")],
                initialdir=str(self.output.parent), initialfile=self.output.name,
            )
            if path:
                self.draft.export(path)
                self._update("Validated JSON saved. Existing files are preserved.")

        self._do(export)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frame", type=Path, required=True, help="Local representative image")
    parser.add_argument("--proposal", type=Path, required=True, help="Schema v1 JSON to load")
    parser.add_argument("--output", type=Path, required=True, help="Suggested new JSON output filename")
    args = parser.parse_args()

    from PIL import Image
    from tkinter import Tk

    data = json.loads(args.proposal.read_text(encoding="utf-8-sig"), object_pairs_hook=reject_duplicate_fields)
    with Image.open(args.frame) as source:
        image = source.convert("RGB")
    draft = SceneDraft(data, image.size)
    root = Tk()
    CalibrationWindow(root, image, draft, args.output)
    root.mainloop()


if __name__ == "__main__":
    main()
