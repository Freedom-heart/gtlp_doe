"""Load cal_lp.m models and apply an isotropic, bounded inverse MTF."""
import numpy as np
from scipy import fft
from scipy.io import loadmat
if __package__:
    from .fitting import LP_TYPES, mtf_function
else:
    from fitting import LP_TYPES, mtf_function


GAIN_CAPS = (1.5, 2., 2.5, 3., 3.5, 4.)


def gain_caps(value):
    if value == "auto":
        return GAIN_CAPS
    try:
        cap = float(value)
    except (ValueError, TypeError):
        cap = np.nan
    if not np.isfinite(cap) or cap < 1:
        raise ValueError("增益上限请选择自适应，或填写不小于 1 的有限数。")
    return (cap,)


def quantize(dose, report):
    """The exact image sent to the forward model is also the BMP payload."""
    if not np.isfinite(dose).all():
        raise ValueError("计算结果无效，请检查 GT/LP 标定文件。")
    if report is not None:
        count = int(np.count_nonzero((dose < 0) | (dose > 255)))
        report.update(dose_clipped=count, clip_ratio=count/dose.size)
    return np.clip(dose, 0, 255).astype(np.uint8)


def _band_rmse(image, target, response, band):
    """Parseval RMS in dose units over the image, including DC and both FFT halves."""
    error = fft.rfft2(image)
    error *= response
    error -= target
    error[~band] = 0.
    # Only positive x frequencies with a distinct conjugate partner count twice.
    stop = -1 if image.shape[1] % 2 == 0 else None
    def energy(z):
        return np.sum(np.abs(z)**2, dtype=np.float64)
    total = energy(error[:, 0]) + 2 * energy(error[:, 1:stop])
    if stop == -1:
        total += energy(error[:, -1])
    return float(np.sqrt(total) / image.size)


