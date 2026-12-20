from concurrent.futures import ThreadPoolExecutor
from queue import SimpleQueue
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from calibration_ui import Calibration
from converter import GTModel, convert_file, load_lp, prediction_paths
from pattern_ui import PatternDialog
from lp import GAIN_CAPS, scan_summary

AUTO = '自适应（六档）'


MODES = {"相位（弧度）": "phase", "灰度相位（0～255）": "gray_phase",
         "高度（微米）": "height_um", "高度（米）": "height_m", "深度（微米）": "depth_um"}
IMAGES = {".bmp", ".png", ".tif", ".tiff", ".jpg", ".jpeg"}


def number(var, title):
    try:
        return float(var.get())
    except ValueError as exc:
        raise ValueError(f"请填写{title}，仅输入数字。") from exc


class App:
    def __init__(self, root):
        self.root = root
        root.title("DOE 标定与曝光图转换")
        root.resizable(True, False)
        self.gt, self.lp = tk.StringVar(), tk.StringVar()
        self.source, self.output, self.key = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.input_type = tk.StringVar(value=next(iter(MODES)))
        self.wavelength = tk.StringVar(value="650")
        self.index = tk.StringVar(value="1.62")
        self.offset = tk.StringVar(value="0")
        self.pixel = tk.StringVar()
        self.gain = tk.StringVar(value=AUTO)
        self.status = tk.StringVar(value="已有 MAT 标定文件可直接选择。新标定请先做 GT，再做 LP。")
        self.design = None
        self.predict = tk.BooleanVar(value=False)
        self.recipe = tk.StringVar(value="旧数据 / 未选择图案配置")
        setup = ttk.Frame(root, padding=(15, 8, 15, 0))
        setup.pack(fill="x")
        ttk.Button(setup, text="生成或选择 GTLP 图案",
                   command=lambda: PatternDialog(root, self.set_design)).pack(side="left")
        ttk.Label(setup, textvariable=self.recipe).pack(side="left", padx=7)
        ttk.Button(setup, text="清除配置", command=lambda:self.set_design(None)).pack(side="right")
        frame = ttk.Frame(root, padding=(15, 3, 15, 8))
        frame.pack(fill="x")
        frame.columnconfigure(1, weight=1)
        self.section(frame, 0, "1   标定文件")
        self.file_row(frame, 1, "GT（必选）", self.gt)
        self.file_row(frame, 2, "LP（可选）", self.lp)
        actions = ttk.Frame(frame)
        actions.grid(row=3, column=1, columnspan=2, sticky="w")
        ttk.Button(actions, text="用二维高度图标定 GT", command=lambda: self.calibrate("GT")).pack(side="left")
        ttk.Button(actions, text="用一维轮廓标定 LP", command=lambda: self.calibrate("LP")).pack(side="left", padx=5)
        ttk.Button(actions, text="清除 LP", command=lambda: self.lp.set("")).pack(side="left")
        self.section(frame, 4, "2   目标数据与输出")
        self.file_row(frame, 5, "输入文件", self.source)
        self.file_row(frame, 6, "输出 BMP", self.output)
        ttk.Label(frame, text="输入类型").grid(row=7, column=0, sticky="w")
        ttk.Combobox(frame, textvariable=self.input_type, values=list(MODES),
                     state="readonly", width=22).grid(row=7, column=1, sticky="w", pady=4)
        self.entry(frame, 8, "MAT/NPZ 变量", self.key, "留空时选取最大数值数组")
        self.entry(frame, 9, "波长（nm）", self.wavelength, "仅用于相位输入")
        self.entry(frame, 10, "折射率", self.index, "材料折射率，应大于 1")
        self.entry(frame, 11, "高度偏移（μm）", self.offset, "深度输入忽略此值")
        self.section(frame, 12, "3   LP 补偿  ·  选择 LP 文件即启用")
        self.entry(frame, 13, "曝光像素（μm）", self.pixel, "曝光图每个像素的实际边长，与测量步长无关")
        ttk.Label(frame, text="增益上限").grid(row=14, column=0, sticky="w")
        gain_box = ttk.Frame(frame)
        gain_box.grid(row=14, column=1, columnspan=2, sticky="w", pady=3)
        ttk.Combobox(gain_box, textvariable=self.gain, width=17,
                     values=[AUTO] + [f"{cap:g}" for cap in GAIN_CAPS]).pack(side="left")
        ttk.Label(gain_box, text="按模拟剂量误差自动选档，或输入固定上限（≥ 1）",
                  foreground="#495d68").pack(side="left", padx=8)
        ttk.Checkbutton(actions, text="另存模拟深度和高度", variable=self.predict).pack(side="left", padx=5)
        self.button = ttk.Button(frame, command=self.convert)
        self.button.grid(row=15, column=0, columnspan=3, sticky="ew", pady=(12, 7))
        ttk.Label(frame, textvariable=self.status, wraplength=610,
                  foreground="#124d63").grid(row=16, column=0, columnspan=3, sticky="w")
        self.lp.trace_add("write", self.update_mode)
        self.update_mode()

    def set_design(self, design):
        self.design = design
        self.gt.set("")
        self.lp.set("")
        self.pixel.set("" if design is None else f"{design.pixel_um:g}")
        self.recipe.set("旧数据 / 未选择图案配置" if design is None else
                        f"像素 {design.pixel_um:g} μm · 最短周期 {min(design.periods_um):g} μm · {len(design.periods_um)} 段")
        self.status.set("配置已更新，请重新选择同一批次的 GT 和 LP。")

    def update_mode(self, *_):
        self.button.configure(text="生成 BMP（GT + LP）" if self.lp.get() else "生成 BMP（仅 GT）")

    @staticmethod
    def section(frame, row, title):
        ttk.Label(frame, text=title, foreground="#15556b").grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(9, 4))

    @staticmethod
    def entry(frame, row, label, var, hint):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w")
        field = ttk.Frame(frame)
        field.grid(row=row, column=1, columnspan=2, sticky="w", pady=3)
        ttk.Entry(field, textvariable=var, width=15).pack(side="left")
        ttk.Label(field, text=hint, foreground="#495d68").pack(side="left", padx=10)

    def file_row(self, frame, row, label, var):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10))
        ttk.Entry(frame, textvariable=var, width=52).grid(row=row, column=1, sticky="ew", padx=(0, 6))
        ttk.Button(frame, text="选择", command=lambda: self.browse(var)).grid(row=row, column=2, pady=3)

    def calibrate(self, kind):
        if kind == "LP":
            try:
                if not self.gt.get():
                    raise ValueError("请先标定或选择与 LP 同一工艺条件的 GT 文件。")
                GTModel(self.gt.get())
            except Exception as exc:
                messagebox.showerror("检查 GT 文件", str(exc))
                return
        var = self.gt if kind == "GT" else self.lp
        return Calibration(self.root, kind, self.gt.get(), lambda path: self.use_model(var, path), self.design)

    def use_model(self, var, path):
        if var is self.gt:
            model = GTModel(path)
            if self.design and model.pattern_id and self.design.identity != model.pattern_id:
                raise ValueError("所选 GT 不符合当前配置。旧数据请先清除图案配置。")
            if model.pixel_um is not None:
                self.pixel.set(f"{model.pixel_um:g}")
            self.gt.set(path)
            self.lp.set("")
            self.status.set(f"GT 深度范围 {model.depth_limits[0]:.3f}～{model.depth_limits[1]:.3f} μm。请搭配同一工艺的 LP。")
        else:
            lp = load_lp(path)
            if lp.pixel_um is not None:
                self.pixel.set(f"{lp.pixel_um:g}")
            self.lp.set(path)
            self.status.set(f"LP 上限 {lp.f_max:g} μm⁻¹。转换前请核对曝光像素尺寸。")

    def browse(self, var):
        if var is self.output:
            name = filedialog.asksaveasfilename(defaultextension=".bmp", filetypes=[("BMP", "*.bmp")])
            if name:
                var.set(name)
            return
        types = [("MAT", "*.mat")] if var is not self.source else [
            ("数据与图像", "*.npy *.npz *.mat *.bmp *.png *.tif *.tiff *.jpg *.jpeg"), ("全部", "*")]
        name = filedialog.askopenfilename(filetypes=types)
        if not name:
            return
        if var is self.source:
            var.set(name)
            self.key.set("")
            self.output.set(str(Path(name).with_name(Path(name).stem + "_dose.bmp")))
            is_image = Path(name).suffix.lower() in IMAGES
            self.input_type.set("灰度相位（0～255）" if is_image else "相位（弧度）")
            self.status.set("已预选灰度相位，0～255 对应 0～2π。" if is_image else "已预选弧度相位。若输入为高度或深度，请更改输入类型。")
        else:
            try:
                self.use_model(var, name)
            except Exception as exc:
                messagebox.showerror("导入失败", str(exc))

    def run_scan(self, *args, predict=False):
        # Keep Tk responsive on large patterns. Only the Tk thread touches widgets.
        window = tk.Toplevel(self.root)
        window.title("LP 补偿")
        window.transient(self.root)
        window.protocol("WM_DELETE_WINDOW", lambda: None)
        label = ttk.Label(window, text="正在读取标定文件，计算目标频谱…", padding=15, width=44)
        label.pack()
        bar = ttk.Progressbar(window, length=300)
        bar.pack(padx=15, pady=(0, 15))
        window.grab_set()
        updates = SimpleQueue()

        def progress(step, count, cap):
            updates.put((step, count, cap))

        with ThreadPoolExecutor(max_workers=1) as pool:
            task = pool.submit(convert_file, *args, progress=progress, predict=predict)

            def refresh():
                while not updates.empty():
                    step, count, cap = updates.get()
                    label.configure(text=f"正在模拟 {step}/{count}　增益上限 {cap:g} 倍")
                    bar.configure(maximum=count, value=step-1)
                if task.done():
                    window.destroy()
                else:
                    window.after(60, refresh)

            window.after(10, refresh)
            self.root.wait_window(window)
            return task.result()

    def convert(self):
        try:
            if not self.gt.get() or not self.source.get() or not self.output.get():
                raise ValueError("请选择 GT、输入文件和输出文件。")
            path = Path(self.output.get())
            if path.suffix.lower() != ".bmp":
                raise ValueError("请选择 .bmp 格式的输出路径。")
            existing = [f for f in [path, *(prediction_paths(path) if self.predict.get() else [])] if f.exists()]
            if existing and not messagebox.askyesno("确认覆盖", "是否覆盖已有文件？\n"+"\n".join(map(str,existing))):
                return
            mode = MODES[self.input_type.get()]
            lp = self.lp.get()
            report = {}
            cap = "auto" if self.gain.get().strip() in (AUTO, "auto") else self.gain.get().strip()
            run = self.run_scan if lp else convert_file
            result = run(
                self.gt.get(), self.source.get(), path, mode, lp, self.key.get().strip(),
                number(self.wavelength, "波长") if "phase" in mode else 650.,
                number(self.index, "折射率") if "phase" in mode else 1.62,
                number(self.offset, "高度偏移") if mode != "depth_um" else 0.,
                number(self.pixel, "曝光像素尺寸（μm）") if lp else None,
                cap, report, predict=self.predict.get())
            detail = "仅 GT，未启用 LP"
            if lp:
                detail = (f"GT + LP，选定上限 {report['max_gain']:g} 倍，网格最大增益 {report['peak_gain']:.3g} 倍，"
                          f"剂量 RMSE {report['rmse']:.5f}")
                if report["peak_gain"] == 1:
                    detail += "（本图频率网格无增益，请核对像素尺寸和模型）"
            msg = (f"{result.shape[1]} × {result.shape[0]}　{detail}\n"
                   f"深度超出 GT 范围 {report['depth_clipped']} 像素，灰度截断 {report['dose_clipped']} 像素。")
            if self.predict.get():
                msg += "\n已另存 _depth_um.npy 和 _height_um.npy，均为模型预测，单位 μm。"
            if report.get("pattern_id") == "0920-reviewed":
                msg += "\n0920 的实测周期和 1 μm 图案不一致，仅供复核，曝光前请确认批次。"
            self.status.set(msg)
            table = f"\n\n{scan_summary(report)}\n" if lp else ""
            messagebox.showinfo("已生成曝光图", f"{msg}{table}\n{path}")
        except Exception as exc:
            self.status.set("转换失败，请检查输入文件和参数。")
            messagebox.showerror("转换失败", str(exc))


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
