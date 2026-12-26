"""Shared desktop styling, file selectors and background jobs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

BG, CARD, INK, MUTED = "#f1f5f9", "#ffffff", "#142c44", "#51677e"
TEAL, EDGE, NAV = "#00786e", "#d6e1eb", "#10263d"
FONT = "Microsoft YaHei UI" if sys.platform == "win32" else "Noto Sans CJK SC"


def font(size=14, weight="normal"):
    return FONT, -(size+2), weight


def theme(root):
    root.option_add("*Font", font())
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=font(), background=CARD, foreground=INK)
    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=0)
    style.configure("TNotebook.Tab", padding=(8,5), font=font(14, "bold"), borderwidth=0)
    style.map("TNotebook.Tab", background=[("selected", TEAL), ("!selected", "#e1ebf2")],
              foreground=[("selected", CARD),("disabled", MUTED),("!selected", INK)])
    for name in ("TEntry", "TCombobox"):
        style.configure(name, padding=6, fieldbackground=CARD, bordercolor=EDGE,
                        lightcolor=CARD, darkcolor=CARD, arrowcolor=MUTED)
        style.map(name, bordercolor=[("focus", TEAL)], fieldbackground=[("readonly", CARD)])
    style.configure("TButton", padding=(10, 5), bordercolor=EDGE, background=CARD,
                    lightcolor=CARD, darkcolor=CARD, foreground=INK)
    style.map("TButton", background=[("active", "#e1f2f0")], bordercolor=[("active", TEAL)])
    style.configure("Run.TButton", font=font(15,"bold"), padding=(21,9),
                    foreground=CARD, background=TEAL, lightcolor=TEAL, darkcolor=TEAL,
                    bordercolor=TEAL)
    style.map("Run.TButton", background=[("disabled", MUTED), ("active","#00645e")],
              foreground=[("disabled", CARD)])
    style.configure("Horizontal.TProgressbar", background=TEAL, troughcolor=EDGE,
                    lightcolor=TEAL, darkcolor=TEAL, borderwidth=0, thickness=4)


def label(parent, text="", size=14, color=INK, bold=False, **kw):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color, padx=0, pady=0,
                    font=font(size, "bold" if bold else "normal"), **kw)


def row(parent, pady=4):
    frame = tk.Frame(parent, bg=parent["bg"])
    frame.pack(fill="x", pady=pady)
    return frame


def card(parent, title):
    box = tk.Frame(parent, bg=CARD, padx=20, pady=13, highlightthickness=1,
                   highlightbackground=EDGE)
    box.pack(fill="x", pady=(0, 12))
    label(box, title, 16, bold=True).pack(anchor="w", pady=(0, 6))
    return box


def field(parent, title, var, width=9):
    label(parent, title, 13, MUTED).pack(side="left", padx=(0,7))
    entry = ttk.Entry(parent, textvariable=var, width=width)
    entry.pack(side="left", padx=(0,16))
    return entry


def number(var, title, optional=False):
    value = var.get().strip()
    if not value and optional:
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"请填写{title}，仅输入数字。") from exc


def file_row(parent, title, var, kind, select=None, clear=False):
    line = row(parent)
    def choose():
        if kind == "folder":
            path = filedialog.askdirectory(title="选择保存目录，建议每批新建文件夹", mustexist=False)
        elif kind == "bmp":
            path = filedialog.asksaveasfilename(title=title, defaultextension=".bmp",
                initialfile=Path(var.get()).name, filetypes=[("BMP", "*.bmp")])
        else:
            path = filedialog.askopenfilename(title=title, filetypes=[(title, kind), ("全部文件", "*")])
        if path:
            try:
                (select or var.set)(path)
                entry.xview_moveto(1)
            except Exception as exc:
                messagebox.showerror("无法打开文件", str(exc))
    label(line, title, 13, width=13, anchor="w").pack(side="left")
    entry = ttk.Entry(line, textvariable=var, width=20)
    entry.pack(side="left", fill="x", expand=True, padx=(0,8))
    ttk.Button(line, text="浏览…", width=6, command=choose).pack(side="left")
    if clear:
        ttk.Button(line, text="清除", width=5, command=lambda: var.set("")).pack(side="left", padx=(6,0))


class Page(tk.Frame):
    def __init__(self, parent, title, subtitle):
        super().__init__(parent, bg=BG, padx=28, pady=22)
        label(self, title, 25, bold=True).pack(anchor="w")
        label(self, subtitle, 14, MUTED, wraplength=735, justify="left").pack(anchor="w", pady=(3,18))
        self.busy = False

    def footer(self, action, hint):
        self.status = tk.StringVar(value=hint)
        self.bar = ttk.Progressbar(self, mode="indeterminate")
        self.actions = line = row(self, (6,0))
        self.button = ttk.Button(line, text=action, style="Run.TButton", command=self.start)
        self.button.pack(side="right", padx=(14,0))
        text = label(line, textvariable=self.status, size=13, color=TEAL, justify="left", anchor="w")
        text.pack(side="left", fill="x", expand=True)
        text.bind("<Configure>", lambda e: text.configure(wraplength=max(100, e.width-4)))

    def error(self, exc):
        self.status.set("未完成，请核对文件和参数。")
        messagebox.showerror("操作未完成", str(exc), parent=self)

    def start(self):
        if self.busy:
            return
        try:
            job = self.prepare()   # Capture values on the Tk thread.
        except Exception as exc:
            self.error(exc)
            return
        if job is None:
            return
        self.busy = True
        self.status.set("正在处理，可切换到其他页面…")
        if not getattr(self,"determinate",False):
            self.bar.pack(before=self.actions, fill="x")
            self.bar.start(12)
        self.button.state(["disabled"])
        pool = ThreadPoolExecutor(max_workers=1)
        task = pool.submit(job)
        pool.shutdown(wait=False)

        def poll():
            if hasattr(self,"update_progress"):
                self.update_progress()
            if not task.done():
                if getattr(self,"note",None) and self.note!=self.status.get():
                    self.status.set(self.note)
                self.after(75, poll)
                return
            self.busy = False
            self.button.state(["!disabled"])
            self.bar.stop()
            self.bar.pack_forget()
            try:
                self.finished(task.result())
            except Exception as exc:
                self.error(exc)
        self.after(75, poll)


    def finished(self, result):
        title, summary, details = result
        self.status.set(summary)
        messagebox.showinfo(title, summary + "\n\n" + details, parent=self)
