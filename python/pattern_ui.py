"""Use the same validated design for new exposures and existing measurements."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from patterns import Pattern


class PatternDialog(tk.Toplevel):
    def __init__(self, parent, use):
        super().__init__(parent)
        self.title("GTLP 标定图案")
        self.transient(parent)
        self.grab_set()
        self.use = use
        self.line = tk.StringVar(value="1")
        self.pixel = tk.StringVar(value="1")
        self.shortest = tk.StringVar(value="2")
        box = ttk.Frame(self, padding=15)
        box.pack()
        ttk.Label(box, text="最小线宽（μm）").grid(row=0, column=0, sticky="w")
        for i, value in enumerate(("0.5", "1", "2"), 1):
            ttk.Radiobutton(box, text=value, variable=self.line, value=value,
                            command=self.select).grid(row=0, column=i)
        for i,(name,var) in enumerate([("最短周期（μm）", self.shortest), ("曝光像素（μm）", self.pixel)],1):
            ttk.Label(box,text=name).grid(row=i,column=0,sticky="w",pady=4)
            ttk.Entry(box,textvariable=var,width=12).grid(row=i,column=1,columnspan=2,sticky="w")
            var.trace_add("write", self.refresh)
        ttk.Label(box,text="可直接修改上方两项自定义。最短周期至少为两个像素。").grid(row=3,column=0,columnspan=4,sticky="w")
        self.summary = ttk.Label(box, foreground="#15556b",wraplength=510)
        self.summary.grid(row=4,column=0,columnspan=4,pady=10,sticky="w")
        actions = ttk.Frame(box)
        actions.grid(row=5,column=0,columnspan=4)
        for name, action in [("载入 pattern.json",self.load),("仅用于标定",self.apply),
                             ("生成并用于标定",lambda:self.apply(True))]:
            ttk.Button(actions,text=name,command=action).pack(side="left",padx=3)
        self.refresh()

    def select(self):
        self.pixel.set(self.line.get())
        self.shortest.set(f"{2*float(self.line.get()):g}")

    def design(self):
        return Pattern.preset(float(self.line.get()),float(self.pixel.get()),float(self.shortest.get()))

    def refresh(self,*args):
        try:
            plan = self.design()
            self.summary.configure(text="LP 周期（μm）  "+"  ".join(f"{t:g}" for t in plan.periods_um)
                                   +f"\n最高频率  {1/min(plan.periods_um):.5g} μm⁻¹")
        except ValueError as exc:
            self.summary.configure(text=str(exc))

    def load(self):
        path = filedialog.askopenfilename(parent=self,filetypes=[("图案配置","*.json")])
        if path:
            try:
                self.use(Pattern.load(path))
                self.destroy()
            except (ValueError, OSError, TypeError) as exc:
                messagebox.showerror("无法读取图案配置",str(exc),parent=self)

    def apply(self, generate=False):
        try:
            design = self.design()
            if generate:
                folder = filedialog.askdirectory(parent=self,title="选择一个新目录，保存联合图案和参数表")
                if not folder:
                    return
                design.generate(Path(folder))
                messagebox.showinfo("图案已生成", f"{folder}\n请按 {design.pixel_um:g} μm/像素曝光 GTLP.bmp，"
                                    "保留 pattern.json 供标定使用。",parent=self)
            self.use(design)
            self.destroy()
        except (ValueError, OSError, OverflowError) as exc:
            messagebox.showerror("请检查图案参数",str(exc),parent=self)
