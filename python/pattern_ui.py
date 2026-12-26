"""Pattern selector shared by two independent pages."""
from pathlib import Path
import tkinter as tk
import re
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk
from patterns import Pattern
from widgets import Page, card, row, field, file_row, label, number, TEAL, MUTED, NAV, font


class Recipe:
    def __init__(self, parent, preview=False):
        self.pixel = tk.StringVar(value="0.5")
        self.shortest = tk.StringVar(value="1")
        self.loaded = None
        self.canvas = None
        box = card(parent, "图案参数" if preview else "加工时使用的图案")
        line = row(box)
        label(line, "最小线宽", 13, MUTED).pack(side="left", padx=(0,14))
        self.tabs = {}
        for value in (.5, 1, 2):
            tab = tk.Button(line, text=f"{value:g} μm", relief="flat", bd=0, cursor="hand2",
                            padx=19, pady=5, command=lambda v=value: self.preset(v))
            tab.pack(side="left", padx=(0,5))
            self.tabs[value] = tab
        ttk.Button(line, text="载入 pattern.json", command=self.load).pack(side="right")
        line = row(box)
        self.inputs = [field(line, "曝光像素 (μm)", self.pixel),
                       field(line, "最短周期 (μm)", self.shortest)]
        ttk.Button(line,text="0.5 μm / 周期 2 μm",command=self.half_two).pack(side="left",padx=4)
        self.mode = label(line, "", 13, TEAL)
        self.mode.pack(side="left")
        self.periods = tk.StringVar()
        line = row(box)
        self.inputs.append(field(line,"LP 周期表 (μm)",self.periods,32))
        label(line,"可选，空格分隔，优先于最短周期",12,MUTED).pack(side="left")
        self.summary = label(box, size=13, color=MUTED, justify="left", wraplength=680)
        self.summary.pack(anchor="w", pady=(4,1))
        if preview:
            frame = card(parent, "图案预览")
            self.canvas = tk.Canvas(frame, height=123, bg=NAV, highlightthickness=0)
            self.canvas.pack(fill="x", pady=4)
            self.canvas.bind("<Configure>", self.refresh)
        for var in (self.pixel, self.shortest, self.periods):
            var.trace_add("write", self.refresh)
        self.refresh()

    def preset(self, value, plan=None):
        self.loaded = plan
        for entry in self.inputs:
            entry.configure(state="readonly" if plan else "normal")
        self.periods.set("")
        self.pixel.set(f"{plan.pixel_um if plan else value:g}")
        self.shortest.set(f"{plan.periods_um[0] if plan else 2*value:g}")
        self.refresh()

    def half_two(self):
        self.preset(.5)
        self.shortest.set("2")

    def design(self):
        if not self.loaded and self.periods.get().strip():
            values = re.split(r"[,，;；\s]+",self.periods.get().strip())
            try:
                periods = tuple(map(float,values))
            except ValueError:
                raise ValueError("请用空格分隔 LP 周期数值。")
            return Pattern.custom(number(self.pixel,"曝光像素"),periods)
        return self.loaded or Pattern.preset(pixel_um=number(self.pixel,"曝光像素"),
                                             shortest_um=number(self.shortest,"最短周期"))

    def load(self):
        path = filedialog.askopenfilename(filetypes=[("图案配置","*.json")])
        if path:
            try:
                self.preset(None, Pattern.load(path))
            except Exception as exc:
                messagebox.showerror("无法加载图案", str(exc))

    def refresh(self, *_):
        for v, tab in self.tabs.items():
            tab.configure(bg="#eaf0f6", fg=MUTED)
        if self.canvas:
            self.canvas.delete("all")
        self.mode.configure(text="预设无需加载 JSON")
        try:
            plan = self.design()
            if self.loaded:
                self.mode.configure(text="已载入配置 · 点线宽可重设")
            elif self.periods.get().strip():
                self.mode.configure(text="周期表优先")
            elif plan.pixel_um in self.tabs and plan.periods_um[0] == 2*plan.pixel_um:
                self.tabs[plan.pixel_um].configure(bg=TEAL, fg="white")
            else:
                self.mode.configure(text="自定义参数")
            periods = "   ".join(f"{t:g}" for t in plan.periods_um)
            self.summary.configure(text=f"LP 周期 (μm)     {periods}      |      最高频率  {1/plan.periods_um[0]:.4g} μm⁻¹", fg=MUTED)
            if self.canvas:
                self.draw(plan)
        except (ValueError, OverflowError, TypeError) as exc:
            self.summary.configure(text=str(exc), fg="#b14323")

    def draw(self, plan):
        c = self.canvas
        w = c.winfo_width()
        if w < 100:
            return
        # Preview a single real scanline. Vertical enlargement makes each band visible.
        pixels, height = plan.scanline()
        split = int(w*.55)
        self.images = []
        for pos, width, data, title in (
            (16, split-26, pixels[:plan.lp_start], f"GT   /   {plan.count} 个灰度块"),
            (split+10, w-split-26, pixels[plan.lp_start:plan.lp_start+list(plan.bands())[-1][1]],
             f"LP   /   {len(plan.periods_um)} 段条纹")):
            c.create_text(pos, 16, text=title, fill="#b0e6e0", anchor="w", font=font(13,"bold"))
            image = Image.fromarray(data[None,:]).resize((width,54), Image.Resampling.BOX)
            self.images.append(ImageTk.PhotoImage(image))
            c.create_image(pos, 33, image=self.images[-1], anchor="nw")
        c.create_text(16,105, text=f"输出  {len(pixels)} × {height} px    /    8 位灰度 BMP",
                      fill="white", anchor="w", font=font(13))
        c.create_text(w-16,105, text="分区放大显示", fill="#b8c9d8", anchor="e", font=font(12))


class PatternPage(Page):
    def __init__(self, parent):
        super().__init__(parent, "生成标定图案", "选择最小线宽，或直接调整曝光像素和最短周期。每个周期至少需要两个像素。")
        self.recipe = Recipe(self, True)
        self.output = tk.StringVar()
        file_row(card(self,"保存位置"), "输出文件夹", self.output, "folder")
        self.footer("生成并保存图案", "保存 GTLP.bmp、pattern.json 和两份位置表。建议每批使用新目录。")

    def prepare(self):
        design = self.recipe.design()
        if not self.output.get().strip():
            raise ValueError("请选择保存图案的文件夹。")
        folder = Path(self.output.get())
        def run():
            config = design.generate(folder)
            return ("标定图案已保存", f"请按 {design.pixel_um:g} μm/像素曝光 GTLP.bmp，保持原尺寸。",
                    f"{config.parent}\n请保留 pattern.json，供 CSV 标定时载入。")
        return run
