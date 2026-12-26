"""Tk-only rendering. The calculation thread sends plain scalar samples and thumbnails."""
from queue import SimpleQueue,Empty
import tkinter as tk
from tkinter import ttk

import numpy as np
from PIL import Image,ImageTk
from widgets import label,row,font,CARD,NAV,TEAL,MUTED,EDGE


def phase_image(frame):
    palette = np.array([[36,20,76],[114,54,149],[229,92,115],[255,215,126],
                        [55,211,185],[43,117,182],[36,20,76]])
    colors = np.stack([np.interp(np.arange(256),np.linspace(0,256,len(v)),v)
                       for v in palette.T],axis=1).astype("uint8")
    return Image.fromarray(colors[frame])


class Monitor:
    def __init__(self,parent):
        self.queue = SimpleQueue()
        line = row(parent,(0,12))
        self.values = []
        for i,name in enumerate(["迭代进度","当前损失","最低损失","最佳步数"]):
            line.columnconfigure(i,weight=1,uniform="metrics")
            box = tk.Frame(line,bg=NAV if i==2 else CARD,padx=15,pady=10)
            box.grid(row=0,column=i,sticky="nsew",padx=(0,8 if i<3 else 0))
            label(box,name,12,"#9ed5de" if i==2 else MUTED).pack(anchor="w")
            stat = label(box,"—",19,"#68edce" if i==2 else NAV,True)
            stat.pack(anchor="w",pady=(3,0))
            self.values.append(stat)
        self.bar = ttk.Progressbar(parent,mode="determinate")
        self.bar.pack(fill="x",pady=(0,12))
        grid = row(parent,0)
        left = tk.Frame(grid,bg=CARD,padx=12,pady=12)
        right = tk.Frame(grid,bg=CARD,padx=16,pady=12)
        right.pack(side="right",fill="y",padx=(12,0))
        left.pack(side="left",fill="both",expand=True)
        self.heading = label(left,"损失曲线",15,NAV,True)
        self.heading.pack(anchor="w")
        self.chart = tk.Canvas(left,bg=CARD,highlightthickness=0,width=330,height=255)
        self.chart.pack(fill="both",expand=True)
        self.chart.bind("<Configure>",lambda _:self.plot())
        label(right,"650 nm  ·  DOE 相位",15,NAV,True).pack(anchor="w")
        self.phase = tk.Canvas(right,width=218,height=218,bg=NAV,highlightthickness=0)
        self.phase.pack(pady=(10,5))
        scale = ImageTk.PhotoImage(phase_image(np.arange(256,dtype="uint8")[None,:]).resize((218,7)))
        bar = tk.Label(right,image=scale,bg=CARD,borderwidth=0)
        bar.photo = scale
        bar.pack()
        labels = row(right,0)
        for name,side in [("0","left"),("2π","right"),("π","top")]:
            label(labels,name,11,MUTED).pack(side=side)
        line = row(parent,(12,0))
        self.position = label(line,"等待相位预览",13,TEAL,True,width=17,anchor="w")
        self.position.pack(side="left")
        self.follow = tk.BooleanVar(value=True)
        ttk.Checkbutton(line,text="跟随最新",variable=self.follow,command=self.latest).pack(side="right")
        self.slider = ttk.Scale(line,from_=0,to=1,command=self.scrub)
        self.slider.pack(side="left",fill="x",expand=True,padx=(2,16))
        self.info = label(parent,size=12,color=MUTED,wraplength=720,justify="left")
        self.info.pack(anchor="w",pady=(8,5))
        self.reset(0,"MSE","",1)

    def reset(self,steps,mode,device,interval):
        self.queue = SimpleQueue()
        self.steps = steps
        self.values_list = []
        self.frames = []
        self.best = None
        self.heading.configure(text=f"损失曲线   /   {mode}")
        self.info.configure(text=(f"{device}    ·    每 {interval} 步采样一次相位，拖动滑块可回看。最终文件采用最低损失对应的设计。"
                                  if steps else "开启优化后可查看迭代历史。"))
        for value in self.values:
            value.configure(text="—")
        self.bar.configure(maximum=max(steps,1),value=0)
        self.slider.configure(state="disabled")
        self.follow.set(True)
        self.position.configure(text="等待相位预览")
        self.phase.delete("all")
        self.phase.create_text(109,109,text="等待计算",fill="#acc4dd",font=font(14))
        self.plot()

    def receive(self,i,value,frame):
        self.queue.put((i,value,frame))

    def drain(self):
        updated = False
        while True:
            try:
                i,value,frame = self.queue.get_nowait()
            except Empty:
                break
            self.values_list.append(value)
            if self.best is None or value<self.values_list[self.best]:
                self.best = i
            if frame is not None:
                self.frames.append((i,frame))
                # Retain both ends and a bounded set of intermediate samples.
                if len(self.frames)>160:
                    self.frames = self.frames[::2]
            updated = True
        if updated:
            best = self.best
            values = [f"{i} / {self.steps}",f"{value:.6g}",f"{self.values_list[best]:.6g}",str(best)]
            for w,v in zip(self.values,values):
                w.configure(text=v)
            self.bar.configure(value=i)
            self.slider.configure(to=max(1,len(self.frames)-1),state="normal" if len(self.frames)>1 else "disabled")
            if self.follow.get():
                self.latest()
            elif self.frames:
                selected = min(round(self.slider.get()),len(self.frames)-1)
                self.show(selected)
            self.plot()

    def latest(self):
        if self.frames and self.follow.get():
            self.slider.set(len(self.frames)-1)
            self.show(len(self.frames)-1)
            self.chart.delete("cursor")

    def scrub(self,value):
        if self.frames:
            index = min(len(self.frames)-1,round(float(value)))
            if index!=len(self.frames)-1:
                self.follow.set(False)
            self.show(index)

    def show(self,index):
        step,frame = self.frames[index]
        im = phase_image(frame)
        im = im.resize(tuple(max(1,round(218*n/max(im.size))) for n in im.size),Image.Resampling.NEAREST)
        self.phase.photo = ImageTk.PhotoImage(im)
        self.phase.delete("all")
        self.phase.create_image(109,109,image=self.phase.photo)
        self.position.configure(text=f"相位  ·  第 {step} 步")
        self.selected = step
        if not self.follow.get():
            self.plot()

    def plot(self):
        c = self.chart
        c.delete("all")
        w,h = c.winfo_width(),c.winfo_height()
        if w<120 or h<100:
            return
        a = self.values_list
        if not a:
            c.create_text(w/2,h/2,text="开始优化后逐步更新",font=font(13),fill=MUTED)
            return
        lo,hi = min(a),max(a)
        pad = max((hi-lo)*.08,abs(hi)*1e-6,1e-12)
        lo,hi = lo-pad,hi+pad
        left,right,top,bottom = 77,w-17,22,h-31
        def xy(i):
            return left+(right-left)*i/max(len(a)-1,1),top+(bottom-top)*(hi-a[i])/(hi-lo)
        for tick in range(5):
            y = top+(bottom-top)*tick/4
            c.create_line(left,y,right,y,fill=EDGE)
            c.create_text(left-7,y,text=f"{hi-(hi-lo)*tick/4:.4g}",font=font(11),fill=MUTED,anchor="e")
        for i in sorted({round(t*(len(a)-1)/4) for t in range(5)}):
            c.create_text(xy(i)[0],bottom+16,text=str(i),font=font(11),fill=MUTED)
        if len(a)>1:
            stride = max(1,len(a)//1500)
            points = [xy(i) for i in sorted(set(range(0,len(a),stride))|{len(a)-1,self.best})]
            c.create_polygon([(left,bottom),*points,(right,bottom)],fill="#e3f6f3")
            c.create_line(points,fill=TEAL,width=2)
        if not self.follow.get() and hasattr(self,"selected"):
            x,y = xy(min(len(a)-1,self.selected))
            c.create_line(x,top,x,bottom,dash=(4,4),fill=MUTED,tags="cursor")
            c.create_text(x,top-10,text=f"{a[self.selected]:.5g}",fill=NAV,font=font(11),tags="cursor")
        for index,color in [(len(a)-1,TEAL),(self.best,"#df832c")]:
            x,y = xy(index)
            c.create_oval(x-4,y-4,x+4,y+4,fill=color,outline="white")
