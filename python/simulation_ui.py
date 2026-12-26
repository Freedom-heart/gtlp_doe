"""Exposure simulation and optional multi-plane inverse design."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import itertools
from dataclasses import asdict
import re
import threading
import tkinter as tk
from tkinter import filedialog,ttk
import numpy as np
from PIL import Image,ImageTk,ImageOps
from optics import Plane,Ideal,illumination,Process,kernel,method,optimize,propagate
from ssh_ui import RemotePanel
from widgets import Page,card,row,label,field,file_row,number,MUTED,TEAL


def planes_for(waves,distances,index,sources=None,product=False):
    def parse(s):
        return [float(v) for v in re.split(r"[,，;；\s]+",s.strip())]
    try:
        w,z = parse(waves),parse(distances)
        d = [None] if sources is None else parse(sources)
    except ValueError:
        raise ValueError("波长和距离请填数值，多个值用空格隔开。")
    if product:
        return [Plane(a,b,index,c) for a,c,b in itertools.product(w,d,z)]
    count = max(map(len,(w,d,z)))
    if any(len(v) not in (1,count) for v in (w,d,z)):
        raise ValueError("配对模式下各栏数量应相同，单值可共用。需要交叉组合时请选择全部组合。")
    return [Plane(w[i%len(w)],z[i%len(z)],index,d[i%len(d)]) for i in range(count)]


def describe(p):
    source = "平面波" if p.source_mm is None else f"d₁ {p.source_mm:g} mm"
    return f"{p.nm:g} nm · {source} · d₂ {p.mm:g} mm"


def save_map(folder,name,data,colors):
    if not np.isfinite(data).all():
        raise ValueError("模拟结果无效，请检查参数。")
    np.save(folder/(name+".npy"),data)
    a,b = data.min(),data.max()
    im = Image.fromarray(((data-a)*(255/max(float(b-a),1e-12))).astype(np.uint8))
    ImageOps.colorize(im,*colors).save(folder/(name+".png"))


def simulate(bmp,gt,lp,folder,planes,pitch=None,length=None,targets=(),steps=0,rate=1.,cancel=None,
             ideal_size=None,login=None,progress=None):
    ideal = ideal_size is not None
    if ideal:
        if not steps or not 2<=ideal_size<=16000:
            raise ValueError("理想设计需要目标图和 2～16000 的网格边长。")
        rows = cols = ideal_size
        dose = None
    else:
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
    proc = Ideal((rows,cols),pitch,planes[0].index) if ideal else Process(gt,lp,dose.shape,pitch)
    device = "Local CPU"
    root = Path(folder)
    if (root/"simulation.json").exists():
        raise FileExistsError("已有同名模拟结果，请选择新文件夹。")
    history = []
    if steps:
        if steps<1 or not np.isfinite(rate) or rate<=0:
            raise ValueError("优化迭代次数和学习率必须为正。")
        if len(targets)!=len(planes):
            raise ValueError("按观测面顺序逐行填写目标图片路径，每面一张。")
        images = []
        for path in targets:
            with Image.open(path) as im:
                target = np.asarray(im.convert("L").resize((cols,rows),Image.Resampling.LANCZOS),float)
            if not target.any():
                raise ValueError("目标图不能全黑。")
            images.append(target*(.5/target.mean()))
        if ideal:
            dose = np.full((rows,cols),np.pi)
        if login:
            from remote import remote_optimize
            dose,history,device = remote_optimize(login,proc,dose,planes,images,steps,rate,cancel,progress)
        else:
            dose,history = optimize(proc,dose,planes,images,steps,rate,cancel,progress)
    height = proc.height(dose)
    root.mkdir(exist_ok=True,parents=True)
    metadata = dict(shape=list(dose.shape),pitch_um=pitch,L_mm=cols*pitch/1000,
                    planes=[],device=device,mode="ideal" if ideal else "exposure")
    if ideal:
        metadata.update(reference_nm=650,phase_mse=history)
    else:
        metadata.update(cutoff_um_inv=proc.cutoff,gt_id=proc.gt.gt_id,rounded_mse=history,
                        input_bmp=Path(bmp).name,pattern_id=proc.gt.pattern_id)
    if steps:
        metadata["optimization"] = dict(steps=steps,learning_rate=rate,
            targets=[Path(t).name for t in targets],target_mean=.5,
            best_step=int(np.argmin(history)),best_mse=min(history))
    previews = []
    with TemporaryDirectory(dir=root) as tmp:
        dest = Path(tmp)
        if ideal:
            np.save(dest/"phase_650nm.npy",dose)
        elif steps:
            Image.fromarray(dose).save(dest/"optimized.bmp")
        save_map(dest,"height_um",height,("#102441","#50e6cc"))
        for i,p in enumerate(planes,1):
            if cancel and cancel.is_set():
                raise ValueError("已停止模拟。")
            phase = height*p.scale
            if progress:
                progress(f"正在复算观测面 {i}/{len(planes)} · {describe(p)}")
            u = propagate(illumination(dose.shape,pitch,p)*np.exp(1j*phase),kernel(dose.shape,pitch,p))
            intensity = abs(u)**2
            prefix = f"{i:02d}_"
            save_map(dest,prefix+"phase_rad",phase,("#271649","#ffcf71"))
            save_map(dest,prefix+"intensity",intensity,("black","white"))
            metrics = dict(**asdict(p),n=p.n,method=method(dose.shape,pitch,p),peak=float(intensity.max()))
            if steps:
                target = images[i-1]
                mse = float(np.mean((intensity-target)**2))
                metrics.update(target=Path(targets[i-1]).name,mse=mse,
                               rrmsd=float(np.sqrt(mse/np.mean(target**2))))
            metadata["planes"].append(metrics)
            previews.append((f"{i} · {describe(p)} · "+metrics["method"],prefix))
        if steps:
            metadata["optimization"]["verified_mse"] = float(np.mean([m["mse"] for m in metadata["planes"]]))
        (dest/"simulation.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
        files = list(dest.iterdir())
        if any((root/path.name).exists() for path in files):
            raise FileExistsError("已有同名模拟结果，请选择新文件夹。")
        for path in files:
            path.rename(root/path.name)
    summary = f"{cols} × {rows} px   ·   高度 {height.min():.4g}～{height.max():.4g} μm   ·   L = {cols*pitch/1000:g} mm"
    if history:
        title = "相位设计" if ideal else "8 位曝光"
        summary += f"   ·   {title} MSE {history[0]:.5g} → {metadata['optimization']['verified_mse']:.5g}"
    return root,previews,summary


class SimulationPage(Page):
    def __init__(self,parent):
        super().__init__(parent,"加工与光场","从曝光灰度预测 DOE 高度、相位和传播光强。支持多波长、多平面联合优化，或直接设计 650 nm 基准相位。")
        self.bmp,self.gt,self.lp,self.out = [tk.StringVar() for _ in range(4)]
        self.ideal = tk.BooleanVar()
        self.size = tk.StringVar(value="3000")
        line = row(self)
        ttk.Radiobutton(line,text="实测 GT / LP 直写",variable=self.ideal,value=False,command=self.change_mode).pack(side="left")
        ttk.Radiobutton(line,text="理想相位设计",variable=self.ideal,value=True,command=self.change_mode).pack(side="left",padx=16)
        self.inputs = box = card(self,"加工输入")
        self.source = tk.StringVar(value="平面波")
        self.d1 = tk.StringVar(value="100")
        self.product = tk.BooleanVar()
        self.grid_size = row(box)
        field(self.grid_size,"正方形边长 N",self.size,8)
        label(self.grid_size,"从 π 开始，保存 phase_650nm.npy，可交给第三页转换。",12,MUTED).pack(side="left")
        self.grid_size.pack_forget()
        self.file_rows = []

        for name,var,kind in [("曝光 BMP",self.bmp,"*.bmp"),("GT 模型",self.gt,"*.mat"),
                              ("LP 模型",self.lp,"*.mat"),("输出文件夹",self.out,"folder")]:
            file_row(box,name,var,kind)
            self.file_rows.append(box.winfo_children()[-1])
        box = card(self,"观测面")
        self.pitch,self.length,self.wave,self.z,self.n = [tk.StringVar(value=v) for v in (".5","","650","10","")]
        line = row(box)
        field(line,"pitch (μm)",self.pitch,6)
        field(line,"L 横宽 (mm)",self.length,6)
        field(line,"折射率 n",self.n,6)
        label(line,"n 留空使用材料色散",12,MUTED).pack(side="left")
        line = row(box)
        ttk.Combobox(line,textvariable=self.source,values=["平面波","球面波点光源"],state="readonly",width=12).pack(side="left",padx=(0,10))
        self.d1entry = field(line,"光源 → DOE  d₁ (mm)",self.d1,17)
        self.source.trace_add("write",self.show_source)
        self.show_source()
        ttk.Button(line,text="三色点源示例",command=self.point_example).pack(side="left")
        line = row(box)
        field(line,"波长 (nm)",self.wave,18)
        field(line,"DOE → 屏  d₂ (mm)",self.z,18)
        line = row(box)
        ttk.Checkbutton(line,text="全部组合",variable=self.product).pack(side="left")
        label(line,"  默认逐项配对，单值共用。多值用空格分隔。pitch 和 L 可任选一项。",12,MUTED).pack(side="left")
        self.plan = label(box,size=12,color=TEAL,justify="left",wraplength=735)
        self.plan.pack(anchor="w")
        for v in (self.source,self.wave,self.z,self.d1,self.product):
            v.trace_add("write",self.recipe)
        self.recipe()
        self.inverse = tk.BooleanVar()
        self.steps,self.rate = tk.StringVar(value="30"),tk.StringVar(value="1")
        line = row(self)
        self.check = ttk.Checkbutton(line,text="优化曝光 BMP",variable=self.inverse,command=self.toggle)
        self.check.pack(side="left")
        self.checkline = line
        label(line,"  关闭时只模拟输入；开启后保留实测模型下 MSE 最低的 8 位曝光图。",12,MUTED).pack(side="left")
        self.options = tk.Frame(self,bg=self["bg"])
        line = row(self.options)
        field(line,"迭代次数",self.steps,6)
        field(line,"学习率",self.rate,6)
        ttk.Button(line,text="追加目标图",command=self.add).pack(side="left")
        label(line,"  按观测面顺序，每行一路径",12,MUTED).pack(side="left")
        self.paths = tk.Text(self.options,height=3,width=42,wrap="none")
        self.paths.pack(fill="x")
        self.remote = RemotePanel(self.options)
        self.note = None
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

    def change_mode(self):
        if self.ideal.get():
            for r in self.file_rows[:3]:
                r.pack_forget()
            self.grid_size.pack(before=self.file_rows[-1],fill="x")
            self.checkline.pack_forget()
            self.inverse.set(True)
            self.rate.set("0.02")
        else:
            self.grid_size.pack_forget()
            for r in self.file_rows[:3]:
                r.pack(before=self.file_rows[-1],fill="x",pady=4)
            self.checkline.pack(before=self.options if self.options.winfo_manager() else self.actions,fill="x")
            self.inverse.set(False)
            self.rate.set("1")
        self.toggle()

    def show_source(self,*_):
        self.d1entry.configure(state="disabled" if self.source.get()=="平面波" else "normal")

    def point_example(self):
        if self.ideal.get():
            self.size.set("3000")
            self.pitch.set("1")
            self.length.set("3")
        self.source.set("球面波点光源")
        self.wave.set("650 520 450")
        self.d1.set("100")
        self.z.set("100")
        self.n.set("")
        self.product.set(False)

    def planes(self,index=None):
        return planes_for(self.wave.get(),self.z.get(),index,
                          self.d1.get() if self.source.get()!="平面波" else None,self.product.get())

    def recipe(self,*_):
        try:
            shots = self.planes()
            text = "    ".join(f"{i} · {describe(p)}" for i,p in enumerate(shots,1))
            self.plan.configure(text=f"共 {len(shots)} 面    "+text)
        except ValueError as exc:
            self.plan.configure(text=str(exc))

    def toggle(self):
        if self.inverse.get():
            self.options.pack(before=self.actions,fill="x")
        else:
            self.options.pack_forget()

    def add(self):
        paths = filedialog.askopenfilenames(filetypes=[("目标光强","*.png *.jpg *.bmp *.tif *.tiff")])
        for path in paths:
            self.paths.insert("end",path+"\n")

    def prepare(self):
        inputs = [v.get().strip() for v in (self.bmp,self.gt,self.lp,self.out)]
        ideal = self.ideal.get()
        if ideal and not inputs[-1]:
            raise ValueError("请选择输出目录。")
        if not ideal and not all(inputs):
            raise ValueError("请完整选择曝光 BMP、GT、LP 和输出目录。")
        planes = self.planes(number(self.n,"折射率",True))
        pitch,length = number(self.pitch,"pitch",True),number(self.length,"L",True)
        steps,rate = 0,1.
        if self.inverse.get():
            if not self.steps.get().isdigit() or int(self.steps.get())<=0:
                raise ValueError("请输入正整数迭代次数。")
            steps,rate = int(self.steps.get()),number(self.rate,"学习率")
        paths = [t.strip() for t in self.paths.get("1.0","end").splitlines() if t.strip()]
        self.cancel.clear()
        size = int(self.size.get()) if ideal else None
        login = self.remote.login() if steps and self.remote.enabled.get() else None
        self.note = ""
        return lambda:simulate(*inputs,planes,pitch,length,paths,steps,rate,self.cancel,size,login,
                               lambda text:setattr(self,"note",text))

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
