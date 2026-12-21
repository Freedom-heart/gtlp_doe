"""Interactive review of the automatic GT and LP calibration."""
from pathlib import Path
import re
import tkinter as tk
from tkinter import filedialog, ttk, messagebox

import numpy as np
from PIL import Image, ImageTk
from curves import plot, LEFT, RIGHT_PAD
from fit_review import review as choose_model

from calibration import (auto_line, calibrate_gt, calibrate_lp,
                         gt_depth, instrument_spacing, gt_map, lp_trace, lp_depth, profile, read_measurement)
from calibrate import prepare_pair, confirm_pair, approved, export
from pattern_ui import Recipe
from widgets import Page, card, field, file_row, label, number, row as form_row, MUTED, BG, CARD, TEAL, EDGE
from converter import GTModel
from review import reviewed_windows, reviewed_design
from patterns import PERIODS_HALF, PERIODS_1

PERIODS = tuple(" ".join(map(str, periods)) for periods in (PERIODS_1, PERIODS_HALF))
WIDTH = 780
RIGHT = WIDTH - RIGHT_PAD


def draw(canvas, kind, data, profile, band=None,trace="depth_um"):
    width, height = int(canvas["width"]), int(canvas["height"])
    image = plot(kind, data, profile, width, height, band=band,trace=trace)
    canvas.photo = ImageTk.PhotoImage(image.resize((width,height),Image.Resampling.LANCZOS))
    canvas.delete("all")
    canvas.create_image(0, 0, anchor="nw", image=canvas.photo)


