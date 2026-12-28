"""GTLP Studio desktop entry point."""
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk
from calibration_ui import CalibrationPage
from simulation_ui import SimulationPage
from conversion_ui import ConversionPage
from pattern_ui import PatternPage
from widgets import BG, NAV, font, label, theme


class App:
    def __init__(self, root):
        self.root = root
        theme(root)
        root.title("GTLP Studio  ·  灰度光刻工具")
        root.configure(bg=BG)
        root.geometry(f"{min(1190, root.winfo_screenwidth()-30)}x{min(865, root.winfo_screenheight()-70)}")
        root.minsize(1010, 550)
        with Image.open(Path(__file__).with_name("studio.ico")) as icon:
            self.icon = ImageTk.PhotoImage(icon.resize((48,48), Image.Resampling.LANCZOS))
        root.iconphoto(True, self.icon)
        side = tk.Frame(root, width=224, bg=NAV)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        brand = tk.Frame(side, bg=NAV)
        brand.pack(anchor="w", padx=15, pady=(25,36))
        tk.Label(brand,image=self.icon,bg=NAV).pack(side="left", padx=(0,5))
        label(brand, "GTLP Studio", 19, "white", True).pack(anchor="w")
        label(brand, "灰度光刻工具", 12, "#a9c1d6").pack(anchor="w")
        self.nav = []
        label(side,"工作区",12,"#9bb6cd").pack(anchor="w",padx=25,pady=(0,10))
        for i,(title,subtitle) in enumerate([("标定图案","GTLP  ·  BMP"),("测量标定","CSV  →  MAT"),("相位转换","NPY  →  BMP"),("加工与光场","BMP  →  光强 / 优化")]):
            panel = tk.Canvas(side, bg=NAV, height=76, highlightthickness=0, cursor="hand2", takefocus=True)
            panel.pack(fill="x",padx=12,pady=3)
            panel.create_rectangle(0,0,4,76,width=0,tags="stripe")
            color = "#73d9ce"
            if i == 0:
                for x in (17,23,29,35):
                    panel.create_line(x,26,x,46,fill=color,width=3)
            elif i == 1:
                panel.create_line(15,44,22,38,28,40,37,27,fill=color,width=2)
                for x,y in ((15,44),(22,38),(28,40),(37,27)):
                    panel.create_oval(x-2,y-2,x+2,y+2,fill=color,outline="")
            elif i == 3:
                for j in (-1,0,1):
                    panel.create_line(15,39+j*11,29,39,42,39-j*11,fill=color,width=2)
            else:
                for r in (4,8,12):
                    panel.create_oval(26-r,36-r,26+r,36+r,outline=color,width=1.5)
            panel.create_text(54,25,text=title,anchor="w",fill="white",font=font(16,"bold"))
            panel.create_text(54,48,text=subtitle,anchor="w",fill="#b6cedf",font=font(12))
            for event in ("<Button-1>","<Return>","<space>"):
                panel.bind(event, lambda _, n=i:self.show(n))
            panel.bind("<Enter>",lambda _,p=panel:p.configure(bg="#285465"))
            panel.bind("<Leave>",lambda _,p=panel:p.configure(bg="#20445b" if p==self.nav[self.active] else NAV))
            self.nav.append(panel)
        label(side,"点击上方工具切换页面",12,"#abc0d3").pack(side="bottom",pady=24)
        self.view = tk.Canvas(root, bg=BG, highlightthickness=0)
        self.scroll = ttk.Scrollbar(root, command=self.view.yview)
        self.view.configure(yscrollcommand=self.scroll.set)
        self.view.pack(fill="both",expand=True)
        self.pages = [PatternPage(self.view), CalibrationPage(self.view), ConversionPage(self.view), SimulationPage(self.view)]
        self.content = self.view.create_window(0,0,anchor="nw")
        def resize_view(event):
            self.view.itemconfigure(self.content, width=event.width)
            self.resize()
        self.view.bind("<Configure>", resize_view)
        for page in self.pages:
            page.bind("<Configure>",self.resize)
        root.bind("<MouseWheel>",self.wheel)
        root.bind("<Button-4>",lambda _:self.view.yview_scroll(-1,"units"))
        root.bind("<Button-5>",lambda _:self.view.yview_scroll(1,"units"))
        root.protocol("WM_DELETE_WINDOW",self.close)
        self.show(0)

    def wheel(self, event):
        if not isinstance(event.widget, (ttk.Combobox,tk.Text)):
            self.view.yview_scroll(-1 if event.delta>0 else 1, "units")

    def show(self, index):
        self.active = index
        for i,panel in enumerate(self.nav):
            panel.configure(bg="#20445b" if i==index else NAV)
            panel.itemconfigure("stripe", fill="#43d7bd" if i==index else NAV)
        self.view.itemconfigure(self.content, window=self.pages[index])
        self.view.yview_moveto(0)
        self.resize()
        self.view.focus_set()

    def resize(self, *_):
        bounds = self.view.bbox("all")
        self.view.configure(scrollregion=bounds)
        if bounds and bounds[3] > self.view.winfo_height():
            self.scroll.pack(side="right", fill="y", before=self.view)
        else:
            self.scroll.pack_forget()

    def close(self):
        if any(page.busy or getattr(getattr(page,"verifier",None),"busy",False)
               or getattr(getattr(page,"remote",None),"checking",False) for page in self.pages):
            messagebox.showinfo("任务进行中", "请等当前任务结束后再关闭软件。")
        else:
            self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
