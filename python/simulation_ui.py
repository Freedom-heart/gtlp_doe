"""Exposure simulation and optional multi-plane inverse design."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import hashlib
import csv
import itertools
from dataclasses import asdict
import re
import threading
import tkinter as tk
from tkinter import filedialog,ttk
import numpy as np
from PIL import Image,ImageTk,ImageOps
from optics import Plane,Ideal,Process,method,optimize,spectrum,spectral_intensity,sampled_planes
from ssh_ui import RemotePanel
from losses import Loss,PRESETS
from live_ui import Monitor
from widgets import BG,CARD,NAV,font,EDGE,Page,card,row,label,field,file_row,number,MUTED,TEAL


def planes_for(waves,distances,index,sources=None,product=False,fwhm=0.):
    def parse(s):
        return [float(v) for v in re.split(r"[,，;；\s]+",s.strip())]
    try:
        w,z = parse(waves),parse(distances)
        d = [None] if sources is None else parse(sources)
    except ValueError:
        raise ValueError("波长和距离请填数值，多个值用空格隔开。")
    if product:
        return [Plane(a,b,index,c,fwhm) for a,c,b in itertools.product(w,d,z)]
    count = max(map(len,(w,d,z)))
    if any(len(v) not in (1,count) for v in (w,d,z)):
        raise ValueError("配对模式下各栏数量应相同，单值可共用。需要交叉组合时请选择全部组合。")
    return [Plane(w[i%len(w)],z[i%len(z)],index,d[i%len(d)],fwhm) for i in range(count)]


def describe(p):
    source = "平面波" if p.source_mm is None else f"d₁ {p.source_mm:g} mm"
    band = f" ± {p.fwhm/2:g}" if p.fwhm else ""
    return f"{p.nm:g}{band} nm · {source} · d₂ {p.mm:g} mm"


def save_map(folder,name,data,colors,arrays=True):
    if not np.isfinite(data).all():
        raise ValueError("模拟结果无效，请检查参数。")
    if arrays:
        np.save(folder/(name+".npy"),data)
    a,b = data.min(),data.max()
    im = Image.fromarray(((data-a)*(255/max(float(b-a),1e-12))).astype(np.uint8))
    if not arrays:
        im.thumbnail((1024,1024),Image.Resampling.LANCZOS)
    ImageOps.colorize(im,*colors).save(folder/(name+".png"))


def read_dose(path):
    """Never rescale, recolor or silently quantize the user's exposure."""
    if Path(path).suffix.lower()==".npy":
        dose = np.load(path,allow_pickle=False)
        if dose.ndim!=2 or dose.dtype!=np.uint8 or min(dose.shape)<2:
            raise ValueError("剂量 NPY 需要二维 uint8 灰度数组。")
        return dose
    with Image.open(path) as im:
        if im.format!="BMP" or im.mode!="L" or min(im.size)<2:
            raise ValueError("请选择 8 位灰度曝光 BMP，不能使用彩色预览图。")
        return np.array(im)


def block_match(dose):
    """Fraction of aligned 2x2 blocks with four identical values."""
    if any(n%2 for n in dose.shape):
        return None
    a = dose[::2,::2]
    return float(np.mean((a==dose[::2,1::2]) & (a==dose[1::2,::2]) & (a==dose[1::2,1::2])))


def read_target(path,size):
    if Path(path).suffix.lower()==".npy":
        a = np.load(path,allow_pickle=False)
        if (a.ndim!=2 or a.dtype.kind not in "fiu" or not a.size or
                not np.isfinite(a).all() or a.min()<0 or a.max()==0):
            raise ValueError("目标 NPY 应为二维、非负、有限且非全黑的光强。")
        a = a.astype(float)
        if a.shape==size[::-1]:
            return a
        image = Image.fromarray((a/a.max()).astype(np.float32))
        return np.maximum(np.asarray(image.resize(size,Image.Resampling.LANCZOS)),0.)
    with Image.open(path) as im:
        return np.asarray(im.convert("L").resize(size,Image.Resampling.LANCZOS))


def linewidth_controls(owner,box):
    owner.jitter = tk.BooleanVar(value=False)
    owner.fwhm = tk.StringVar(value="20")
    line = row(box)
    ttk.Checkbutton(line,text="波长扰动",variable=owner.jitter).pack(side="left",padx=(0,10))
    entry = field(line,"FWHM (nm)",owner.fwhm,6)
    label(line,"范围 ±FWHM/2，输出平均光强和中心波长相位",12,MUTED).pack(side="left")
    def update(*_):
        entry.configure(state="normal" if owner.jitter.get() else "disabled")
    owner.jitter.trace_add("write",update)
    update()