class Calibration(tk.Toplevel):
    def __init__(self, parent, kind, gt_path, on_save, design=None):
        super().__init__(parent)
        self.kind = kind
        self.design = self.selected_design = design
        self.preset = None
        self.is_gt = kind == "GT"
        self.gt_path, self.on_save = gt_path, on_save
        self.title(kind + (" 标定 · 二维高度图" if self.is_gt else " 标定 · 一维高度轮廓"))
        self.transient(parent)
        self.grab_set()
        self.resizable(False, True)
        self.viewport = tk.Canvas(self, bg=CARD, highlightthickness=0)
        scroll = ttk.Scrollbar(self, command=self.viewport.yview)
        self.viewport.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.viewport.pack(fill="both", expand=True)
        self.box = ttk.Frame(self.viewport, padding=12)
        self.viewport.create_window(0, 0, window=self.box, anchor="nw")
        self.box.bind("<Configure>", self.resize)
        self.bind("<MouseWheel>",lambda e:self.viewport.yview_scroll(-1 if e.delta>0 else 1,"units"))
        self.bind("<Button-4>",lambda e:self.viewport.yview_scroll(-1,"units"))
        self.bind("<Button-5>",lambda e:self.viewport.yview_scroll(1,"units"))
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
            row = self.row()
            self.layout = tk.StringVar(value="双定位块")
            self.direction = tk.StringVar(value="自动")
            self.average = tk.BooleanVar()
            for caption,var,items in [("定位",self.layout,("双定位块","仅左端","仅右端","无定位块")),
                                      ("灰度方向",self.direction,("自动","递增","递减"))]:
                ttk.Label(row,text=caption).pack(side="left")
                ttk.Combobox(row,textvariable=var,values=items,state="readonly",width=10).pack(side="left",padx=5)
            ttk.Checkbutton(row,text="窗口均值（默认中位数）",variable=self.average).pack(side="left")
            options += [self.layout,self.direction,self.average]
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
            row = self.row()
            self.peaks = tk.BooleanVar()
            ttk.Checkbutton(row,text="首对峰谷（默认正弦拟合）",variable=self.peaks).pack(side="left")
            self.prom = self.entry(row,"显著性 μm（共用或每段一个）","0.005",22)
            options += [self.peaks,self.prom]
        self.trace = self.canvas(198)
        row = self.row()
        if self.is_gt:
            ttk.Button(row, text="重画截面", command=lambda: self.pick("line")).pack(side="left")
        ttk.Button(row, text="重选基底", command=lambda: self.pick("refs")).pack(side="left", padx=4)
        ttk.Button(row, text="重选定位块" if self.is_gt else "重选波段",
                   command=lambda: self.pick("regions")).pack(side="left")
        ttk.Button(row, text="恢复自动识别", command=self.analyze).pack(side="left", padx=4)
        self.fit = self.canvas(184)
        ttk.Label(self.box, textvariable=self.hint, wraplength=760, foreground="#124d63",
                  justify="left", width=75).pack(fill="x", pady=4)
        self.save_btn = ttk.Button(self.box, text="下一步 · 选择并复核拟合模型", command=self.save, state="disabled")
        self.save_btn.pack(fill="x")
        for variable in options:
            variable.trace_add("write", self.invalidate)

    def resize(self, event):
        self.viewport.configure(width=event.width, height=min(event.height,self.winfo_screenheight()-100),
                                scrollregion=self.viewport.bbox("all"))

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
            self.analyze()

    def analyze(self):
        self.invalidate()
        try:
            if not self.path.get():
                raise ValueError("请先选择原始高度文件。")
            preset = self.preset = reviewed_windows(self.path.get(), self.kind)
            self.design = self.selected_design
            if preset:
                self.design = reviewed_design(self.selected_design)
                self.skip.set("")
                self.key.set("")
                if self.is_gt:
                    self.instrument.set(True)
                    self.dx.set(str(preset["spacing_um"][0]))
                    self.dy.set(str(preset["spacing_um"][1]))
                    self.count.set(str(self.design.count))
                    self.width.set(str(preset["width_um"]))
                else:
                    self.periods.set(" ".join(map(str, self.design.periods_um)))
                    self.amp.set(str(self.design.amplitude))
                    self.reverse.set(False)
            if self.design and self.is_gt and int(self.count.get()) != self.design.count:
                raise ValueError("有效块数与当前图案配置不符。")
            data, spacing = read_measurement(self.path.get(), self.key.get().strip(),
                                             int(self.skip.get()) if self.skip.get() else None)
            if self.is_gt and self.instrument.get():
                spacing = instrument_spacing(data,spacing)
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
                    raise ValueError("周期或振幅与当前图案不符，请核对线宽预设或载入自定义配置。")
                self.x, self.h = lp_trace(data, dx)
                if self.reverse.get():
                    self.x, self.h = self.x[-1]-self.x[::-1], self.h[::-1]
            self.refs = preset["refs_um"] if preset else None
            self.regions = np.ravel(preset["bands_um"]) if preset and not self.is_gt else None
            self.compute()
            if preset:
                self.hint.set("0920 · 0.5 μm 图案，已载入复核坐标。"+self.hint.get())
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
            if self.is_gt:
                depth,self.refs = gt_depth(self.x,self.h,self.design,self.refs)
            else:
                depth,self.refs = lp_depth(self.x,self.h,self.design,self.refs)
            draw(self.trace, self.kind, dict(distance_um=self.x, depth_um=depth), True)
            if self.is_gt:
                result, windows = calibrate_gt(self.x, depth, int(self.count.get()),
                                               float(self.width.get()), self.regions, design=self.design,
                                               mean=self.average.get(),direction=self.direction.get(),
                                               layout=self.layout.get())
                order = "从高到低" if result["descending"] else "从低到高"
                summary = (f"Δx、Δy 为 {self.spacing[0]:g}、{self.spacing[1]:g} μm。灰度{order}，"
                           f"保留 {len(result['dose'])} 个深度，最大 {result['dep_list'][-1]:.3f} μm。"
                           "请核对红线是否穿过整排方块，彩色窗是否位于块中心。")
                result.update(line_pixels=self.ends, spacing_um=self.spacing)
            else:
                bands = None if self.regions is None else np.reshape(self.regions, (-1, 2))
                result, windows = calibrate_lp(
                    self.x, depth, self.gt, self.p, float(self.amp.get()), bands, design=self.design,
                    allow_weak=range(1,len(self.p)+1),
                    prominence=([float(t) for t in re.split(r"[,，;\s]+",self.prom.get().strip())]
                                if self.peaks.get() else None))
                summary = (f"采用 {len(result['f0'])}/{len(windows)} 段，"
                           f"有效频率上限 {max(result['f0']):g} μm⁻¹，最低 R² {min(result['fit_r2']):.3f}。")
                for i in np.flatnonzero(~result["valid_mask"]):
                    summary += f"第 {i+1} 段 R² {result['all_fit_r2'][i]:.3f}，不参与补偿。"
            self.hint.set(summary)
            if self.refs is not None:
                result["refs_um"] = self.refs
            draw(self.trace, self.kind, result, True)
            draw(self.fit, self.kind, result, False)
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
            msg = "从左到右点两端定位块中心。缺少定位块的一端点最外侧有效块中心。"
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
        try:
            payload,data = approved(self.kind,self.result,lambda k,d:choose_model(self,k,d))
        except ValueError as exc:
            self.hint.set(str(exc))
            return
        source = Path(self.path.get())
        filename = filedialog.asksaveasfilename(parent=self, initialdir=source.parent,
            initialfile=self.kind + ".mat", defaultextension=".mat",
            filetypes=[("MAT", "*.mat")])
        if not filename:
            return
        try:
            if Path(filename).resolve() in (source.resolve(), Path(self.gt_path).resolve() if not self.is_gt else None):
                raise ValueError("请另存新文件，避免覆盖测量数据或 GT 模型。")
            png = Path(filename).with_name(Path(filename).stem+"_review.png")
            if png.exists() and not messagebox.askyesno("确认覆盖", f"覆盖已有曲线图？\n{png}", parent=self):
                return
            points = png.with_name(Path(filename).stem+"_points.csv")
            if points.exists() and not messagebox.askyesno("确认覆盖",f"覆盖已有标定点表？{points}",parent=self):
                return
            export(filename,self.kind,payload,data)
            self.result = data
            self.on_save(filename)
            self.destroy()
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc), parent=self)


