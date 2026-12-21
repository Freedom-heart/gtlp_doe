"""Convert an existing calibration and phase (or height) file to exposure pixels."""
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from converter import GTModel, convert_file, load_lp, prediction_paths
from lp import GAIN_CAPS, scan_summary
from widgets import Page, card, field, file_row, label, number, row, MUTED

AUTO = "自适应（六档）"
MODES = {"相位（弧度）": "phase", "灰度相位（0～255）": "gray_phase",
         "高度（微米）": "height_um", "高度（米）": "height_m", "深度（微米）": "depth_um"}
IMAGES = {".bmp", ".png", ".tif", ".tiff", ".jpg", ".jpeg"}


class ConversionPage(Page):
    def __init__(self, parent):
        super().__init__(parent, "生成曝光 BMP", "选择已有标定表和二维相位 NPY。添加 LP 后启用空间频率补偿，留空时只使用 GT。")
        self.gt, self.lp = tk.StringVar(), tk.StringVar()
        self.source, self.output, self.key = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.input_type = tk.StringVar(value=next(iter(MODES)))
        self.wavelength, self.index, self.offset = (tk.StringVar(value=v) for v in ("650","1.62","0"))
        self.pixel = tk.StringVar()
        self.gain = tk.StringVar(value=AUTO)
        self.predict = tk.BooleanVar()
        box = card(self, "标定与目标文件")
        file_row(box, "GT 标定表", self.gt, "*.mat", lambda path:self.model(self.gt,path))
        file_row(box, "LP 可选", self.lp, "*.mat", lambda path:self.model(self.lp,path), clear=True)
        file_row(box, "目标文件", self.source, "*.npy *.npz *.mat *.bmp *.png *.tif *.tiff *.jpg *.jpeg", self.input)
        file_row(box, "输出 BMP", self.output, "bmp")
        box = card(self, "转换参数")
        line = row(box)
        label(line, "输入类型", 13, MUTED).pack(side="left", padx=(0,10))
        ttk.Combobox(line, textvariable=self.input_type, values=list(MODES), width=19,
                     state="readonly").pack(side="left", padx=(0,18))
        field(line, "MAT / NPZ 变量（选填）", self.key, 12)
        line = row(box)
        field(line, "波长 (nm)", self.wavelength, 7)
        field(line, "折射率", self.index, 7)
        field(line, "高度偏移 (μm)", self.offset, 7)
        line = row(box)
        field(line, "曝光像素 (μm)", self.pixel, 7)
        label(line, "LP 增益上限", 13, MUTED).pack(side="left", padx=(0,8))
        ttk.Combobox(line, textvariable=self.gain, width=16,
                     values=[AUTO]+[f"{v:g}" for v in GAIN_CAPS]).pack(side="left")
        ttk.Checkbutton(box, text="另存模拟深度和高度（NPY，单位 μm）", variable=self.predict).pack(anchor="w", pady=4)
        self.footer("生成 BMP（仅 GT）", "相位默认以弧度为单位。请按实际材料核对波长和折射率。")
        self.lp.trace_add("write", self.mode)

    def mode(self, *_):
        self.button.configure(text="生成 BMP（GT + LP）" if self.lp.get() else "生成 BMP（仅 GT）")

    def model(self, var, path):
        model = GTModel(path) if var is self.gt else load_lp(path)
        if var is self.gt:
            self.lp.set("")
            self.status.set(f"GT {model.mode} · 深度范围 {model.depth_limits[0]:.3f} ～ {model.depth_limits[1]:.3f} μm。请搭配同一工艺的 LP。")
            self.pixel.set("")
        else:
            self.status.set(f"LP {model.kind} · 上限 {model.f_max:g} μm⁻¹。请核对曝光像素，勿填仪器测量步长。")
        if model.pixel_um is not None:
            self.pixel.set(f"{model.pixel_um:g}")
        var.set(path)

    def input(self, name):
        self.source.set(name)
        self.key.set("")
        path = Path(name)
        self.output.set(str(path.with_name(path.stem + "_dose.bmp")))
        self.input_type.set("灰度相位（0～255）" if path.suffix.lower() in IMAGES else "相位（弧度）")

    def prepare(self):
        gt, lp, source = self.gt.get(), self.lp.get(), self.source.get()
        if not gt or not source or not self.output.get():
            raise ValueError("请选择 GT、输入文件和输出文件。")
        path = Path(self.output.get())
        if path.suffix.lower() != ".bmp":
            raise ValueError("请选择 .bmp 格式的输出路径。")
        predict = self.predict.get()
        existing = [f for f in [path, *(prediction_paths(path) if predict else [])] if f.exists()]
        if existing and not messagebox.askyesno("确认覆盖", "是否覆盖已有文件？\n"+"\n".join(map(str,existing))):
            return
        mode = MODES[self.input_type.get()]
        args = dict(input_type=mode, lp_file=lp, key=self.key.get().strip(),
                    wavelength_nm=number(self.wavelength,"波长") if "phase" in mode else 650.,
                    refractive_index=number(self.index,"折射率") if "phase" in mode else 1.62,
                    height_offset_um=number(self.offset,"高度偏移") if mode != "depth_um" else 0.,
                    pixel_um=number(self.pixel,"曝光像素尺寸",True) if lp else None,
                    max_gain="auto" if self.gain.get().strip() in (AUTO,"auto") else self.gain.get().strip(),
                    predict=predict)
        def run():
            report = {}
            result = convert_file(gt, source, path, report=report, **args)
            detail, table = "仅 GT，未启用 LP", ""
            if lp:
                detail = (f"GT + LP，选定上限 {report['max_gain']:g} 倍，网格最大增益 {report['peak_gain']:.3g} 倍，"
                          f"剂量 RMSE {report['rmse']:.5f}")
                if report["peak_gain"] == 1:
                    detail += "（本图频率网格无增益，请核对像素尺寸和模型）"
                table = scan_summary(report) + "\n\n"
            msg = (f"{result.shape[1]} × {result.shape[0]}　{detail}\n"
                   f"深度超出 GT 范围 {report['depth_clipped']} 像素，灰度截断 {report['dose_clipped']} 像素。")
            if predict:
                table += "已另存 _depth_um.npy 和 _height_um.npy，均为模型预测，单位 μm。\n"
            return "已生成曝光图", msg, table + str(path)
        return run