class LPModel:
    def __init__(self, filename):
        data = loadmat(filename, squeeze_me=True, struct_as_record=False)
        self.gt_id = str(data.get("gt_id",""))
        self.pattern_id = str(data.get("pattern_id", ""))
        if self.pattern_id == "0920-reviewed":
            raise ValueError("旧版 0920 LP 的像素标注有误，请重新加载新版 0.5 μm 的 GT 和 LP 标定表。")
        self.pixel_um = float(data["pixel_um"]) if "pixel_um" in data else None
        if "lp_model" in data:
            model = data["lp_model"]
            try:
                self.kind = str(model.fit_type).strip().lower()
                self.coeff = np.asarray(model.mtf_coeff, dtype=float).ravel()
                self.f_max = float(model.f_max)
            except (AttributeError, TypeError, ValueError) as error:
                raise ValueError("LP 模型需要 fit_type、mtf_coeff 和 f_max，请检查 cal_lp.m 输出。") from error
            if hasattr(model,"f_min"):
                lo = float(model.f_min)
                if not 0 < lo < self.f_max or not np.isfinite(self.f_max) or self.kind not in LP_TYPES:
                    raise ValueError("LP 模型频率范围或类型无效。")
                self.fitted = mtf_function(self.kind,self.coeff,lo)
                return
            sizes = {"exp1": 2, "exp2": 4, "power1": 2, "power2": 3,
                     "poly2": 3, "poly3": 4, "poly5": 6}
            if self.kind not in sizes or self.coeff.size != sizes[self.kind]:
                raise ValueError(f"不支持的 LP 拟合类型或系数个数不匹配（{self.kind}）。")
            if not np.isfinite(self.coeff).all() or not np.isfinite(self.f_max) or self.f_max <= 0:
                raise ValueError("LP 系数必须有限，f_max 必须为正数。")
        elif "f0" in data and "mod" in data:
            f = np.asarray(data["f0"], dtype=float).ravel()
            m = np.asarray(data["mod"], dtype=float).ravel()
            if (f.size != m.size or f.size < 2 or not np.isfinite(f).all()
                    or not np.isfinite(m).all() or np.any(f < 0) or np.any(m <= 0)
                    or np.unique(f).size != f.size):
                raise ValueError("请检查 f0 和 mod，频率须非负且不重复，响应须为正，至少两对有效数据。")
            idx = np.argsort(f)
            self.freq, self.response = f[idx], m[idx] / m.max()
            self.f_max = self.freq[-1]
            self.kind = "samples"
            if self.freq[0] > 0:
                self.freq = np.r_[0., self.freq]
                self.response = np.r_[1., self.response]
        else:
            raise ValueError("请选择 cal_lp.m 的 lp_model 或含 f0 和 mod 的标定文件。")

    def mtf(self, f):
        if hasattr(self,"fitted"):
            return self.fitted(f)
        if self.kind == "samples":
            return np.interp(f, self.freq, self.response)
        c = self.coeff
        if self.kind.startswith("poly"):
            return np.polyval(c, f)
        if self.kind.startswith("exp"):
            return sum(a * np.exp(b * f) for a, b in c.reshape(-1, 2))
        return c[0] * f ** c[1] + (c[2] if self.kind == "power2" else 0.)

    def _prepare(self, dose, pixel_um):
        if pixel_um is None or not np.isfinite(pixel_um) or pixel_um <= 0:
            raise ValueError("启用 LP 时请填写正的曝光像素尺寸（μm/像素），请勿填仪器采样间距。")
        rows, cols = dose.shape
        fy = fft.fftfreq(rows, d=pixel_um)
        fx = fft.rfftfreq(cols, d=pixel_um)
        target = fft.rfft2(dose)
        response = np.ones(target.shape)
        band = np.empty(target.shape, dtype=bool)
        # Keep unit gain at DC and outside calibration. Exclude only the latter from scoring.
        for start in range(0, rows, 256):
            radius = np.hypot(fy[start:start + 256, None], fx)
            inside = radius <= self.f_max
            band[start:start + 256] = inside
            inside &= radius > 0
            if not inside.any():
                continue
            with np.errstate(over="ignore", invalid="ignore"):
                measured = self.mtf(radius[inside])
            if not np.isfinite(measured).all() or np.any(measured <= 0):
                raise ValueError("标定范围内 MTF 出现非正值或无效值，请检查拟合，或改用 f0/mod 采样文件。")
            response[start:start + 256][inside] = np.minimum(measured, 1.)
        return target, response, band

    def forward(self, image, pixel_um):
        """Predict only calibrated frequencies and DC from the quantized exposure."""
        spectrum, response, band = self._prepare(image.astype(float), pixel_um)
        spectrum[~band] = 0
        return fft.irfft2(spectrum * response, s=image.shape)

    @staticmethod
    def _correct(dose, target, response, cap, trial):
        gain = np.maximum(response, 1./cap)
        np.reciprocal(gain, out=gain)
        trial["peak_gain"] = float(gain.max())
        if trial["peak_gain"] == 1.:
            return dose
        spectrum = target * gain
        return fft.irfft2(spectrum, s=dose.shape, overwrite_x=True)

    def correct(self, dose, pixel_um, max_gain=4., report=None):
        """Floating-point correction at one fixed cap, for diagnostics."""
        caps = gain_caps(max_gain)
        if len(caps) != 1:
            raise ValueError("自适应模式需量化后评分，请使用 render。")
        target, response, band = self._prepare(dose, pixel_um)
        trial = dict(f_max=self.f_max, band_bins=int(band.sum())-1)
        corrected = self._correct(dose, target, response, caps[0], trial)
        if report is not None:
            report.update(trial)
        return corrected

    def render(self, dose, pixel_um, max_gain="auto", report=None, progress=None):
        """Scan independently for each pattern and keep only the winning 8-bit image."""
        caps = gain_caps(max_gain)
        target, response, band = self._prepare(dose, pixel_um)
        scan = []
        best = None
        for step, cap in enumerate(caps, 1):
            if progress is not None:
                progress(step, len(caps), cap)
            trial = {"max_gain": cap}
            corrected = self._correct(dose, target, response, cap, trial)
            if corrected is not dose:
                # Avoid one-level errors near integers from the inverse FFT.
                np.round(corrected, 10, out=corrected)
            image = quantize(corrected, trial)
            del corrected
            trial["rmse"] = _band_rmse(image, target, response, band)
            scan.append(trial)
            rank = (trial["rmse"], trial["dose_clipped"], cap)
            if best is None or rank < best:
                best, winner, selected = rank, image, trial
        if report is not None:
            report.update(selected, scan=scan, f_max=float(self.f_max), band_bins=int(band.sum())-1)
        return winner


def scan_summary(report):
    lines = ["增益上限      剂量 RMSE      灰度超限比例"]
    for row in report["scan"]:
        mark = "  ← 选中" if row["max_gain"] == report["max_gain"] else ""
        lines.append(f"{row['max_gain']:g} 倍          {row['rmse']:.5f}          {row['clip_ratio']:.2%}{mark}")
    return "\n".join(lines)