class CalibrationPage(Page):
    def __init__(self, parent):
        super().__init__(parent, "测量数据标定", "使用同一批次的 GT 二维高度和 LP 一维轮廓。可直接选线宽，也可载入加工时保存的配置。")
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="x")
        self.form = tk.Frame(self.tabs, bg=BG, pady=8)
        self.review = tk.Frame(self.tabs, bg=CARD, padx=10, pady=8)
        self.tabs.add(self.form, text="   测量与手动标定   ")
        self.tabs.add(self.review, text="   曲线复核   ", state="disabled")
        self.tabs.bind("<<NotebookTabChanged>>", self.resize_tab)
        self.after_idle(self.resize_tab)
        self.recipe = Recipe(self.form)
        box = card(self.form, "测量文件")
        self.gt, self.lp, self.output = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.reverse = tk.BooleanVar()
        self.dx, self.dy = tk.StringVar(), tk.StringVar()
        self.manual_gt = ""
        self.legacy = tk.BooleanVar()
        file_row(box, "GT 二维高度", self.gt, "*.csv *.txt")
        file_row(box, "LP 一维轮廓", self.lp, "*.csv *.txt")
        line = form_row(box)
        field(line, "GT 步长 Δx", self.dx, 6)
        field(line, "Δy", self.dy, 6)
        label(line, "μm，留空读取表头", 13, MUTED).pack(side="left")
        ttk.Checkbutton(line, text="LP 从长周期端扫描", variable=self.reverse).pack(side="right")
        file_row(box, "输出文件夹", self.output, "folder")
        line = form_row(box)
        label(line, "手动复核", 13, MUTED).pack(side="left")
        for kind in ("GT", "LP"):
            ttk.Button(line, text=f"手动标定 {kind}", command=lambda k=kind:self.manual(k)).pack(side="left", padx=5)
        ttk.Checkbutton(line, text="手动标定不关联图案", variable=self.legacy).pack(side="right")
        self.footer("自动取样并复核模型", "确认 GT 和 LP 后才保存。纯高度矩阵请用手动标定。")

    def resize_tab(self, *_):
        pane = self.tabs.nametowidget(self.tabs.select())
        if pane.winfo_reqheight() > 1:
            self.tabs.configure(height=pane.winfo_reqheight())
        if pane == self.form:
            self.actions.pack(fill="x", pady=(6,0))
        else:
            self.actions.pack_forget()
        if self.winfo_ismapped():
            self.master.yview_moveto(0)

    def show_review(self, models, folder, summary):
        for child in self.review.winfo_children():
            child.destroy()
        self.charts = {}
        head = form_row(self.review)
        ttk.Button(head, text="返回调整取样", command=lambda:self.tabs.select(self.form)).pack(side="right")
        label(head, summary, 14, TEAL, True).pack(side="left")
        label(self.review, str(folder), 12, MUTED, wraplength=700, justify="left").pack(anchor="w")
        label(self.review, "圆点为采用的实测值，红叉为排除点。点击曲线放大，点击段号查看反算灰度。", 13, MUTED).pack(anchor="w", pady=5)
        grid = form_row(self.review,0)
        for kind,model in models.items():
            chart = tk.Canvas(grid,width=680,height=215,bg=CARD,cursor="hand2",
                              highlightbackground=EDGE,highlightthickness=1)
            chart.pack(fill="x",pady=3)
            self.charts[kind,False] = chart
            def refresh(e,k=kind,m=model):
                w = e.width-2
                if w>300 and (not hasattr(e.widget,"photo") or int(e.widget["width"])!=w):
                    e.widget.configure(width=w)
                    draw(e.widget,k,m,False)
            chart.bind("<Configure>",refresh)
            chart.bind("<Button-1>",lambda e,k=kind,m=model:self.enlarge(k,m,False))
        if "LP" in models:
            lp = models["LP"]
            bands = form_row(self.review,0)
            for i,(t,r,used) in enumerate(zip(lp["all_periods_um"], lp["all_fit_r2"], lp["valid_mask"])):
                btn = tk.Button(bands, text=f"{i+1}  ·  {t:g} μm   R² {r:.4f}   {'采用' if used else '排除'}",
                                fg=TEAL if used else "#b53e20", bg="#eaf7f5" if used else "#fff0e8",
                                cursor="hand2", relief="flat", bd=0, pady=4,
                                command=lambda b=i:self.enlarge("LP",lp,True,b))
                bands.columnconfigure(i%3,weight=1,uniform="bands")
                btn.grid(row=i//3,column=i%3,padx=3,pady=2,sticky="ew")
        self.tabs.tab(self.review, state="normal")
        self.tabs.select(self.review)
        self.review.update_idletasks()
        self.resize_tab()

    def enlarge(self, kind, model, profile, band=None):
        window = tk.Toplevel(self)
        window.title(kind + (" · 反算灰度" if profile else " · 实测标定曲线"))
        window.transient(self.winfo_toplevel())
        canvas = tk.Canvas(window, width=min(1120, self.winfo_screenwidth()-80),height=460,
                           bg=CARD, highlightthickness=0)
        canvas.pack()
        draw(canvas, kind, model, profile, band,trace="dose_trace" if profile else "depth_um")
        window.resizable(False,False)
        window.bind("<Escape>",lambda e:window.destroy())
        return window

    def finished(self, result):
        prepared,folder = result
        g,p = confirm_pair(prepared,folder,lambda k,d:choose_model(self,k,d))
        mask = p["valid_mask"]
        summary = f"GT 最大深度 {g['dep_max']:.4f} μm，LP 采用 {mask.sum()}/{len(mask)} 段。"
        self.status.set(summary)
        self.manual_gt = str(Path(folder)/"GT.mat")
        self.show_review({"GT":g,"LP":p}, "已保存至  "+str(folder), summary)

    def manual(self, kind):
        try:
            if self.busy:
                raise ValueError("自动标定正在运行，请完成后再调整取样。")
            plan = None if self.legacy.get() else self.recipe.design()
            gt = ""
            if kind == "LP":
                gt = filedialog.askopenfilename(title="选择同批次 GT 标定表",
                    initialfile=Path(self.manual_gt).name,
                    initialdir=str(Path(self.manual_gt).parent) if self.manual_gt else None,
                    filetypes=[("GT 标定表", "*.mat")])
                if not gt:
                    return
                model = GTModel(gt)
                if plan and model.pattern_id and plan.identity != model.pattern_id:
                    raise ValueError("所选 GT 和图案配置不匹配。")
            def saved(path):
                if kind == "GT":
                    self.manual_gt = path
                self.status.set(f"已保存 {kind} 标定表及曲线图")
                self.show_review({kind:wizard.result}, path, self.status.get())
            wizard = Calibration(self, kind, gt, saved, plan)
            if kind == "GT":
                wizard.dx.set(self.dx.get())
                wizard.dy.set(self.dy.get())
            else:
                wizard.reverse.set(self.reverse.get())
            path = (self.gt if kind == "GT" else self.lp).get()
            if path:
                wizard.path.set(path)
                wizard.analyze()
            return wizard
        except Exception as exc:
            self.error(exc)

    def prepare(self):
        design = self.recipe.design()
        gt, lp, folder = self.gt.get(), self.lp.get(), self.output.get()
        if not all(s.strip() for s in (gt, lp, folder)):
            raise ValueError("请选择 GT 二维高度、LP 一维轮廓和保存目录。")
        if Path(gt).resolve() == Path(lp).resolve():
            raise ValueError("GT 和 LP 需要两份不同的测量文件。")
        reverse = self.reverse.get()
        dx, dy = number(self.dx, "Δx", True), number(self.dy, "Δy", True)
        def run():
            prepared = prepare_pair(design, gt, lp, folder, reverse=reverse, dx=dx, dy=dy)
            return prepared,folder
        return run
