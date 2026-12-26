"""Exposure simulation and optional multi-plane inverse design."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import re
import threading
import tkinter as tk
from tkinter import filedialog,ttk
import numpy as np
from PIL import Image,ImageTk,ImageOps
from optics import Plane,Process,kernel,method,optimize,propagate
from widgets import Page,card,row,label,field,file_row,number,MUTED,TEAL


def planes_for(waves,distances,index):
    def parse(s):
        return [float(v) for v in re.split(r"[,，;；\s]+",s.strip())]
    try:
        w,z = parse(waves),parse(distances)
    except ValueError:
        raise ValueError("波长、传播距离请填写数值，多个值用空格隔开。")
    if len(w)==1:
        w *= len(z)
    if len(z)==1:
        z *= len(w)
    if len(w)!=len(z):
        raise ValueError("请按顺序配对波长和距离，或只填写一个公共值。")
    return [Plane(a,b,index) for a,b in zip(w,z)]


def save_map(folder,name,data,colors):
    if not np.isfinite(data).all():
        raise ValueError("模拟结果无效，请检查参数。")
    np.save(folder/(name+".npy"),data)
    a,b = data.min(),data.max()
    im = Image.fromarray(((data-a)*(255/max(float(b-a),1e-12))).astype(np.uint8))
    ImageOps.colorize(im,*colors).save(folder/(name+".png"))


def simulate(bmp,gt,lp,folder,planes,pitch=None,length=None,targets=(),steps=0,rate=1.,cancel=None):
    with Image.open(bmp) as im:
        if im.format!="BMP" or im.mode!="L":
            raise ValueError("请选择 8 位灰度曝光 BMP，不能使用彩色预览图。")
        dose = np.asarray(im)
    rows,cols = dose.shape
    if length is not None:
        derived = length*1000/cols
        if pitch is not None and not np.isclose(derived,pitch):
            raise ValueError("L 为横向尺寸，应等于列数 × pitch。可留空其中一项。")
        pitch = derived
    if pitch is None or not planes:
        raise ValueError("请填写 pitch 或 L，并指定观测面。")
    proc = Process(gt,lp,dose.shape,pitch)
    root = Path(folder)
    if (root/"simulation.json").exists():
        raise FileExistsError("已有同名模拟结果，请选择新文件夹。")
    history = []
    if steps:
        if len(targets)!=len(planes):
            raise ValueError("按观测面顺序逐行填写目标图片路径，每面一张。")
        images = []
        for path in targets:
            with Image.open(path) as im:
                target = np.asarray(im.convert("L").resize((cols,rows),Image.Resampling.LANCZOS),float)
            if not target.any():
                raise ValueError("目标图不能全黑。")
            images.append(target*(.5/target.mean()))
        dose,history = optimize(proc,dose,planes,images,steps,rate,cancel)
    height = proc.height(dose)
    root.mkdir(exist_ok=True,parents=True)
    metadata = dict(shape=list(dose.shape),pitch_um=pitch,L_mm=cols*pitch/1000,
                    cutoff_um_inv=proc.cutoff,gt_id=proc.gt.gt_id,planes=[],rounded_mse=history,
                    input_bmp=Path(bmp).name,pattern_id=proc.gt.pattern_id)
    if steps:
        metadata["optimization"] = dict(steps=steps,learning_rate=rate,
            targets=[Path(t).name for t in targets],target_mean=.5,
            best_step=int(np.argmin(history)),best_mse=min(history))
    previews = []
    with TemporaryDirectory(dir=root) as tmp:
        dest = Path(tmp)
        if steps:
            Image.fromarray(dose).save(dest/"optimized.bmp")
        save_map(dest,"height_um",height,("#102441","#50e6cc"))
        for i,p in enumerate(planes,1):
            if cancel and cancel.is_set():
                raise ValueError("已停止模拟。")
            phase = height*p.scale
            u = propagate(np.exp(1j*phase),kernel(dose.shape,pitch,p))
            intensity = abs(u)**2
            prefix = f"{i:02d}_"
            save_map(dest,prefix+"phase_rad",phase,("#271649","#ffcf71"))
            save_map(dest,prefix+"intensity",intensity,("black","white"))
            metadata["planes"].append(dict(nm=p.nm,mm=p.mm,n=p.n,method=method(dose.shape,pitch,p),
                                            peak=float(intensity.max())))
            previews.append((f"{i} · {p.nm:g} nm / {p.mm:g} mm · "+method(dose.shape,pitch,p),prefix))
        (dest/"simulation.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
        files = list(dest.iterdir())
        if any((root/path.name).exists() for path in files):
            raise FileExistsError("已有同名模拟结果，请选择新文件夹。")
        for path in files:
            path.rename(root/path.name)
    summary = f"{cols} × {rows} px   ·   高度 {height.min():.4g}～{height.max():.4g} μm   ·   L = {cols*pitch/1000:g} mm"
    if history:
        summary += f"   ·   8 位 MSE {history[0]:.5g} → {min(history):.5g}"
    return root,previews,summary


class SimulationPage(Page):
    def __init__(self,parent):
        super().__init__(parent,"加工与光场","从曝光灰度预测 DOE 高度、相位和传播光强。默认单位振幅平面波，零填充，自动选择 ASM / RSC。")
        self.bmp,self.gt,self.lp,self.out = [tk.StringVar() for _ in range(4)]
        box = card(self,"加工输入")
        for name,var,kind in [("曝光 BMP",self.bmp,"*.bmp"),("GT 模型",self.gt,"*.mat"),
                              ("LP 模型",self.lp,"*.mat"),("输出文件夹",self.out,"folder")]:
            file_row(box,name,var,kind)
        box = card(self,"观测面")
        self.pitch,self.length,self.wave,self.z,self.n = [tk.StringVar(value=v) for v in (".5","","650","10","")]
        line = row(box)
        field(line,"pitch (μm)",self.pitch,6)
        field(line,"L 横宽 (mm)",self.length,6)
        field(line,"折射率 n",self.n,6)
        label(line,"n 留空使用材料色散",12,MUTED).pack(side="left")
        line = row(box)
        field(line,"波长 (nm)",self.wave,18)
        field(line,"距离 z (mm)",self.z,20)
        label(box,"pitch 和 L 可任选一项。多个波长和距离用空格分隔，按顺序配对，单值共用。",12,MUTED).pack(anchor="w")
        self.inverse = tk.BooleanVar()
        self.steps,self.rate = tk.StringVar(value="30"),tk.StringVar(value="1")
        line = row(self)
        ttk.Checkbutton(line,text="优化曝光 BMP",variable=self.inverse,command=self.toggle).pack(side="left")
        label(line,"  关闭时只模拟输入；开启后保留实测模型下 MSE 最低的 8 位曝光图。",12,MUTED).pack(side="left")
        self.options = tk.Frame(self,bg=self["bg"])
        line = row(self.options)
        field(line,"迭代次数",self.steps,6)
        field(line,"学习率（灰度级）",self.rate,6)
        ttk.Button(line,text="追加目标图",command=self.add).pack(side="left")
        label(line,"  按观测面顺序，每行一路径",12,MUTED).pack(side="left")
        self.paths = tk.Text(self.options,height=3,width=42,wrap="none")
        self.paths.pack(fill="x")
        self.footer("运行并保存","建议先用小图验证。大尺寸优化需要较多内存和时间。")
        self.cancel = threading.Event()
        ttk.Button(self.actions,text="停止",command=self.cancel.set).pack(side="right")
        self.results = tk.Frame(self,bg=self["bg"])
        self.results.pack(fill="x")
        self.menu = ttk.Combobox(self.results,state="readonly")
        self.menu.bind("<<ComboboxSelected>>",self.preview)
        self.menu.pack(fill="x")
        self.views = []
        for text in ["预测高度 (μm)","相位 (rad)","相对光强"]:
            frame = tk.Frame(self.results,bg=self["bg"])
            frame.pack(side="left",expand=True)
            label(frame,text,13,TEAL,True).pack()
            im = tk.Label(frame,bg=self["bg"])
            im.pack()
            self.views.append(im)

    def toggle(self):
        if self.inverse.get():
            self.options.pack(before=self.actions,fill="x")
        else:
            self.options.pack_forget()

    def add(self):
        path = filedialog.askopenfilename(filetypes=[("目标光强","*.png *.jpg *.bmp *.tif *.tiff")])
        if path:
            self.paths.insert("end",path+"\n")

    def prepare(self):
        inputs = [v.get().strip() for v in (self.bmp,self.gt,self.lp,self.out)]
        if not all(inputs):
            raise ValueError("请完整选择曝光 BMP、GT、LP 和输出目录。")
        planes = planes_for(self.wave.get(),self.z.get(),number(self.n,"折射率",True))
        pitch,length = number(self.pitch,"pitch",True),number(self.length,"L",True)
        steps,rate = 0,1.
        if self.inverse.get():
            if not self.steps.get().isdigit() or int(self.steps.get())<=0:
                raise ValueError("请输入正整数迭代次数。")
            steps,rate = int(self.steps.get()),number(self.rate,"学习率")
        paths = [t.strip() for t in self.paths.get("1.0","end").splitlines() if t.strip()]
        self.cancel.clear()
        return lambda:simulate(*inputs,planes,pitch,length,paths,steps,rate,self.cancel)

    def finished(self,result):
        self.rootdir,self.items,summary = result
        self.status.set(summary)
        self.menu.configure(values=[name for name,_ in self.items])
        self.menu.current(0)
        self.preview()

    def preview(self,*args):
        prefix = self.items[self.menu.current()][1]
        for view,name in zip(self.views,["height_um",prefix+"phase_rad",prefix+"intensity"]):
            with Image.open(self.rootdir/(name+".png")) as im:
                im.thumbnail((220,190))
                view.photo = ImageTk.PhotoImage(im)
                view.configure(image=view.photo)