def linewidth(owner):
    if not owner.jitter.get():
        return 0.
    width = number(owner.fwhm,"FWHM")
    if not np.isfinite(width) or width<=0:
        raise ValueError("请填写正数 FWHM，单位 nm。")
    return width


def verify_metrics(intensity,path,mean):
    rows,cols = intensity.shape
    target = read_target(path,(cols,rows))
    if not target.any():
        raise ValueError("目标图不能全黑。")
    # Accumulate in strips to avoid keeping multiple full floating target arrays.
    scale = mean/target.mean()
    avg = intensity.mean(dtype=float)
    err = norm = xx = yy = xy = bright = 0.
    for first in range(0,rows,128):
        sl = slice(first,first+128)
        t = target[sl]*scale
        y = intensity[sl].astype(float)
        err += np.sum((y-t)**2)
        norm += np.sum(t*t)
        xx += np.sum((t-mean)**2)
        yy += np.sum((y-avg)**2)
        xy += np.sum((t-mean)*(y-avg))
        bright += y[t>mean].sum()
    pearson = float(xy/np.sqrt(xx*yy)) if xx>1e-20 and yy>1e-20 else None
    return dict(target=Path(path).name,mse=float(err/target.size),rrmsd=float(np.sqrt(err/norm)),
                pearson=pearson,energy=float(bright/target.size),total=float(avg))


