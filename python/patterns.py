"""Physical layout shared by GTLP exposure, CSV calibration and compensation."""
import argparse
import csv
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

WIDTHS = (20, 30, 36, 40, 48, 56, 60, 64, 180)
PERIODS_1 = (2, 3, 4, 5, 6, 8, 10, 16, 60)
PERIODS_HALF = (1, 2, 3, 4, 6, 8, 10, 16, 60)


@dataclass(frozen=True)
class Pattern:
    pixel_um: float
    periods_um: tuple
    widths_um: tuple
    amplitude: float = .25
    count: int = 35
    gt_side_um: float = 60.
    gt_gap_um: float = 40.
    lp_gap_um: float = 20.

    @classmethod
    def preset(cls, line_um=1., pixel_um=None, shortest_um=None):
        if line_um not in (.5, 1., 2.):
            raise ValueError("请选择 0.5、1 或 2 μm 最小线宽。")
        pixel = line_um if pixel_um is None else pixel_um
        shortest = 2*line_um if shortest_um is None else shortest_um
        if shortest == 1:
            return cls(pixel, PERIODS_HALF, WIDTHS)
        scale = shortest/2
        return cls(pixel, tuple(t*scale for t in PERIODS_1),
                   tuple(w*scale for w in WIDTHS))

    @classmethod
    def custom(cls, pixel_um, periods):
        """A list overrides the shortest-period shortcut. Reuse standard layouts."""
        periods = tuple(map(float,periods))
        if len(periods)<2:
            raise ValueError("自定义 LP 请至少填写两个递增周期。")
        base = cls.preset(pixel_um=pixel_um,shortest_um=periods[0])
        if periods==base.periods_um:
            return base
        return cls(pixel_um,periods,tuple(max(20.,4*t) for t in periods))

    def __post_init__(self):
        if not np.isfinite(self.pixel_um) or self.pixel_um <= 0:
            raise ValueError("曝光像素须为正数，单位 μm。")
        if not isinstance(self.count, int) or not 3 <= self.count <= 256:
            raise ValueError("GT 有效块数须为 3～256 的整数。")
        if not 0 < self.amplitude <= 1:
            raise ValueError("LP 振幅须在 (0, 1] 内。")
        if len(self.periods_um) != len(self.widths_um) or len(self.periods_um) < 2:
            raise ValueError("周期和段宽须一一对应，至少两个周期。")
        if not np.isfinite(self.periods_um).all() or np.any(np.diff(self.periods_um) <= 0):
            raise ValueError("LP 周期须有限且从小到大排列。")
        for t, w in zip(self.periods_um, self.widths_um):
            if t < 2*self.pixel_um:
                raise ValueError(f"周期 {t:g} μm 不足两个像素。请将曝光像素减至 {t/2:g} μm 或更小，或增大周期。")
            if not np.isfinite(w) or w < 2*t:
                raise ValueError(f"周期 {t:g} μm 至少需要两个周期的段宽。")
        sizes = [self.gt_side_um, self.gt_gap_um, self.lp_gap_um, 7.5]
        if not np.isfinite(sizes).all() or min(sizes) < self.pixel_um/2:
            raise ValueError("尺寸过小，无法在该像素间距下生成图案。")

    @classmethod
    def load(cls, path):
        return cls(**json.loads(Path(path).read_text(encoding="utf-8-sig")))

    @property
    def identity(self):
        fields = [self.pixel_um, self.count, self.gt_side_um, self.gt_gap_um,
                  self.amplitude, self.lp_gap_um, *self.periods_um, *self.widths_um]
        return hashlib.sha256(json.dumps(list(map(float, fields))).encode()).hexdigest()

    def metadata(self):
        return dict(pattern_id=self.identity, pixel_um=self.pixel_um)

    def px(self, length):
        return int(np.floor(length / self.pixel_um + .5))

    @property
    def margin(self):
        return 2*self.px(7.5)+self.px(15)

    @property
    def pitch(self):
        return self.px(self.gt_side_um)+self.px(self.gt_gap_um)

    @property
    def lp_start(self):
        return self.margin + (self.count+2)*self.pitch

    def bands(self):
        """Pixel intervals relative to LP. Both cosine endpoints occupy pixels."""
        start = 0
        for t, width in zip(self.periods_um, self.widths_um):
            stop = start + int(np.floor(width/self.pixel_um + 1e-9)) + 1
            yield start, stop, t
            start = stop + self.px(self.lp_gap_um)

    def scanline(self):
        bands = list(self.bands())
        side, pad = self.px(self.gt_side_um), self.margin
        width = self.lp_start + bands[-1][1] + self.px(100) + pad
        if width * (side+2*pad) > 256_000_000:
            raise ValueError("图像过大，请核对单位、曝光像素和块数。")
        row = np.zeros(width, dtype=np.uint8)
        levels = np.r_[255, np.floor(np.linspace(0, 255, self.count))[::-1], 255]
        for i, level in enumerate(levels):
            left = pad+i*self.pitch
            row[left:left+side] = level
        # The supplied masks use a common amplitude, not per-block min/max stretching.
        lp = np.full(bands[-1][1], 127.5*(1-self.amplitude))
        for start, stop, period in bands:
            x = np.arange(stop-start)*self.pixel_um
            lp[start:stop] = 127.5 + (.5 - .5*np.cos(2*np.pi/period*x) - .5)*255*self.amplitude
        values = np.floor(lp+.5).astype(np.uint8)
        if any(np.ptp(values[a:b]) == 0 for a,b,_ in bands):
            raise ValueError("量化后出现无调制波段，请修改振幅或采样设置。")
        row[self.lp_start:self.lp_start+len(lp)] = values
        return row, side+2*pad

    def raster(self):
        row, height = self.scanline()
        pad, side = self.margin, self.px(self.gt_side_um)
        image = np.zeros((height, len(row)), dtype=np.uint8)
        image[pad:pad+side] = row
        return image

    def generate(self, directory):
        directory = Path(directory)
        names = ("pattern.json", "GTLP.bmp", "GT_blocks.csv", "LP_bands.csv")
        if any((directory/name).exists() for name in names):
            raise FileExistsError("该目录已有标定文件，请选择新目录，避免覆盖旧批次。")
        image = self.raster()
        directory.mkdir(parents=True, exist_ok=True)
        Image.fromarray(image).save(directory/"GTLP.bmp")
        with (directory/"GT_blocks.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["编号","用途","灰度","中心_um"])
            for i in range(self.count+2):
                x = self.margin + i*self.pitch + self.px(self.gt_side_um)/2
                writer.writerow([i, "定位" if i in (0,self.count+1) else "标定",
                                 image[len(image)//2,int(x)], x*self.pixel_um])
        with (directory/"LP_bands.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["编号","周期_um","频率_per_um","每周期像素","全图起点_px","终点_px_不含","LP相对起点_um","LP相对终点_um_不含"])
            for i,(a,b,t) in enumerate(self.bands(),1):
                writer.writerow([i,t,1/t,t/self.pixel_um,self.lp_start+a,self.lp_start+b,
                                 a*self.pixel_um,b*self.pixel_um])
        path = directory/"pattern.json"
        path.write_text(json.dumps(asdict(self),indent=2)+"\n",encoding="utf-8")
        return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="生成 GTLP 联合标定 BMP、配置及位置表。")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--line-um", type=float, choices=[.5,1,2], default=1.)
    parser.add_argument("--pixel-um", type=float)
    parser.add_argument("--shortest-um", type=float)
    parser.add_argument("--periods", nargs="+", type=float, help="自定义递增周期列表，单位 μm")
    parser.add_argument("--config", help="按已有 pattern.json 生成")
    args = parser.parse_args()
    try:
        if args.periods:
            if args.config or args.shortest_um is not None:
                parser.error("--periods 与 --config、--shortest-um 不能同时指定")
            design = Pattern.custom(args.line_um if args.pixel_um is None else args.pixel_um,args.periods)
        else:
            design = Pattern.load(args.config) if args.config else Pattern.preset(args.line_um,args.pixel_um,args.shortest_um)
        print("请随测量文件保留配置",design.generate(args.directory))
    except (ValueError, TypeError, OSError) as exc:
        parser.error(str(exc))
