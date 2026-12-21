"""Modal review of sampled points. A preview cannot be used as approval."""
import tkinter as tk
from tkinter import ttk
import numpy as np
from PIL import ImageTk
from fitting import GT_TYPES, LP_TYPES, fit
from curves import plot
from model_selection import compare,description

from widgets import label,row,TEAL,MUTED,CARD,INK,font

LINKED = "同曲线反求"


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
            values = ((LINKED,)+GT_TYPES if self.names else GT_TYPES) if gt else LP_TYPES
            v = tk.StringVar(value=values[0])
            self.names.append(v)
            ttk.Combobox(controls,textvariable=v,values=values,state="readonly",width=12).pack(side="left")
        self.tabs = tabs = ttk.Notebook(right)
        tabs.pack(expand=True,fill="both")
        graphs = tk.Frame(tabs,bg=CARD)
        tabs.add(graphs,text="模型与误差")
        self.rationale = label(graphs,"",12,TEAL,True,wraplength=620,justify="left")
        self.rationale.pack(anchor="w",padx=8,pady=3)
        panel = row(graphs)
        self.detail = tk.Text(panel,height=3 if self.winfo_screenheight()<800 else 4,width=35,font=font(12),wrap="char",bg="#eff6fa",
                              relief="flat",fg=INK,padx=8,pady=4)
        scroll = ttk.Scrollbar(panel,command=self.detail.yview)
        scroll.pack(side="right",fill="y")
        self.detail.configure(yscrollcommand=scroll.set)
        self.detail.pack(fill="x")
        self.charts = []
        for _ in range(2):
            c=tk.Canvas(graphs,bg=CARD,highlightthickness=0,width=400,height=120)
            c.pack(fill="both",expand=True)
            c.bind("<Configure>",self.paint)
            self.charts.append(c)
        panel = tk.Frame(tabs,bg=CARD,padx=8,pady=6)
        tabs.add(panel,text="解析模型比较与推荐")
        subtitle = "GT 正向深度（μm）" if gt else "归一化 MTF（无量纲）"
        label(panel,subtitle+"    ·    按留点 RMSE 升序，双击可试用",13,INK,True).pack(anchor="w")
        self.rule = label(panel,"",12,MUTED,wraplength=590,justify="left")
        self.rule.pack(anchor="w",pady=5)
        actions = row(panel)
        ttk.Button(actions,text="试用选中模型",command=self.try_model).pack(side="left")
        self.recommend = ttk.Button(actions,text="使用推荐模型",command=self.use_best)
        self.recommend.pack(side="left",padx=6)
        frame = row(panel)
        frame.pack_configure(expand=True,fill="both")
        titles = ("模型","拟合 RMSE","拟合 R²","留点 RMSE","推荐检查")
        self.scores = ttk.Treeview(frame,columns=titles,show="headings",height=5,
                                   style="Fit.Treeview",selectmode="browse")
        for name,w in zip(titles,[112,115,105,116,120]):
            self.scores.heading(name,text=name)
            self.scores.column(name,width=w,anchor="center")
        scroll = ttk.Scrollbar(frame,command=self.scores.yview)
        scroll.pack(side="right",fill="y")
        self.scores.configure(yscrollcommand=scroll.set)
        self.scores.pack(fill="both",expand=True)
        self.scores.tag_configure("best",foreground=TEAL,background="#def5ef")
        self.scores.tag_configure("warn",foreground="#a54c27")
        self.scores.bind("<Double-1>",lambda e:self.try_model(self.scores.identify_row(e.y)))
        if not gt:
            ttk.Button(left,text="查看选中段的反算灰度",command=self.band).pack(fill="x")
        self.compared = None
        self.mask = self.initial.copy()
        self.rank()
        if self.best:
            self.names[0].set(self.best.name)
        for v in self.names+self.span:
            v.trace_add("write",self.update_fit)
        self.update_fit()

    def band(self):
        selected = self.table.selection()
        i = int(selected[0]) if selected else None
        win = tk.Toplevel(self)
        win.title("LP · 反算灰度")
        win.transient(self)
        width = min(980,self.winfo_screenwidth()-70)
        im = plot("LP",self.data,True,width,310,band=i,trace="dose_trace")
        win.photo = ImageTk.PhotoImage(im.resize((width,310)))
        tk.Label(win,image=win.photo).pack()
        win.bind("<Escape>",lambda e:win.destroy())

    def rank(self):
        if np.array_equal(self.mask,self.compared):
            return
        self.scores.delete(*self.scores.get_children())
        self.recommend.state(["disabled"])
        self.compared = self.mask.copy()
        self.best = None
        self.rationale.config(text="请先选择有效取样点")
        self.rule.config(text="")
        if self.mask.sum()<2:
            return
        rows,self.best,n = compare(self.kind,self.data,self.mask)
        for score in rows:
            fmt = lambda x:f"{x:.7g}" if np.isfinite(x) else "—"
            best = score is self.best
            tag = "best" if best else ("warn" if not np.isfinite(score.validation) else "")
            values = (score.name,fmt(score.rmse),fmt(score.r2),fmt(score.validation),
                      "推荐" if best else score.status)
            self.scores.insert("","end",iid=score.name,values=values,tags=(tag,))
        if self.best:
            self.recommend.state(["!disabled"])
            text = f"推荐 {self.best.name}    ·    留点 RMSE {self.best.validation:.5g}"
            text += "    ·    合格解析模型中最低"
        else:
            text = "无可靠推荐，请检查取样和范围。当前模型仅供预览。"
        self.rationale.config(text=text)
        rule = ("深度非负，全范围斜率为正，选留点误差最小的解析模型。" if self.kind=="GT"
                else "要求 0 < MTF ≤ 1 且不随频率上升，选留点误差最小的模型。")
        self.rule.config(text=f"{text}\n固定端点和归一化参考，逐个留出 {n} 个内部点验证。"+rule)

    def try_model(self,name=None):
        name = self.scores.focus() if name is None else name
        if name:
            self.names[0].set(name)
            self.tabs.select(0)

    def use_best(self):
        if self.best:
            if self.kind=="GT":
                self.names[1].set(LINKED)
            self.try_model(self.best.name)

    def coefficients(self,text):
        self.detail.configure(state="normal")
        self.detail.delete("1.0","end")
        self.detail.insert("1.0",text)
        self.detail.configure(state="disabled")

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
        self.coefficients("")
        self.submit.state(["disabled"])
        self.mask = self.active.copy()
        for c in self.charts:c.delete("all")
        try:
            lo,hi = [int(v.get()) for v in self.span]
            if not 1<=lo<=hi<=len(self.active):
                self.mask[:] = False
                self.rank()
                raise ValueError("请检查起止序号。")
            self.mask[:lo-1]=False
            self.mask[hi:]=False
            keys = ("raw_dose","raw_depth") if self.kind=="GT" else ("all_periods_um","all_mod","all_fit_r2")
            for i,on in enumerate(self.mask):
                values = [f"{'✓' if on else '×'} {i+1}"]+[f"{self.data[k][i]:.5g}" for k in keys]
                self.table.item(str(i),values=values,tags=() if on else ("off",))
            self.rank()
            if self.mask.sum()<2:raise ValueError("有效点不足，请恢复取样。")
            self.models = tuple("inverse" if v.get()==LINKED else v.get() for v in self.names)
            _,curves,limits,errors,notes = fit(self.kind,self.data,self.mask,self.models)
            self.preview = curves,limits,errors
            if self.kind=="GT":
                back = "同曲线反求，无独立系数" if self.models[1]=="inverse" else "独立拟合 "+self.models[1]
                text = f"正向 {self.models[0]}（x 灰度，y 深度 μm）    反向 {back}\n"+description(curves[0])
                if self.models[1]=="inverse" and self.models[0] in ("logsoftplus","softplus"):
                    s = "(exp((y − d)/a) − 1)/b" if self.models[0]=="logsoftplus" else "(y − d)/a"
                    text += f"\n反向    s = {s}    x = h + ln(exp(s) − 1)/k"
                elif self.models[1]=="inverse":
                    text += "\n反向    求解单调多项式 F(x) = y，不使用插值表。"
                if self.models[1]!="inverse":
                    text += "\n反向（x 深度 μm，y 灰度）\n"+description(curves[1])
            else:
                text = "x 为空间频率（μm⁻¹），y 为 MTF\n"+description(curves[0])
            self.coefficients(text)
            if np.any(self.mask & ~self.initial):
                notes.append("已重新纳入弱信号，请检查段 R² 和反算灰度。")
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
            if w<260 or h<95 or not np.isfinite(y).all():continue
            c.delete("all")
            lo,hi = min(0.,dots.min(),y.min()),max(dots.max(),y.max())
            def u(t):return 66+(t-a)*(w-93)/(b-a)
            def v(t):return h-45-(t-lo)*(h-83)/max(hi-lo,1e-10)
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
