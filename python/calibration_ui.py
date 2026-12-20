"""Interactive review of the automatic GT and LP calibration."""
from pathlib import Path
import re
import tkinter as tk
from tkinter import filedialog, ttk, messagebox

import numpy as np
from PIL import Image, ImageTk
from scipy.io import savemat

from calibration import (auto_line, calibrate_gt, calibrate_lp, depth_trace,
                         gt_map, lp_trace, profile, read_measurement)
from converter import GTModel
from review import reviewed_windows, reviewed_metadata
from patterns import PERIODS_HALF, PERIODS_1

PERIODS = tuple(" ".join(map(str, periods)) for periods in (PERIODS_1, PERIODS_HALF))
WIDTH = 780
LEFT = 76
RIGHT = WIDTH - 35


def plot(canvas, x, y, label, windows=(), dots=False):
    canvas.delete("all")
    top, bottom = 24, int(canvas["height"]) - 24
    ymin, ymax = float(min(y)), float(max(y))
    xx = LEFT + (x-min(x)) * (RIGHT-LEFT) / max(np.ptp(x), 1e-12)
    yy = bottom - (y-ymin) * (bottom-top) / max(ymax-ymin, 1e-12)
    for i, (a, b) in enumerate(windows):
        left, right = np.interp([a, b], x, xx)
        canvas.create_rectangle(left, top, max(left+2, right), bottom,
                                fill="#c5e8de" if i % 2 == 0 else "#cde0f6", outline="")
    canvas.create_text(LEFT, 11, anchor="w", text=label, fill="#224457")
    for y0, v in [(top, ymax), (bottom, ymin)]:
        canvas.create_text(LEFT-5, y0, anchor="e", text=f"{v:.3g}")
    for x0, v in [(LEFT, min(x)), (RIGHT, max(x))]:
        canvas.create_text(x0, bottom+12, text=f"{v:.5g}")
    canvas.create_line(LEFT, top, LEFT, bottom, RIGHT, bottom, fill="#91a6ae")
    canvas.create_line(*np.column_stack([xx, yy]).ravel(), fill="#18568e", width=1.5)
    if dots:
        for a, b in zip(xx, yy):
            canvas.create_oval(a-3, b-3, a+3, b+3, fill="#006b60", outline="")


