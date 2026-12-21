"""Modal review of sampled points. A preview cannot be used as approval."""
import tkinter as tk
from tkinter import ttk
import numpy as np
from PIL import ImageTk
from fitting import GT_TYPES, LP_TYPES, fit
from curves import plot
from widgets import label,row,TEAL,MUTED,CARD,INK,font


def review(parent,kind,data):
    prior = parent.grab_current()
    window = FitReview(parent,kind,data)
    parent.wait_window(window)
    if prior is not None and prior.winfo_exists():
        prior.grab_set()
    if window.selection is None:
        raise ValueError("已取消拟合复核，未写入标定文件。")
    return window.selection


class FitReview(tk.Toplevel):
    def __init__(self,parent,kind,data):
        super().__init__(parent,bg=CARD)
        self.kind,self.data,self.selection = kind,data,None
        self.title(kind+" · 检查取样和拟合模型")
        self.transient(parent.winfo_toplevel())
        self.geometry(f"{min(1120,self.winfo_screenwidth()-40)}x{min(820,self.winfo_screenheight()-75)}")
        self.grab_set()
        gt = kind=="GT"
        self.initial = np.ones(len(data["raw_dose"]),bool) if gt else data["valid_mask"].copy()
        self.active = self.initial.copy()
        head = row(self)
        label(head,kind+"   /   拟合复核",19,INK,True).pack(side="left",padx=16)
        label(head,"双击左侧数据行可排除或恢复。更改任意选项后须重新确认。",13,MUTED).pack(side="left")
        self.ok = tk.BooleanVar()
        foot = row(self,10)
        self.submit = ttk.Button(foot,text="确认此模型",style="Run.TButton",command=self.accept,state="disabled")
        self.submit.pack(side="right",padx=14)
        ttk.Button(foot,text="取消",command=self.destroy).pack(side="right")
        ttk.Checkbutton(foot,text="我已检查取样、有效范围和拟合曲线",variable=self.ok,
                        command=self.toggle).pack(side="left",padx=12)
        self.note = label(self,"",13,TEAL,wraplength=930,justify="left")
        self.note.pack(side="bottom",anchor="w",padx=16)
        left = tk.Frame(self,bg=CARD)
        left.pack(side="left",fill="y",padx=12)
        ranges = row(left)
        self.span = []
        label(ranges,"序号范围",13).pack(side="left")
        for n in (1,len(self.active)):
            v = tk.StringVar(value=n)
            self.span.append(v)
            ttk.Entry(ranges,width=4,textvariable=v).pack(side="left",padx=3)
        ttk.Button(ranges,text="重置",width=5,command=self.reset).pack(side="left")
        table = row(left)
        table.pack_configure(expand=True,fill="both")
        titles = ["序号","灰度","深度 μm"] if gt else ["序号","周期 μm","调制度","段 R²"]
        ttk.Style(self).configure("Fit.Treeview",rowheight=26)
        self.table = ttk.Treeview(table,columns=titles,style="Fit.Treeview",show="headings",height=5,selectmode="browse")
        for name,w in zip(titles,[60,78,96,78]):
            self.table.heading(name,text=name)
            self.table.column(name,width=w,anchor="center",stretch=False)
        scroll = ttk.Scrollbar(table,command=self.table.yview)
        scroll.pack(side="right",fill="y")
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(fill="both",expand=True)
        self.table.tag_configure("off",foreground="#b3491d",background="#fff0e8")
        for i in range(len(self.active)):
            self.table.insert("", "end",iid=str(i))
        self.table.bind("<Double-1>",lambda e:self.flip(self.table.identify_row(e.y)))
        ttk.Button(left,text="排除 / 恢复选中点",command=lambda:self.flip(self.table.focus())).pack(fill="x")
        right = tk.Frame(self,bg=CARD)
        right.pack(fill="both",expand=True,padx=10)
        controls = row(right)
        self.names = []
        for caption in (["灰度 → 深度","深度 → 灰度"] if gt else ["MTF 模型"]):
            label(controls,caption,13,INK,True).pack(side="left",padx=6)
            values = GT_TYPES if gt else LP_TYPES
            v = tk.StringVar(value=values[0])
            self.names.append(v)
            ttk.Combobox(controls,textvariable=v,values=values,state="readonly",width=12).pack(side="left")
        self.tabs = tabs = ttk.Notebook(right)
        tabs.pack(expand=True,fill="both")
        graphs = tk.Frame(tabs,bg=CARD)
        tabs.add(graphs,text="模型与误差")
        self.charts = []
        for _ in range(2):
            c=tk.Canvas(graphs,bg=CARD,highlightthickness=0,width=400,height=120)
            c.pack(fill="both",expand=True)
            c.bind("<Configure>",self.paint)
            self.charts.append(c)
        self.raw = tk.Canvas(tabs,bg=CARD,highlightthickness=0,width=400,height=150)
        tabs.add(self.raw,text="去倾斜轮廓" if gt else "深度与 GT 反算灰度")
        self.raw.bind("<Configure>",self.profile)
        self.table.bind("<<TreeviewSelect>>",self.profile)
        if not gt:
            label(left,"在轮廓页选行可放大单段",12,MUTED).pack()
            ttk.Button(left,text="查看全部波段",command=self.clear_band).pack(fill="x")
        for v in self.names+self.span:
            v.trace_add("write",self.update_fit)
        self.update_fit()

    def clear_band(self):
        self.table.selection_remove(*self.table.selection())
        self.profile()

    def profile(self,*_):
        canvas = self.raw
        w,h = canvas.winfo_width(),canvas.winfo_height()
        if w<300 or h<260:return
        canvas.delete("all")
        gt = self.kind=="GT"
        selected = self.table.selection()
        band = None if gt or not selected else int(selected[0])
        height = h if gt else h//2
        self.photos = []
        for i,key in enumerate(["depth_um"] if gt else ["depth_um","dose_trace"]):
            im=plot(self.kind,self.data,True,w,height,band=band,trace=key)
            self.photos.append(ImageTk.PhotoImage(im.resize((w,height))))
            canvas.create_image(0,i*height,anchor="nw",image=self.photos[-1])

    def flip(self,index):
        if index!="":
            self.active[int(index)] ^= True
            self.update_fit()

    def reset(self):
        self.active = self.initial.copy()
        self.span[0].set(1)
        self.span[1].set(len(self.active))
        self.update_fit()

    def update_fit(self,*_):
        self.ok.set(False)
        self.preview = None
        self.submit.state(["disabled"])
        self.mask = self.active.copy()
        for c in self.charts:c.delete("all")
        try:
            lo,hi = [int(v.get()) for v in self.span]
            if not 1<=lo<=hi<=len(self.active):
                raise ValueError("请检查起止序号。")
            self.mask[:lo-1]=False
            self.mask[hi:]=False
            keys = ("raw_dose","raw_depth") if self.kind=="GT" else ("all_periods_um","all_mod","all_fit_r2")
            for i,on in enumerate(self.mask):
                values = [f"{'✓' if on else '×'} {i+1}"]+[f"{self.data[k][i]:.5g}" for k in keys]
                self.table.item(str(i),values=values,tags=() if on else ("off",))
            if self.mask.sum()<2:raise ValueError("有效点不足，请恢复取样。")
            self.models = tuple(v.get() for v in self.names)
            _,curves,limits,errors,notes = fit(self.kind,self.data,self.mask,self.models)
            self.preview = curves,limits,errors
            if np.any(self.mask & ~self.initial):
                notes.append("已重新纳入弱信号，请检查轮廓。")
            self.note.config(fg="#ae4818" if errors else TEAL,
                text=f"采用 {self.mask.sum()}/{len(self.mask)} 点    "+"   ".join(errors+notes))
            self.paint()
        except Exception as exc:
            self.note.config(text=f"无法拟合，请检查范围和模型。{exc}",fg="#ae4818")

    def toggle(self):
        self.submit.state(["!disabled" if self.ok.get() and self.preview and not self.preview[2] else "disabled"])

    def accept(self):
        if self.ok.get() and self.preview and not self.preview[2]:
            self.selection = self.mask.copy(),self.models
            self.destroy()

    def paint(self,*_):
        if not self.preview:return
        curves,bounds,_ = self.preview
        for j,c in enumerate(self.charts):
            gt = self.kind=="GT"
            a,b = bounds[j if gt else 0]
            curve = curves[j if gt else 0]
            x = np.linspace(a,b,700)
            y = curve.fn(x)
            dots = curve.y
            title = ["正向深度 (μm)","反查灰度"][j] if gt else ["归一化 MTF","理论 LP 倍率（未限幅）"][j]
            unit = ("灰度" if j==0 else "深度 (μm)") if gt else "频率 (1/μm)"
            if not gt and j:
                if np.any(y<=0):
                    c.delete("all")
                    c.create_text(20,50,text="MTF 非正，无法计算倍率",anchor="w")
                    continue
                y,dots = 1/y,1/dots
            w,h = c.winfo_width(),c.winfo_height()
            if w<260 or h<100 or not np.isfinite(y).all():continue
            c.delete("all")
            lo,hi = min(0.,dots.min(),y.min()),max(dots.max(),y.max())
            def u(t):return 66+(t-a)*(w-93)/(b-a)
            def v(t):return h-48-(t-lo)*(h-96)/max(hi-lo,1e-10)
            c.create_text(10,19,text=title,anchor="w",fill=INK,font=font(13,"bold"))
            if gt or not j:
                c.create_text(w-12,19,text=curve.metrics(),fill=TEAL,anchor="e",font=font(12))
            for t in np.linspace(lo,hi,4):
                c.create_line(u(a),v(t),u(b),v(t),fill="#d8e4ea")
                c.create_text(60,v(t),text=f"{t:.3g}",anchor="e",fill=MUTED,font=font(11))
            for t in np.linspace(a,b,6):
                c.create_text(u(t),h-30,text=f"{t:.3g}",fill=MUTED,font=font(11))
            c.create_text(w/2,h-10,text=unit,fill=INK,font=font(11))
            c.create_line(*np.column_stack((u(x),v(y))).ravel(),fill="#225baa",width=2)
            for t,r in zip(curve.x,dots):
                xx,yy=u(np.clip(t,a,b)),v(r)
                c.create_oval(xx-4,yy-4,xx+4,yy+4,fill=TEAL,outline="white")