def simulate(bmp,gt,lp,folder,planes,pitch=None,length=None,targets=(),steps=0,rate=1.,cancel=None,
             ideal_size=None,login=None,progress=None,criterion=Loss(),monitor=None,interval=5,
             *,verify=False,repeat=1,arrays=True,height_bounds=None):
    jitter = any(p.fwhm for p in planes)
    ideal = ideal_size is not None
    if verify and (steps or ideal or login):
        raise ValueError("剂量验证只做本机前向预测，不执行优化。")
    if repeat not in (1,2) or (not verify and (repeat!=1 or not arrays)):
        raise ValueError("仅剂量验证支持复制像素或精简输出。")
    if verify and targets and len(targets)!=len(planes):
        raise ValueError("请按观测面顺序每面提供一张目标，或清空全部目标。")
    if ideal:
        if not steps or not 2<=ideal_size<=16000:
            raise ValueError("理想设计需要目标图和 2～16000 的网格边长。")
        rows = cols = ideal_size
        dose = None
    else:
        dose = read_dose(bmp)
        if repeat==2:
            dose = dose.repeat(2,0).repeat(2,1)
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
    if root.exists() and not root.is_dir():
        raise ValueError("输出位置必须是文件夹。")
    names = ["height_um.npy","height_um.png","simulation.json"]
    if steps:
        names += ["loss.csv","phase_650nm.npy" if ideal else "optimized.bmp"]
    names += [f"{i:02d}_{kind}.{ext}" for i in range(1,len(planes)+1)
              for kind in ("phase_rad","intensity") for ext in ("png","npy")]
    if any((root/name).exists() for name in names):
        raise FileExistsError("已有同名模拟结果，请选择新文件夹。")
    history = []
    if steps:
        if interval<1:
            raise ValueError("相位预览间隔须至少为 1 步。")
        if steps<1 or not np.isfinite(rate) or rate<=0:
            raise ValueError("优化迭代次数和学习率必须为正。")
        if len(targets)!=len(planes):
            raise ValueError("按观测面顺序逐行填写目标图片路径，每面一张。")
        images = []
        for path in targets:
            target = read_target(path,(cols,rows)).astype(float)
            if not target.any():
                raise ValueError("目标图不能全黑。")
            if "energy" in criterion.names and np.ptp(target)==0:
                raise ValueError("目标图为均匀亮度，无法划分目标能量区域。请换图或使用 MSE。")
            images.append(target*(criterion.target_mean/target.mean()))
        if ideal:
            dose = np.full((rows,cols),np.pi)
        if login:
            from remote import remote_optimize
            dose,history,device = remote_optimize(login,proc,dose,planes,images,steps,rate,cancel,progress,criterion,monitor,interval,height_bounds)
        else:
            dose,history = optimize(proc,dose,planes,images,steps,rate,cancel,progress,criterion,monitor,interval,height_bounds)
        if not ideal:
            # Quantize once. All exported maps and metrics use these exact BMP pixels.
            dose=np.rint(dose).astype(np.uint8)
    height = proc.height(dose)
    if height_bounds is not None:
        if ideal or not steps: raise ValueError('仅支持实测直写优化的高度约束。')
        from optics import height_report,height_window
        limits=height_window(proc,height_bounds)
        if dose.min()<limits[0] or dose.max()>limits[1]:
            raise ValueError("返回的 Dose 超出灰度约束，请检查求解器版本。")
        report=height_report(height,height_bounds)
    root.mkdir(exist_ok=True,parents=True)
    metadata = dict(shape=list(dose.shape),pitch_um=pitch,L_mm=cols*pitch/1000,
                    planes=[],device=device,mode="ideal" if ideal else "exposure")
    if ideal:
        metadata.update(reference_nm=650)
    else:
        metadata.update(cutoff_um_inv=proc.cutoff,gt_id=proc.gt.gt_id,
                        input_bmp=Path(bmp).name,pattern_id=proc.gt.pattern_id)
    if verify:
        metadata["verification"] = dict(repeat=repeat,input_pitch_um=pitch*repeat,
            blocks_equal=block_match(dose),dose_min=int(dose.min()),dose_max=int(dose.max()),
            exposure_sha256=hashlib.sha256(dose.tobytes()).hexdigest(),
            height_min_um=float(height.min()),height_max_um=float(height.max()),
            arrays=arrays,target_mean=criterion.target_mean if targets else None)
    if steps:
        if criterion.mode=="MSE":
            metadata["phase_mse" if ideal else "float_mse"] = history
        metadata["optimization"] = dict(steps=steps,learning_rate=rate,mode=criterion.mode,
            expression=criterion.expression,energy_goal=criterion.goal,preview_interval=interval,
            loss_history=history,final_loss=history[-1],loss_domain="phase" if ideal else "float_gray",
            targets=[Path(t).name for t in targets],target_mean=criterion.target_mean,
            export_step=steps,selection="last")
        if height_bounds is not None:
            metadata["optimization"].update(height_bounds_um=list(height_bounds),
                dose_bounds=list(limits),**report)
        if criterion.mode=="MSE":
            metadata["optimization"]["final_mse"] = history[-1]
        if jitter:
            metadata["optimization"]["seed"] = 1227
    previews = []
    with TemporaryDirectory(dir=root) as tmp:
        dest = Path(tmp)
        if ideal:
            np.save(dest/"phase_650nm.npy",dose)
        elif steps:
            Image.fromarray(dose).save(dest/"optimized.bmp")
        if steps:
            with (dest/"loss.csv").open("w",encoding="utf-8-sig",newline="") as f:
                writer = csv.writer(f)
                if jitter:
                    writer.writerow(["step","loss"]+[f"nm_{k+1}" for k in range(len(planes))])
                    rng = np.random.default_rng(1227)
                    for k,value in enumerate(history):
                        writer.writerow([k,value]+[q.nm for q in sampled_planes(planes,rng)])
                else:
                    writer.writerow(["step","loss"])
                    writer.writerows(enumerate(history))
        save_map(dest,"height_um",height,("#102441","#50e6cc"),arrays)
        for i,p in enumerate(planes,1):
            if cancel and cancel.is_set():
                raise ValueError("已停止模拟。")
            phase = height*p.scale
            if progress:
                progress(f"正在复算观测面 {i}/{len(planes)} · {describe(p)}")
            intensity = spectral_intensity(height,pitch,p,cancel)
            prefix = f"{i:02d}_"
            save_map(dest,prefix+"phase_rad",phase,("#271649","#ffcf71"),arrays)
            save_map(dest,prefix+"intensity",intensity,("black","white"),arrays)
            metrics = dict(**asdict(p),n=p.n,method=method(dose.shape,pitch,p),peak=float(intensity.max()))
            if steps:
                target = images[i-1]
                metrics.update(target=Path(targets[i-1]).name,**criterion.numpy(intensity,target,False,True))
            elif verify and targets:
                metrics.update(verify_metrics(intensity,targets[i-1],criterion.target_mean))
            if p.fwhm:
                metrics["spectrum_nm_weight"] = [[q.nm,w] for q,w in spectrum(p)]
                metrics["phase_nm"] = p.nm
            del phase,intensity
            metadata["planes"].append(metrics)
            previews.append((f"{i} · {describe(p)} · "+metrics["method"],prefix))
        if verify and targets:
            metadata["verification"]["mean_mse"] = float(np.mean([m["mse"] for m in metadata["planes"]]))
        if steps:
            verified = float(np.mean([m["loss"] for m in metadata["planes"]]))
            metadata["optimization"]["verified_loss"] = verified
            metadata["optimization"]["verified_mse"] = float(np.mean([m["mse"] for m in metadata["planes"]]))
            if not ideal and not jitter:
                metadata["optimization"]["quantization_delta"] = verified - history[-1]
        (dest/"simulation.json").write_text(json.dumps(metadata,indent=2,ensure_ascii=False,allow_nan=False),encoding="utf-8")
        files = list(dest.iterdir())
        if any((root/path.name).exists() for path in files):
            raise FileExistsError("已有同名模拟结果，请选择新文件夹。")
        if cancel and cancel.is_set():
            raise InterruptedError("已停止，未写入结果。")
        for path in files:
            path.rename(root/path.name)
    summary = f"{cols} × {rows} px   ·   高度 {height.min():.4g}～{height.max():.4g} μm   ·   L = {cols*pitch/1000:g} mm"
    if history and jitter:
        summary = f"导出第 {steps} 步 · 光谱平均光强 {criterion.mode} {verified:.6g}"
    elif history:
        if ideal:
            summary += f"   ·   相位设计 {criterion.mode} {history[0]:.5g} → {verified:.5g}"
        else:
            summary = (f"{cols} × {rows} px · {criterion.mode} 初始 {history[0]:.5g} → 末步浮点 {history[-1]:.5g}"
                       f" → 8 位 {verified:.5g}（Δ {verified-history[-1]:+.3g}）")
    if height_bounds is not None:
        flag='通过' if report['height_passed'] else f"越界 {report['outside_pixels']} px ({report['outside_fraction']:.4%})"
        summary=f'Dose {limits[0]}–{limits[1]} · 高度 {height.min():.5g}–{height.max():.5g} μm · {flag}'
    return root,previews,summary