class Calibration(tk.Toplevel):
    def __init__(self, parent, kind, gt_path, on_save, design=None):
        super().__init__(parent)
        self.kind = kind
        self.design = design
        self.preset = None
        self.is_gt = kind == "GT"
        self.gt_path, self.on_save = gt_path, on_save
        self.title(kind + (" 标定 · 二维高度图" if self.is_gt else " 标定 · 一维高度轮廓"))
        self.transient(parent)
        self.grab_set()
        self.resizable(False, False)
        self.box = ttk.Frame(self, padding=12)
        self.box.pack()
        self.path = tk.StringVar()
        self.hint = tk.StringVar(value="请选择原始高度文件。位置、高度和采样步长均以 μm 为单位。")
        self.target = None
        self.result = None
        row = self.row()
        ttk.Button(row, text="选择测量文件", command=self.choose).pack(side="left")
        ttk.Entry(row, textvariable=self.path).pack(side="left", expand=True, fill="x", padx=5)
        ttk.Button(row, text="重新分析", command=self.analyze).pack(side="left")
        row = self.row()
        self.skip = self.entry(row, "表头行数（空为自动）", "")
        self.key = self.entry(row, "MAT 变量", "", 10)
        self.dx = self.entry(row, "测量 Δx", "")
        options = [self.skip, self.key, self.dx, self.path]
        if self.is_gt:
            self.dy = self.entry(row, "Δy", "")
            self.instrument = tk.BooleanVar(value=True)
            row = self.row()
            ttk.Checkbutton(row, text="仪器格式（去首列再转置）", variable=self.instrument).pack(side="left")
            self.count = self.entry(row, "有效块数（不含两端定位块）", str(design.count if design else 35))
            self.width = self.entry(row, "取样窗宽 μm", "5")
            options += [self.dy, self.instrument, self.count, self.width]
            self.map_view = self.canvas(105)
        else:
            self.reverse = tk.BooleanVar()
            ttk.Checkbutton(row, text="反向读取", variable=self.reverse).pack(side="left")
            row = self.row()
            ttk.Label(row, text="从左到右的周期 μm").pack(side="left")
            self.periods = tk.StringVar(value=" ".join(f"{v:g}" for v in design.periods_um) if design else PERIODS[0])
            ttk.Combobox(row, values=PERIODS, textvariable=self.periods, width=32).pack(side="left", padx=5)
            self.amp = self.entry(row, "归一化振幅", str(design.amplitude if design else .25))
            options += [self.reverse, self.periods, self.amp]
            ttk.Label(self.box, text="按已选图案的段宽、周期、振幅取样。反向扫描请勾选反向读取。" if design else "未关联图案。第一组对应 1 μm 图，第二组对应 0.5 μm 图。请核对实际图案。").pack(anchor="w")
            ttk.Label(self.box, text=f"GT 文件   {Path(gt_path).name}　　两列文件使用第一列位置，单列高度需填写 Δx。").pack(anchor="w")
        self.trace = self.canvas(155)
        row = self.row()
        if self.is_gt:
            ttk.Button(row, text="重画截面", command=lambda: self.pick("line")).pack(side="left")
        ttk.Button(row, text="重选基底", command=lambda: self.pick("refs")).pack(side="left", padx=4)
        ttk.Button(row, text="重选定位块" if self.is_gt else "重选波段",
                   command=lambda: self.pick("regions")).pack(side="left")
        ttk.Button(row, text="恢复自动识别", command=self.analyze).pack(side="left", padx=4)
        self.fit = self.canvas(137)
        ttk.Label(self.box, textvariable=self.hint, wraplength=760, foreground="#124d63",
                  justify="left", width=86).pack(fill="x", pady=4)
        self.save_btn = ttk.Button(self.box, text="确认结果并保存 MAT，自动填入转换页", command=self.save, state="disabled")
        self.save_btn.pack(fill="x")
        for variable in options:
            variable.trace_add("write", self.invalidate)

    def row(self):
        frame = ttk.Frame(self.box)
        frame.pack(fill="x", pady=3)
        return frame

    @staticmethod
    def entry(row, name, default, width=6):
        var = tk.StringVar(value=default)
        ttk.Label(row, text=name).pack(side="left", padx=(7, 3))
        ttk.Entry(row, textvariable=var, width=width).pack(side="left")
        return var

    def canvas(self, height):
        canvas = tk.Canvas(self.box, width=WIDTH, height=height, background="white", highlightthickness=0)
        canvas.pack(pady=2)
        canvas.bind("<Button-1>", self.clicked)
        return canvas

    def invalidate(self, *_):
        self.result = self.target = None
        self.save_btn.configure(state="disabled")
        self.hint.set("参数已变更，请点“重新分析”。空白 Δx、Δy 会尝试读取仪器表头。")
        self.x = None
        self.trace.delete("all")
        self.fit.delete("all")
        if self.is_gt:
            self.map_view.delete("all")

    def choose(self):
        filename = filedialog.askopenfilename(parent=self, filetypes=[
            ("高度数据", "*.txt *.csv *.dat *.asc *.npy *.mat *.tsv"), ("所有文件", "*")])
        if filename:
            self.path.set(filename)
            if self.is_gt:
                self.instrument.set(Path(filename).suffix.lower() not in (".npy", ".mat"))
            try:
                preset = reviewed_windows(filename, self.kind)
            except (OSError, ValueError, KeyError) as error:
                self.hint.set(f"读取复核配置失败，请点重新分析使用自动模式。{error}")
                return
            if preset and self.design:
                self.hint.set("0920 实测周期与 1 μm 图案不一致。请关闭本窗口，清除配置，再按复核坐标读取。")
                return
            if preset:
                note = ("使用中心截面和人工复核的基底位置，避开右侧相邻图案。" if self.is_gt
                        else "9 段中首段周期无法确认。其余 8 段与 1 μm 图的周期表不一致。按实测周期复核，曝光像素暂按 1 μm。")
                if not messagebox.askyesno("匹配到 0920 实测文件", note + "是否载入这些参数并重新计算？", parent=self):
                    preset = None
            if preset:
                self.skip.set("")
                if self.is_gt:
                    self.dx.set(str(preset["spacing_um"][0]))
                    self.dy.set(str(preset["spacing_um"][1]))
                    self.count.set(str(preset["count"]))
                    self.width.set(str(preset["width_um"]))
                else:
                    self.periods.set(" ".join(map(str, preset["periods_um"])))
                    self.amp.set(str(preset["amp0"]))
                    self.reverse.set(False)
            self.analyze(preset)

    def analyze(self, preset=None):
        self.preset = preset
        self.invalidate()
        try:
            if not self.path.get():
                raise ValueError("请先选择原始高度文件。")
            if self.design and reviewed_windows(self.path.get(), self.kind):
                raise ValueError("0920 数据请先清除图案配置，再使用复核坐标。")
            if self.design and self.is_gt and int(self.count.get()) != self.design.count:
                raise ValueError("有效块数与当前图案配置不符。")
            data, spacing = read_measurement(self.path.get(), self.key.get().strip(),
                                             int(self.skip.get()) if self.skip.get() else None)
            dx = float(self.dx.get()) if self.dx.get() else spacing.get("X")
            if self.is_gt:
                self.z = gt_map(data, self.instrument.get())
                dy = float(self.dy.get()) if self.dy.get() else spacing.get("Y")
                if dx is None or dy is None:
                    raise ValueError("缺少采样间距，请填写测量 Δx 和 Δy。纯矩阵请取消“仪器格式”。")
                self.spacing = dx, dy
                self.ends = np.array(preset["line_pixels"]) if preset else auto_line(self.z)
                self.draw_line()
            else:
                self.gt = GTModel(self.gt_path)
                self.p = [float(v) for v in re.split(r"[,，;\s]+", self.periods.get().strip())]
                if self.design and (tuple(self.p) != tuple(self.design.periods_um)
                                    or float(self.amp.get()) != self.design.amplitude):
                    raise ValueError("周期或振幅与配置不符，请重新载入对应的 pattern.json。")
                self.x, self.h = lp_trace(data, dx)
                if self.reverse.get():
                    self.x, self.h = self.x[-1]-self.x[::-1], self.h[::-1]
            self.refs = preset["refs_um"] if preset else None
            self.regions = np.ravel(preset["bands_um"]) if preset and not self.is_gt else None
            self.compute()
            if preset:
                self.hint.set("已采用 0920 复核坐标。"+self.hint.get())
        except Exception as exc:
            self.hint.set(f"读取失败　{exc}　请检查表头行数、变量和单位。")

    def draw_line(self):
        low, high = np.nanpercentile(self.z, [1, 99])
        scaled = np.nan_to_num((self.z-low)/max(high-low, 1e-10))
        img = Image.fromarray((np.clip(scaled, 0, 1)*255).astype("uint8"))
        self.photo = ImageTk.PhotoImage(img.resize((WIDTH, 105)))
        self.map_view.delete("all")
        self.map_view.create_image(0, 0, image=self.photo, anchor="nw")
        self.scale = (np.array(self.z.shape[::-1])-1) / [WIDTH-1, 104]
        self.map_view.create_line(*(self.ends/self.scale).ravel(), fill="#f35b37", width=2, arrow="last")
        self.x, self.h = profile(self.z, self.ends, *self.spacing)

    def compute(self):
        self.save_btn.configure(state="disabled")
        self.fit.delete("all")
        self.result = None
        try:
            depth = depth_trace(self.x, self.h, self.refs)
            label = "深度 μm  /  沿截面距离 μm      彩色区域为取样范围"
            plot(self.trace, self.x, depth, label)
            if self.is_gt:
                result, windows = calibrate_gt(self.x, depth, int(self.count.get()),
                                               float(self.width.get()), self.regions, design=self.design)
                plot(self.fit, result["dose"], result["dep_list"], "深度 μm  /  曝光灰度", dots=True)
                order = "从高到低" if result["descending"] else "从低到高"
                summary = (f"Δx、Δy 为 {self.spacing[0]:g}、{self.spacing[1]:g} μm。灰度{order}，"
                           f"保留 {len(result['dose'])} 个深度，最大 {result['dep_list'][-1]:.3f} μm。"
                           "请核对红线是否穿过整排方块，彩色窗是否位于块中心。")
                result.update(line_pixels=self.ends, spacing_um=self.spacing)
            else:
                bands = None if self.regions is None else np.reshape(self.regions, (-1, 2))
                result, windows = calibrate_lp(self.x, depth, self.gt, self.p, float(self.amp.get()), bands, design=self.design)
                idx = np.argsort(result["f0"])
                plot(self.fit, result["f0"][idx], result["mod"][idx]/max(result["mod"]),
                     "归一化 MTF  /  空间频率 μm⁻¹", dots=True)
                summary = (f"识别 {len(windows)} 个波段，最低 R² 为 {min(result['fit_r2']):.3f}。"
                           "请检查每个彩色区域只覆盖一组正弦波，确认周期顺序及基底。")
            plot(self.trace, self.x, depth, label, windows)
            self.hint.set(summary)
            if self.refs is not None:
                result["refs_um"] = self.refs
            if self.preset:
                result.update(reviewed_metadata(self.preset))
            self.result = result
            self.save_btn.configure(state="normal")
        except Exception as exc:
            self.hint.set(f"请复核　{exc}")

    def pick(self, target):
        if getattr(self, "x", None) is None:
            self.hint.set("请先读取测量数据并重新分析。")
            return
        self.target, self.points = target, []
        self.result = None
        self.save_btn.configure(state="disabled")
        self.trace.delete("pick")
        if self.is_gt:
            self.map_view.delete("pick")
        self.needed = 2 if self.is_gt or target == "refs" else 2*len(self.p)
        self.prompt()

    def prompt(self):
        if self.target == "line":
            msg = "在上方高度图依次点起点、终点，穿过整排方块，两端留出基底。"
        elif self.target == "refs":
            msg = "在深度图从左到右各点一个未曝光的平坦基底位置。"
        elif self.is_gt:
            msg = "在深度图从左到右点首尾两个定位块的中心。"
        else:
            side = "左" if len(self.points)%2 == 0 else "右"
            msg = f"在深度图从左到右点各波段边界。当前周期 {self.p[len(self.points)//2]:g} μm，点{side}边界。"
        self.hint.set(f"{msg} 已选 {len(self.points)}/{self.needed}。")

    def clicked(self, event):
        if self.target is None:
            return
        line = self.target == "line"
        if event.widget != (self.map_view if line else self.trace):
            return
        if line:
            value = np.array([event.x, event.y])*self.scale
        else:
            value = np.interp(event.x, [LEFT, RIGHT], [self.x[0], self.x[-1]])
            if self.points and value <= self.points[-1]:
                self.hint.set("请从左到右点选。可再次点击对应按钮重新选取。")
                return
        self.points.append(value)
        event.widget.create_line(event.x, 0, event.x, 160, fill="#e46425", tags="pick")
        if len(self.points) < self.needed:
            self.prompt()
            return
        target, self.target = self.target, None
        if line:
            previous = self.ends
            self.ends = np.array(self.points)
            try:
                self.draw_line()
            except ValueError as exc:
                self.ends = previous
                self.draw_line()
                self.hint.set(f"{exc} 已恢复原截面，请重新画线。")
                return
            self.refs = self.regions = None
        else:
            setattr(self, target, self.points)
        self.compute()

    def save(self):
        if self.result is None or self.target:
            return
        source = Path(self.path.get())
        filename = filedialog.asksaveasfilename(parent=self, initialdir=source.parent,
            initialfile=source.stem + "_" + self.kind + ".mat", defaultextension=".mat",
            filetypes=[("MAT", "*.mat")])
        if not filename:
            return
        try:
            if Path(filename).resolve() in (source.resolve(), Path(self.gt_path).resolve() if not self.is_gt else None):
                raise ValueError("请另存新文件，避免覆盖测量数据或 GT 模型。")
            savemat(filename, self.result, appendmat=False)
            self.on_save(filename)
            self.destroy()
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc), parent=self)
