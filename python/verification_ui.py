"""Read-only dose replay. No optimizer, SSH connection or second compensation."""
import json
from pathlib import Path
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from losses import Loss
from simulation_ui import describe, planes_for, simulate, linewidth_controls, linewidth
from widgets import BG, CARD, MUTED, TEAL, Page, card, field, file_row, label, number, row


class Verification(Page):
    def __init__(self, owner):
        window = tk.Toplevel(owner)
        window.title("GTLP Studio  ·  验证 Dose")
        window.geometry(f"960x{min(815,window.winfo_screenheight()-50)}")
        window.minsize(892,640)
        window.configure(bg=BG)
        super().__init__(window,"验证 Dose","只读本机复算  /  曝光灰度 → LP → GT → 高度 → 相位 → 光强")
        self.pack(fill="both",expand=True)
        window.protocol("WM_DELETE_WINDOW",self.close)
        self.cancel = threading.Event()
        self.tabs = ttk.Notebook(self)

        setup,options,results = [tk.Frame(self.tabs,bg=BG) for _ in range(3)]
        for frame,name in zip((setup,options,results),("1   剂量与标定","2   光路与目标","3   验证结果")):
            self.tabs.add(frame,text=name)
        setup,options,results = map(self.scroll_body,(setup,options,results))
        self.tabs.tab(2,state="disabled")
        self.bmp,self.gt,self.lp = [tk.StringVar(value=v.get()) for v in (owner.bmp,owner.gt,owner.lp)]
        self.out = tk.StringVar()
        self.pitch,self.length,self.wave,self.z,self.index = [
            tk.StringVar(value=v.get()) for v in (owner.pitch,owner.length,owner.wave,owner.z,owner.n)]
        self.d1 = tk.StringVar(value=owner.d1.get() if owner.source.get()!="平面波" else "")
        self.product = tk.BooleanVar(value=owner.product.get())
        self.repeat,self.arrays = tk.BooleanVar(),tk.BooleanVar()
        self.mean = tk.StringVar(value="50")
        box = card(setup,"读取一张已有的 8 位曝光图")
        for name,var,kind in [("Dose",self.bmp,"*.bmp *.npy"),("GT 模型",self.gt,"*.mat"),
                              ("LP 模型",self.lp,"*.mat"),("新输出目录",self.out,"folder")]:
            file_row(box,name,var,kind)
        line = row(box)
        ttk.Button(line,text="载入 2 mm 百家姓案例…",command=self.example).pack(side="left")
        label(line,"  选择解压包内 single 或 dual 下的 BMP，自动匹配标定和目标。",12,MUTED).pack(side="left")
        box = card(setup,"实际曝光网格")
        line = row(box)
        field(line,"曝光 pitch (μm)",self.pitch,7)
        field(line,"L 横宽 (mm)",self.length,7)
        ttk.Checkbutton(line,text="将输入像素复制成 2×2",variable=self.repeat).pack(side="left")
        label(box,"已是 4000² 曝光图请勿复制。2000² 设计图勾选一次，两者均填 0.5 μm 和 2 mm。",
              12,TEAL).pack(anchor="w")
        ttk.Checkbutton(box,text="另存全分辨率 NPY（4000² 六面约 1.2 GB，默认只保存预览和数值报告）",
                        variable=self.arrays).pack(anchor="w",pady=(7,0))
        box = card(options,"照明与观测面")
        line = row(box)
        field(line,"波长 (nm)",self.wave,18)
        field(line,"传播距离 (mm)",self.z,14)
        ttk.Checkbutton(line,text="全部组合",variable=self.product).pack(side="left")
        linewidth_controls(self,box)
        self.fwhm.set(owner.fwhm.get())
        self.jitter.set(owner.jitter.get())
        line = row(box)
        field(line,"点源距离 (mm)",self.d1,9)
        field(line,"折射率",self.index,7)
        field(line,"目标均值 (%)",self.mean,6)
        label(box,"点源距离留空为平面波，折射率留空为内置色散。多个数值用空格分开。",12,MUTED).pack(anchor="w")
        box = card(options,"可选目标图   /   按下表顺序每面一张，全部留空仅预测")
        line = row(box)
        ttk.Button(line,text="追加目标…",command=self.add).pack(side="left")
        ttk.Button(line,text="清空",command=self.clear).pack(side="left",padx=6)
        self.count = label(line,size=12,color=TEAL)
        self.count.pack(side="left")
        self.targets = []
        self.table = tk.Listbox(box,height=6,bd=0,highlightthickness=0,bg="#f2f6fa")
        bar = ttk.Scrollbar(box,command=self.table.yview)
        self.table.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y")
        self.table.pack(side="left",expand=True,fill="x")
        for var in (self.wave,self.z,self.d1,self.product,self.jitter,self.fwhm):
            var.trace_add("write",self.refresh)
        self.refresh()
        box = card(results,"从 8 位灰度重新计算")
        self.details = label(box,size=13,wraplength=790,justify="left")
        self.details.pack(anchor="w",pady=(0,10))
        self.menu = ttk.Combobox(box,state="readonly")
        self.menu.pack(fill="x")
        self.menu.bind("<<ComboboxSelected>>",self.preview)
        self.scores = label(box,size=13,color=TEAL,wraplength=790,justify="left")
        self.scores.pack(anchor="w",pady=10)
        self.views = []
        for title in ("预测高度 (μm)","调制相位 (rad)","观测面光强"):
            panel = tk.Frame(box,bg=CARD)
            panel.pack(side="left",expand=True)
            label(panel,title,13,bold=True).pack(pady=5)
            view = tk.Label(panel,bg=CARD)
            view.pack()
            self.views.append(view)
        label(results,"预览各自拉伸。请用 simulation.json 查看逐面误差，定量分析可勾选 NPY。",12,MUTED).pack(anchor="w")
        self.footer("开始验证","输入灰度 BMP 或二维 uint8 NPY，不做优化或逆补偿。")
        self.stop = ttk.Button(self.actions,text="停止",command=self.cancel.set,state="disabled")
        self.stop.pack(side="right")
        self.tabs.pack(fill="both",expand=True,pady=(6,0))

    @staticmethod
    def scroll_body(tab):
        canvas = tk.Canvas(tab,bg=BG,highlightthickness=0,height=320)
        scrollbar = ttk.Scrollbar(tab,command=canvas.yview)
        scrollbar.pack(side="right",fill="y")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(fill="both",expand=True)
        body = tk.Frame(canvas,bg=BG,pady=8)
        item = canvas.create_window(0,0,window=body,anchor="nw")
        canvas.bind("<Configure>",lambda e:canvas.itemconfigure(item,width=e.width))
        body.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        return body

    def close(self):
        if self.busy:
            self.status.set("请等待本次复算完成，或点击停止。")
        else:
            self.winfo_toplevel().destroy()

    def example(self):
        path = filedialog.askopenfilename(parent=self,title="选择 2 mm 案例中的 BMP",filetypes=[("Dose","*.bmp")])
        if path:
            try:
                self.load_case(Path(path))
            except ValueError as exc:
                messagebox.showerror("无法载入",str(exc),parent=self)

    def load_case(self,path):
        case = path.parent.name
        if case not in ("single","dual") or path.name not in ("design_1um.bmp","dose_0p5um.bmp"):
            raise ValueError("请选择 single 或 dual 文件夹中的 design_1um.bmp 或 dose_0p5um.bmp。")
        base = path.parents[2]
        gt,lp = base/"calibration/GT.mat",base/"calibration/LP.mat"
        order = (1,2,3) if case=="single" else (1,4,2,5,3,6)
        targets = [base/"targets"/f"{i:02d}_{'赵钱孙李周吴'[i-1]}.png" for i in order]
        if not all(f.is_file() for f in [gt,lp,path,*targets]):
            raise ValueError("请先解压完整 2 mm 案例包，保留 calibration、targets 和 2mm 的相对位置。")
        self.bmp.set(str(path))
        self.gt.set(str(gt))
        self.lp.set(str(lp))
        self.out.set("")
        self.pitch.set("0.5")
        self.length.set("2")
        self.repeat.set(path.name=="design_1um.bmp")
        self.jitter.set(False)
        self.wave.set("650 520 450")
        self.z.set("30" if case=="single" else "30 50")
        self.index.set("")
        self.d1.set("")
        self.product.set(True)
        self.mean.set("50")
        self.targets = list(map(str,targets))
        self.refresh()
        self.status.set("已载入 2 mm 案例，请选新输出目录。可在第二页核对观测面和目标。")

    def planes(self):
        return planes_for(self.wave.get(),self.z.get(),number(self.index,"折射率",True),
                          self.d1.get().strip() or None,self.product.get(),linewidth(self))

    def clear(self):
        self.targets.clear()
        self.refresh()

    def add(self):
        self.targets.extend(filedialog.askopenfilenames(parent=self,filetypes=[("目标图","*.png *.jpg *.bmp *.tif *.npy")]))
        self.refresh()

    def refresh(self,*_):
        self.table.delete(0,"end")
        try:
            shots = self.planes()
        except ValueError as exc:
            self.count.configure(text=str(exc))
            return
        self.count.configure(text=f"{len(shots)} 个观测面   ·   {len(self.targets)} 张目标图")
        for i in range(max(len(shots),len(self.targets))):
            title = describe(shots[i]) if i<len(shots) else "多余目标"
            path = Path(self.targets[i]).name if i<len(self.targets) else "—"
            self.table.insert("end",f"  {i+1:02d}     {title}      {path}")

    def prepare(self):
        inputs = [v.get().strip() for v in (self.bmp,self.gt,self.lp,self.out)]
        if not all(inputs):
            self.tabs.select(0)
            raise ValueError("请先选择 Dose、标定模型和新输出目录。")
        planes = self.planes()
        if self.targets and len(self.targets)!=len(planes):
            self.tabs.select(1)
            raise ValueError("目标图数量不匹配，请补齐或清空。")
        args = dict(pitch=number(self.pitch,"曝光 pitch",True),length=number(self.length,"L",True),
                    criterion=Loss(target_mean=number(self.mean,"目标均值")/100),targets=list(self.targets),
                    repeat=2 if self.repeat.get() else 1,arrays=self.arrays.get(),verify=True)
        self.tabs.select(0)
        self.tabs.tab(2,state="disabled")
        self.cancel.clear()
        self.note = "正在通过 LP 和 GT 预测加工高度…"
        self.stop.state(["!disabled"])
        return lambda:simulate(*inputs,planes,cancel=self.cancel,progress=lambda s:setattr(self,"note",s),**args)

    def error(self,exc):
        self.stop.state(["disabled"])
        if self.cancel.is_set():
            self.status.set("验证已停止。")
        else:
            super().error(exc)

    def finished(self,result):
        self.stop.state(["disabled"])
        self.folder,self.items,summary = result
        self.report = json.loads((self.folder/"simulation.json").read_text(encoding="utf8"))
        v = self.report["verification"]
        rate = v["blocks_equal"]
        match = "尺寸为奇数" if rate is None else f"{rate:.5%}"
        text = f"灰度 {v['dose_min']}～{v['dose_max']}    ·    2×2 完全一致的块占比 {match}"
        if "mean_mse" in v:
            text += f"    ·    平均 MSE {v['mean_mse']:.6g}"
        self.details.configure(text=text)
        self.menu.configure(values=[s for s,_ in self.items])
        self.menu.current(0)
        self.preview()
        self.status.set(summary)
        self.tabs.tab(2,state="normal")
        self.tabs.select(2)

    def preview(self,*_):
        i = self.menu.current()
        if i<0:
            return
        m = self.report["planes"][i]
        text = f"峰值 {m['peak']:.5g}"
        if "target" in m:
            corr = "无定义" if m["pearson"] is None else f"{m['pearson']:.4f}"
            text += f"   ·   {m['target']}   ·   MSE {m['mse']:.5g}   ·   相关系数 {corr}   ·   区域能量 {m['energy']:.2%}"
        self.scores.configure(text=text)
        for label_,key in zip(self.views,("height_um","phase_rad","intensity")):
            path = self.folder/((self.items[i][1] if key!="height_um" else "")+key+".png")
            with Image.open(path) as image:
                image.thumbnail((240,225))
                label_.photo = ImageTk.PhotoImage(image)
                label_.configure(image=label_.photo)
