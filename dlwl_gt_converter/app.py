import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from converter import GTModel, convert_file, load_lp


class App:
    def __init__(self, root):
        self.root = root
        self.root.title("图像转换")
        self.root.resizable(False, False)
        self.gt = tk.StringVar()
        self.lp = tk.StringVar()
        self.source = tk.StringVar()
        self.output = tk.StringVar()
        self.key = tk.StringVar()
        self.input_type = tk.StringVar(value="相位（弧度）")
        self.wavelength = tk.StringVar(value="650")
        self.index = tk.StringVar(value="1.62")
        self.offset = tk.StringVar(value="0")
        self.status = tk.StringVar(value="就绪")
        frame = ttk.Frame(root, padding=16)
        frame.grid()
        self.file_row(frame, 0, "GT 文件", self.gt, [("MAT", "*.mat")])
        self.file_row(frame, 1, "LP 文件", self.lp, [("MAT", "*.mat")])
        self.file_row(frame, 2, "输入文件", self.source, [("数据与图像", "*.npy *.npz *.mat *.bmp *.png *.tif *.tiff *.jpg *.jpeg"), ("全部", "*.*")])
        self.save_row(frame, 3, "输出文件", self.output)
        ttk.Label(frame, text="输入类型").grid(row=4, column=0, sticky="w", pady=5)
        types = ["相位（弧度）", "灰度相位", "高度（微米）", "高度（米）", "深度（微米）"]
        ttk.Combobox(frame, textvariable=self.input_type, values=types, state="readonly", width=22).grid(row=4, column=1, sticky="ew", pady=5)
        ttk.Label(frame, text="MAT/NPZ 变量").grid(row=5, column=0, sticky="w", pady=5)
        ttk.Entry(frame, textvariable=self.key, width=42).grid(row=5, column=1, columnspan=2, sticky="ew", pady=5)
        self.value_row(frame, 6, "波长（nm）", self.wavelength)
        self.value_row(frame, 7, "折射率", self.index)
        self.value_row(frame, 8, "高度偏移（微米）", self.offset)
        ttk.Button(frame, text="转换", command=self.convert).grid(row=9, column=0, columnspan=3, sticky="ew", pady=(14, 7))
        ttk.Label(frame, textvariable=self.status).grid(row=10, column=0, columnspan=3, sticky="w")
        frame.columnconfigure(1, weight=1)

    def file_row(self, frame, row, label, variable, filetypes):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Entry(frame, textvariable=variable, width=42).grid(row=row, column=1, sticky="ew", padx=(10, 8), pady=5)
        ttk.Button(frame, text="选择", command=lambda: self.open_file(variable, filetypes)).grid(row=row, column=2, pady=5)

    def save_row(self, frame, row, label, variable):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Entry(frame, textvariable=variable, width=42).grid(row=row, column=1, sticky="ew", padx=(10, 8), pady=5)
        ttk.Button(frame, text="选择", command=lambda: self.save_file(variable)).grid(row=row, column=2, pady=5)

    def value_row(self, frame, row, label, variable):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Entry(frame, textvariable=variable, width=24).grid(row=row, column=1, sticky="w", padx=(10, 8), pady=5)

    def open_file(self, variable, filetypes):
        filename = filedialog.askopenfilename(filetypes=filetypes)
        if filename:
            variable.set(filename)
            if variable is self.gt:
                try:
                    GTModel(filename)
                    self.status.set("GT 已导入")
                except Exception as exc:
                    messagebox.showerror("错误", str(exc))
            if variable is self.lp:
                try:
                    load_lp(filename)
                    self.status.set("LP 已导入")
                except Exception as exc:
                    messagebox.showerror("错误", str(exc))

    def save_file(self, variable):
        filename = filedialog.asksaveasfilename(defaultextension=".bmp", filetypes=[("BMP", "*.bmp")])
        if filename:
            variable.set(filename)

    def convert(self):
        try:
            if not self.gt.get() or not self.source.get() or not self.output.get():
                raise ValueError("请选择 GT、输入文件和输出文件")
            modes = {
                "相位（弧度）": "phase",
                "灰度相位": "gray_phase",
                "高度（微米）": "height_um",
                "高度（米）": "height_m",
                "深度（微米）": "depth_um",
            }
            result = convert_file(
                self.gt.get(),
                self.source.get(),
                self.output.get(),
                modes[self.input_type.get()],
                self.lp.get(),
                self.key.get().strip(),
                float(self.wavelength.get()),
                float(self.index.get()),
                float(self.offset.get()),
            )
            size = f"{result.shape[1]} × {result.shape[0]}"
            self.status.set(f"转换完成  {size}")
            messagebox.showinfo("完成", f"已保存到\n{Path(self.output.get())}")
        except Exception as exc:
            self.status.set("转换失败")
            messagebox.showerror("错误", str(exc))


root = tk.Tk()
App(root)
root.mainloop()
