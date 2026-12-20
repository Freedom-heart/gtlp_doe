"""Load cal_lp.m models and apply an isotropic, bounded inverse MTF."""
import numpy as np
from scipy import fft
from scipy.io import loadmat


class LPModel:
    def __init__(self, filename):
        data = loadmat(filename, squeeze_me=True, struct_as_record=False)
        if "lp_model" in data:
            model = data["lp_model"]
            try:
                self.kind = str(model.fit_type).strip().lower()
                self.coeff = np.asarray(model.mtf_coeff, dtype=float).ravel()
                self.f_max = float(model.f_max)
            except (AttributeError, TypeError, ValueError) as error:
                raise ValueError("LP 模型需要 fit_type、mtf_coeff 和 f_max，请检查 cal_lp.m 输出。") from error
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
        if self.kind == "samples":
            return np.interp(f, self.freq, self.response)
        c = self.coeff
        if self.kind.startswith("poly"):
            return np.polyval(c, f)
        if self.kind.startswith("exp"):
            return sum(a * np.exp(b * f) for a, b in c.reshape(-1, 2))
        return c[0] * f ** c[1] + (c[2] if self.kind == "power2" else 0.)

    def correct(self, dose, pixel_um, max_gain=4., report=None):
        if pixel_um is None or not np.isfinite(pixel_um) or pixel_um <= 0:
            raise ValueError("启用 LP 时请填写正的曝光像素尺寸（μm/像素），请勿填仪器采样间距。")
        if not np.isfinite(max_gain) or max_gain < 1:
            raise ValueError("最大 LP 倍数必须为有限数且至少为 1。")
        rows, cols = dose.shape
        fy = fft.fftfreq(rows, d=pixel_um)
        fx = fft.rfftfreq(cols, d=pixel_um)
        spectrum = fft.rfft2(dose)
        peak = 1.
        bins = 0
        # Bound temporary storage on large exposure maps. Never evaluate power fits at DC.
        for start in range(0, rows, 256):
            block = spectrum[start:start + 256]
            radius = np.hypot(fy[start:start + 256, None], fx)
            inside = (radius > 0) & (radius <= self.f_max)
            if not inside.any():
                continue
            with np.errstate(over="ignore", invalid="ignore"):
                response = self.mtf(radius[inside])
            if not np.isfinite(response).all() or np.any(response <= 0):
                raise ValueError("标定范围内 MTF 出现非正值或无效值，请检查拟合，或改用 f0/mod 采样文件。")
            gain = 1. / np.clip(response, 1. / max_gain, 1.)
            block[inside] *= gain
            peak = max(peak, gain.max())
            bins += int(inside.sum())
        if report is not None:
            report.update(f_max=self.f_max, peak_gain=peak, band_bins=bins)
        if peak == 1.:
            return dose
        return fft.irfft2(spectrum, s=dose.shape)
