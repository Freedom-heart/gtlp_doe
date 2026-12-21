"""Diagnostic views of the exact samples and fits used for the two MAT files."""
from functools import lru_cache
from pathlib import Path
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

INK, MUTED, LINE, TEAL, ALERT = "#17334c", "#466175", "#235caa", "#008376", "#c14c24"
LEFT, RIGHT_PAD = 61, 24  # shared with interactive picking


@lru_cache(maxsize=12)
def face(size):
    for path, index in [(Path(os.getenv("WINDIR", "C:/Windows"))/"Fonts/msyh.ttc", 0),
                        (Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"), 2),
                        (Path("/System/Library/Fonts/PingFang.ttc"), 0),
                        (Path(os.getenv("WINDIR", "C:/Windows"))/"Fonts/simsun.ttc", 0)]:
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size, index=index), True
            except OSError:
                continue
    return ImageFont.load_default(size=size), False


def plot(kind, data, profile, width=820, height=210, scale=2, band=None, trace="depth_um"):
    """Draw at double resolution. Scaling never changes the fit or pick coordinates."""
    gt = kind == "GT"
    valid = data.get("valid_mask")
    if profile:
        x, y = data["distance_um"], data[trace]
        windows = data.get("windows_um", ())
        if band is not None:
            a, b = windows[band]
            keep = (x >= a) & (x <= b)
            x, y = x[keep], y[keep]
        title = ("去倾斜深度 (μm)", "Levelled depth (um)")
        if trace=="dose_trace":
            title = ("反算灰度", "Inverse GT dose")
        xlabel = ("距离 (μm)", "Distance (um)")
        legend = ("底色为取样窗", "Shading: samples")
        xmin, xmax = x[0], x[-1]
        ymin, ymax = min(0, y.min()), max(0, y.max())
        if band is not None:
            ymin, ymax = y.min(), y.max()
            legend = (f"第 {band+1} 段 · {data['all_periods_um'][band]:g} μm",
                      f"#{band+1} / {data['all_periods_um'][band]:g} um")
    elif gt:
        x, y = data["raw_dose"], data["raw_depth"]
        fit_x, fit_y = data["dose"], data["dep_list"]
        title = ("实测深度 (μm)", "Measured depth (um)")
        xlabel = ("曝光灰度", "Gray level")
        legend = ("实测点 / 单调校正线", "Samples / monotone fit")
        xmin, xmax, ymin, ymax = 0, 255, min(0, y.min()), y.max()
    else:
        x = 1. / data["all_periods_um"]
        y = data["all_mod"] / np.max(data["mod"])
        order = np.argsort(x[valid])
        fit_x, fit_y = x[valid][order], y[valid][order]
        title = ("实测 MTF", "Measured MTF")
        xlabel = ("空间频率 (1/μm)", "Frequency (1/um)")
        legend = ("圆点采用 / 叉号排除", "Used / x excluded") if not valid.all() else ("全部采用", "All used")
        xmin, xmax, ymin, ymax = 0, x.max(), 0, max(1, y.max())

    if not profile and "preview_xy" in data:
        fit_x,fit_y = data["preview_xy"]
        valid = data["selected"]
        legend = ("/".join(data["models"]),)*2
        ymin,ymax = min(ymin,fit_y.min()),max(ymax,fit_y.max())
    image = Image.new("RGB", (width*scale, height*scale), "white")
    pen = ImageDraw.Draw(image)
    small, chinese = face(14*scale)
    main, _ = face(16*scale)
    language = 0 if chinese else 1

    def text(x, y, s, color=MUTED, anchor="lm", font=small):
        pen.text((x*scale, y*scale), s, font=font, anchor=anchor, fill=color)

    def line(points, color, weight=1):
        pen.line([(round(a*scale), round(b*scale)) for a,b in points], fill=color,
                 width=max(1, round(weight*scale)))

    l, r, top, bottom = LEFT, width-RIGHT_PAD, 36, height-46
    span = max(float(ymax-ymin), 1e-9)
    def u(v):
        return l+(v-xmin)*(r-l)/max(float(xmax-xmin),1e-9)
    def v(z):
        return bottom-4-(z-ymin)*(bottom-top-8)/span

    text(9,16, kind+"   "+title[language], INK, font=main)
    text(width-10,16,legend[language],TEAL,"rm")
    if profile:
        for i,(a,b) in enumerate(windows):
            if b < xmin or a > xmax:
                continue
            fill = "#fee2d5" if valid is not None and not valid[i] else "#c5ece5"
            a, b = u(max(a,xmin)), u(min(b,xmax))
            pen.rectangle((a*scale,top*scale,max(b,a+2)*scale,bottom*scale), fill=fill)
    for value in np.linspace(ymin, ymax, 4):
        yy = v(value)
        line([(l,yy),(r,yy)], "#d4e2eb", .6)
        text(l-7,yy,f"{value:.3g}" if abs(value)>=.01 else f"{value:.3f}",anchor="rm")
    ticks = np.linspace(xmin, xmax, 6 if width>=580 or not profile and gt else 5)
    for value in ticks:
        xx = u(value)
        line([(xx,bottom),(xx,bottom+4)], MUTED)
        text(xx,bottom+14,f"{value:.4g}" if profile else f"{value:.3g}",anchor="mm")
    text((l+r)/2,height-10,xlabel[language],INK,"mm")
    line([(l,top),(l,bottom),(r,bottom)], "#86a1b4")
    if profile:
        # Retain minima and maxima in each screen column, including short LP periods.
        xx, yy = u(x), v(y)
        if len(x)>width*scale*3:
            edges = np.r_[0, np.flatnonzero(np.diff((xx*scale).astype(int)))+1]
            lo = np.minimum.reduceat(yy,edges)
            hi = np.maximum.reduceat(yy,edges)
            xx, yy = np.repeat(xx[edges],2), np.column_stack((lo,hi)).ravel()
        line(zip(xx,yy), LINE, 1.25)
        for peak,valley in data.get("peaks", ()):
            for idx,color in ((peak,ALERT),(valley,TEAL)):
                if idx>=0 and xmin<=data["distance_um"][idx]<=xmax:
                    a,b = u(data["distance_um"][idx])*scale,v(data[trace][idx])*scale
                    pen.ellipse((a-7,b-7,a+7,b+7),fill=color)
        for a in data.get("refs_um", ()):
            if xmin <= a <= xmax:
                line([(u(a),top),(u(a),bottom)], "#dc8e29", 1.5)
    else:
        line(zip(u(fit_x),v(fit_y)), LINE, 2.2)
        for i,(a,b) in enumerate(zip(u(x),v(y))):
            if valid is not None and not valid[i]:
                line([(a-5,b-5),(a+5,b+5)], ALERT, 2.5)
                line([(a-5,b+5),(a+5,b-5)], ALERT, 2.5)
            else:
                radius = (3.2 if gt else 4.4)*scale
                a,b = a*scale,b*scale
                pen.ellipse((a-radius,b-radius,a+radius,b+radius),fill=TEAL,outline="white",width=scale)
    return image


def report(kind, data):
    if "preview_xy" in data:
        return plot(kind,data,False,900,360)
    result = Image.new("RGB",(1800,1080),"#d6e1eb")
    for i,profile in enumerate((True,False)):
        result.paste(plot(kind,data,profile,900,268), (0,544*i))
    return result