class SimulationPage(Page):
    def __init__(self,parent):
        super().__init__(parent,"加工与光场","多波长、多平面 DOE 设计与直写预测")
        nav = row(self,(0,14))
        self.panels = [tk.Frame(self,bg=BG) for _ in range(5)]
        self.tabs = []
        for i,title in enumerate(["光学设置","目标与损失","计算设备","迭代监视","模拟结果"]):
            nav.columnconfigure(i,weight=1,uniform="tab")
            btn = tk.Button(nav,text=title,font=font(14,"bold"),cursor="hand2",bg=CARD,fg=MUTED,
                            activebackground="#d6f4ed",activeforeground=TEAL,relief="flat",borderwidth=0,
                            pady=9,command=lambda n=i:self.section(n))
            btn.grid(row=0,column=i,padx=(0,3),sticky="ew")
            self.tabs.append(btn)
        setup,self.options,compute,tracking,self.results = self.panels
        self.bmp,self.gt,self.lp,self.out = [tk.StringVar() for _ in range(4)]
        self.ideal = tk.BooleanVar()
        self.size = tk.StringVar(value="3000")
        mode_line = line = row(setup,(0,12))
        ttk.Radiobutton(line,text="实测 GT / LP 直写",variable=self.ideal,value=False,command=self.change_mode).pack(side="left")
        ttk.Radiobutton(line,text="理想相位设计",variable=self.ideal,value=True,command=self.change_mode).pack(side="left",padx=16)
        self.verifier = None
        ttk.Button(mode_line,text="验证 Dose…",command=self.open_verifier).pack(side="right",padx=8)
        self.inputs = box = card(setup,"输入与保存")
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
        box = card(setup,"采样与照明")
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
        linewidth_controls(self,box)
        line = row(box)
        ttk.Checkbutton(line,text="全部组合",variable=self.product).pack(side="left")
        label(line,"  默认逐项配对，单值共用。多值用空格分隔。pitch 和 L 可任选一项。",12,MUTED).pack(side="left")
        self.plan = label(box,size=12,color=TEAL,justify="left",wraplength=735)
        self.plan.pack(anchor="w")
        for v in (self.source,self.wave,self.z,self.d1,self.product,self.jitter,self.fwhm):
            v.trace_add("write",self.recipe)
        self.recipe()
        self.inverse = tk.BooleanVar()
        self.steps,self.rate = tk.StringVar(value="30"),tk.StringVar(value="1")
        self.check = ttk.Checkbutton(mode_line,text="优化曝光 BMP",variable=self.inverse,command=self.toggle)
        self.check.pack(side="right")

        self.mode = tk.StringVar(value="MSE")
        self.expression = tk.StringVar(value=PRESETS["自定义"])
        self.goal = tk.StringVar(value="50")
        self.energy = tk.StringVar(value="50")
        self.interval = tk.StringVar(value="5")
        targetbox = card(self.options,"目标光强")
        line = row(targetbox)
        ttk.Button(line,text="追加目标图",command=self.add).pack(side="left")
        ttk.Button(line,text="清空",command=lambda:self.paths.delete("1.0","end")).pack(side="left",padx=8)
        self.count = label(line,size=13,color=TEAL,bold=True)
        self.count.pack(side="right")
        label(line,"按观测面顺序，每行一张图或 NPY",12,MUTED).pack(side="left",padx=6)
        paths_area = row(targetbox,0)
        self.paths = tk.Text(paths_area,height=4,width=42,wrap="none",bg="#f6f9fc",
                             padx=10,pady=6,bd=0,highlightthickness=1,highlightbackground=EDGE,font=font(12))
        vertical = ttk.Scrollbar(paths_area,command=self.paths.yview)
        self.paths.configure(yscrollcommand=vertical.set)
        vertical.pack(side="right",fill="y")
        self.paths.pack(side="left",fill="x",expand=True)
        scroll = ttk.Scrollbar(targetbox,orient="horizontal",command=self.paths.xview)
        scroll.pack(fill="x")
        self.paths.configure(xscrollcommand=scroll.set)
        self.paths.bind("<<Modified>>",self.count_paths)
        self.count_paths()
        options = card(self.options,"优化策略")
        line = row(options)
        field(line,"迭代次数",self.steps,7)
        field(line,"学习率",self.rate,7)
        field(line,"预览间隔（步）",self.interval,6)
        self.bound_enabled=tk.BooleanVar(value=False)
        self.hmin=tk.StringVar(value="1")
        self.hmax=tk.StringVar(value="3")
        line=row(options)
        ttk.Checkbutton(line,text="按高度限 Dose（直写）",variable=self.bound_enabled).pack(side="left")
        field(line,"最低 (μm)",self.hmin,6)
        field(line,"最高 (μm)",self.hmax,6)
        line = row(options)
        label(line,"损失函数",13,MUTED).pack(side="left",padx=(0,8))
        ttk.Combobox(line,textvariable=self.mode,values=list(PRESETS),width=14,state="readonly").pack(side="left",padx=(0,14))
        field(line,"目标均值 (%)",self.energy,5)
        self.goal_entry = field(line,"区域能量 (%)",self.goal,5)
        line = row(options)
        self.formula = field(line,"每面损失",self.expression,48)
        self.help = label(options,size=12,color=MUTED,wraplength=700,justify="left")
        self.help.pack(anchor="w",pady=(5,0))
        self.custom = PRESETS["自定义"]
        self.mode.trace_add("write",self.set_loss)
        self.set_loss()
        self.remote = RemotePanel(compute,lambda:self.busy)
        box = card(compute,"计算说明")
        label(box,"本机使用 CPU。远端运行 PyTorch 优化，回传后在本机复算。纯模拟始终在本机运行。",12,MUTED,wraplength=680,justify="left").pack(anchor="w")
        self.monitor = Monitor(tracking)
        self.determinate = False
        self.note = None
        self.footer("运行并保存","选择输入与保存位置，或切换至理想相位设计。")
        self.cancel = threading.Event()
        self.stop = ttk.Button(self.actions,text="停止",command=self.cancel.set,state="disabled")
        self.stop.pack(side="right")
        self.has_result = False
        self.result_box = card(self.results,"观测面结果")
        self.metrics = label(self.result_box,size=13,color=TEAL,wraplength=680,justify="left")
        self.metrics.pack(anchor="w",pady=(0,8))
        self.toggle()
        self.section(0)
        self.menu = ttk.Combobox(self.result_box,state="readonly")
        self.menu.bind("<<ComboboxSelected>>",self.preview)
        self.menu.pack(fill="x")
        self.views = []
        self.view_titles = []
        for text in ["预测高度 (μm)","相位 (rad)","相对光强"]:
            frame = tk.Frame(self.result_box,bg=CARD)
            frame.pack(side="left",expand=True)
            self.view_titles.append(label(frame,text,13,TEAL,True))
            self.view_titles[-1].pack(pady=12)
            im = tk.Label(frame,bg=CARD)
            im.pack()
            self.views.append(im)

    def open_verifier(self):
        from verification_ui import Verification
        if self.verifier is None or not self.verifier.winfo_exists():
            self.verifier = Verification(self)
        self.verifier.winfo_toplevel().lift()
        return self.verifier

    def change_mode(self):
        if self.ideal.get():
            for r in self.file_rows[:3]:
                r.pack_forget()
            self.grid_size.pack(before=self.file_rows[-1],fill="x")
            self.check.pack_forget()
            self.inverse.set(True)
            self.rate.set("0.02")
        else:
            self.grid_size.pack_forget()
            for r in self.file_rows[:3]:
                r.pack(before=self.file_rows[-1],fill="x",pady=4)
            self.check.pack(side="right")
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
                          self.d1.get() if self.source.get()!="平面波" else None,self.product.get(),linewidth(self))

    def recipe(self,*_):
        try:
            shots = self.planes()
            text = "    ".join(f"{i} · {describe(p)}" for i,p in enumerate(shots,1))
            self.plan.configure(text=f"共 {len(shots)} 面    "+text)
            if hasattr(self,"paths"):
                self.count_paths()
        except ValueError as exc:
            self.plan.configure(text=str(exc))

    def set_loss(self,*args):
        mode = self.mode.get()
        if getattr(self,"previous_mode",None)=="自定义":
            self.custom = self.expression.get()
        self.previous_mode = mode
        self.expression.set(self.custom if mode=="自定义" else PRESETS[mode])
        self.formula.configure(state="normal" if mode=="自定义" else "readonly")
        self.goal_entry.configure(state="normal" if mode in ("目标区域能量","自定义") else "disabled")
        text = {
            "MSE":"最小化预测与目标的逐像素均方误差。目标均值按入射强度的百分比设置。",
            "RRMSD":"相对均方根偏差，按目标图的二范数归一化。各观测面等权。",
            "目标区域能量":"目标区域为高于目标均值的像素。仅约束区域内能量占入射能量的比例，不能保证图形细节。",
            "自定义":"可用 mse、rrmsd、energy（区域能量）、total（全图能量）、goal（区域目标）。支持括号、+ − * / 和 **2，除数须为正常量。"
        }
        self.help.configure(text=text[mode])

    def section(self,index):
        for i,(panel,btn) in enumerate(zip(self.panels,self.tabs)):
            if i!=index:
                panel.pack_forget()
            btn.configure(bg=TEAL if i==index else CARD,fg="white" if i==index else MUTED)
        anchor = self.bar if self.bar.winfo_manager() else self.actions
        self.panels[index].pack(before=anchor,fill="x")
        self.active = index
        if self.winfo_ismapped() and isinstance(self.master,tk.Canvas):
            self.master.yview_moveto(0)

    def count_paths(self,*_):
        if self.paths.edit_modified():
            self.paths.edit_modified(False)
        count = sum(bool(line.strip()) for line in self.paths.get("1.0","end").splitlines())
        try:
            n = len(self.planes())
        except ValueError:
            n = "?"
        self.count.configure(text=f"{count} / {n} 张",fg=TEAL if n==count else "#ac6424")

    def toggle(self):
        opt = self.inverse.get()
        for i in (1,2):
            self.tabs[i].configure(state="normal" if opt else "disabled")
        self.tabs[3].configure(state="normal" if opt or self.monitor.values_list else "disabled")
        self.tabs[4].configure(state="normal" if self.has_result else "disabled")
        self.button.configure(text="开始优化" if opt else "运行并保存")
        if not self.busy:
            self.status.set("在「目标与损失」中添加目标图并设置优化参数。" if opt else "只预测加工效果。勾选「优化曝光 BMP」可设置目标与损失。")

    def update_progress(self):
        if not self.remote.checking:
            self.remote.poll_stage(self.cancel)
        self.monitor.drain()

    def error(self,exc):
        self.stop.state(["disabled"])
        if isinstance(exc,InterruptedError) or self.cancel.is_set():
            self.cancel.clear()
            self.status.set("任务已停止，未保存未完成的设计。")
            return
        super().error(exc)

    def add(self):
        paths = filedialog.askopenfilenames(filetypes=[("目标光强","*.png *.jpg *.bmp *.tif *.tiff *.npy")])
        for path in paths:
            if self.paths.get("1.0","end-1c") and self.paths.get("end-2c","end-1c")!="\n":
                self.paths.insert("end","\n")
            self.paths.insert("end",path+"\n")

    def prepare(self):
        self.cancel.clear()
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
        criterion,interval = Loss(),5
        if steps:
            if len(paths)!=len(planes):
                self.section(1)
                raise ValueError(f"共 {len(planes)} 个观测面，请按顺序添加 {len(planes)} 张目标图。")
            if not self.interval.get().isdigit() or int(self.interval.get())<1:
                raise ValueError("相位预览间隔应为正整数。")
            interval = int(self.interval.get())
            goal = number(self.goal,"区域能量")/100 if self.mode.get() in ("目标区域能量","自定义") else .5
            criterion = Loss(self.mode.get(),self.expression.get(),number(self.energy,"目标均值")/100,goal)
        if ideal and not self.size.get().isdigit():
            raise ValueError("请输入正方形网格边长。")
        size = int(self.size.get()) if ideal else None
        login = self.remote.login() if steps and self.remote.enabled.get() else None
        self.note = ""
        bounds=None
        if steps and self.bound_enabled.get():
            if ideal: raise ValueError("高度范围约束仅适用于实测 GT / LP 直写，请关闭约束或切换模式。")
            bounds=(float(self.hmin.get()),float(self.hmax.get()))
            if not np.isfinite(bounds).all() or not 0<=bounds[0]<bounds[1]:
                raise ValueError("请填写有效的最低、最高高度（μm），最低值须非负且小于最高值。")
        self.determinate = bool(steps)
        self.has_result = False
        self.tabs[4].configure(state="disabled")
        self.stop.state(["!disabled"])
        if steps:
            self.tabs[3].configure(state="normal")
            self.monitor.reset(steps,criterion.mode if ideal else "浮点灰度 · "+criterion.mode,("SSH · "+login.device) if login else "本机 CPU",interval)
            if any(p.fwhm for p in planes):
                self.monitor.info.configure(text="各步随机抽取波长。导出最后一步，按光谱加权复算光强。")
            self.section(3)
        return lambda:simulate(*inputs,planes,pitch,length,paths,steps,rate,self.cancel,size,login,
                               lambda text:setattr(self,"note",text),criterion,self.monitor.receive,interval,height_bounds=bounds)

    def finished(self,result):
        self.rootdir,self.items,summary = result
        self.stop.state(["disabled"])
        self.has_result = True
        self.toggle()
        self.details = json.loads((self.rootdir/"simulation.json").read_text(encoding="utf-8"))
        self.view_titles[0].configure(text="等效高度 (μm)" if self.details["mode"]=="ideal" else "预测高度 (μm)")
        self.status.set(summary)
        audit=self.details.get("optimization",{})
        if audit.get("height_passed") is False:
            from tkinter import messagebox
            messagebox.showwarning("预测高度越界，已保留末步 BMP",
                summary+f"\n低于下限最多 {audit['below_um']:.6g} μm，高于上限最多 {audit['above_um']:.6g} μm。\n请核对后再加工。")
        self.menu.configure(values=[name for name,_ in self.items])
        self.menu.current(0)
        self.preview()
        self.section(4)

    def preview(self,*args):
        i = self.menu.current()
        if i<0:
            return
        prefix = self.items[i][1]
        m = self.details["planes"][i]
        text = f"光强峰值 {m['peak']:.5g}"
        if "loss" in m:
            text = (f"损失 {m['loss']:.5g}    MSE {m['mse']:.5g}    RRMSD {m['rrmsd']:.5g}    "
                    f"区域能量 {m['energy']:.2%}    全图能量 {m['total']:.2%}")
        self.metrics.configure(text=text)
        for view,name in zip(self.views,["height_um",prefix+"phase_rad",prefix+"intensity"]):
            with Image.open(self.rootdir/(name+".png")) as im:
                im.thumbnail((220,190))
                view.photo = ImageTk.PhotoImage(im)
                view.configure(image=view.photo)
