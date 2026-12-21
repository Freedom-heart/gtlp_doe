import argparse
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.io import loadmat

if __package__:
    from .fitting import function, GT_TYPES, invert_forward
    from .lp import LPModel, quantize, scan_summary
else:
    from fitting import function, GT_TYPES, invert_forward
    from lp import LPModel, quantize, scan_summary


def _value(source, name):
    if isinstance(source, dict):
        return source[name]
    if hasattr(source, name):
        return getattr(source, name)
    if isinstance(source, np.ndarray) and source.dtype.names and name in source.dtype.names:
        return source[name].item()
    raise KeyError(name)


def _array(value):
    if not np.isrealobj(value):
        raise ValueError("请输入实数数据。复振幅请先提取相位。")
    return np.asarray(value, dtype=np.float64).squeeze()


def _polyval(values, coefficients):
    result = np.zeros_like(values, dtype=np.float64) + coefficients[0]
    for coefficient in coefficients[1:]:
        result = coefficient + values * result
    return result


class GTModel:
    def __init__(self, filename):
        data = loadmat(filename, squeeze_me=True, struct_as_record=False)
        self.gt_id = ""
        if "gt_model" in data and hasattr(data["gt_model"], "dose_type"):
            m = data["gt_model"]
            digest = hashlib.sha256()
            for k in ("dose","gt"):
                kind = str(getattr(m,k+"_type"))
                linked = k=="gt" and kind=="inverse"
                if not linked and kind not in GT_TYPES:
                    raise ValueError("未知 GT 模型。")
                coeff = np.array([]) if linked else _array(getattr(m,k+"_coeff")).ravel()
                bounds = _array(getattr(m,k+"_x")).ravel()
                if bounds.size != 2 or not np.isfinite(bounds).all() or bounds[0]>=bounds[1]:
                    raise ValueError("无效 GT 拟合范围。")
                digest.update(kind.encode()+np.r_[bounds,coeff].astype("<f8").tobytes())
                if linked:
                    nodes = _array(m.dose_coeff).ravel() if m.dose_type=="linear" else None
                    fn = invert_forward(self.dose_fn,self.dose_limits,nodes)
                else:
                    fn = function(kind,coeff)
                setattr(self,k+"_fn",fn)
                setattr(self,k+"_limits",bounds)
            self.gt_id = digest.hexdigest()
            self.mode = f"{m.dose_type} / {m.gt_type}"
            self.inverse_min,self.inverse_max = self.gt_limits
            self.max_depth_um = float(self.dose_to_depth(255.))
            if not self.max_depth_um>0 or not np.isfinite(self.max_depth_um):
                raise ValueError("GT 最大深度无效。")
            self.pattern_id = str(data.get("pattern_id",""))
            self.pixel_um = float(data["pixel_um"]) if "pixel_um" in data else None
            return
        self.pattern_id = str(data.get("pattern_id", ""))
        self.pixel_um = float(data["pixel_um"]) if "pixel_um" in data else None
        if "gt_model" in data:
            model = data["gt_model"]
            dose_range = _array(_value(model, "dose_x")).reshape(-1)
            dose_coefficients = _array(_value(model, "dose_coeff")).reshape(-1)
            inverse_range = _array(_value(model, "gt_x")).reshape(-1)
            self.inverse_coefficients = _array(_value(model, "gt_coeff")).reshape(-1)
            params = (dose_range, inverse_range, dose_coefficients, self.inverse_coefficients)
            if (any(not a.size or not np.isfinite(a).all() for a in params)
                    or dose_range[0] >= dose_range[-1] or inverse_range[0] >= inverse_range[-1]):
                raise ValueError("GT 多项式系数或标定范围无效。")
            dose_255 = np.clip(255.0, dose_range[0], dose_range[-1])
            self.max_depth_um = float(_polyval(np.asarray(dose_255), dose_coefficients))
            self.inverse_min = float(inverse_range[0])
            self.inverse_max = float(inverse_range[-1])
            self.dose_coefficients = dose_coefficients
            self.dose_limits = dose_range[[0,-1]]
            self.mode = "polynomial"
            return
        if "dose" in data and "dep_list" in data:
            dose = _array(data["dose"]).reshape(-1)
            depth = _array(data["dep_list"]).reshape(-1)
        elif "dose" in data and "depth" in data:
            dose = _array(data["dose"]).reshape(-1)
            depth = _array(data["depth"]).reshape(-1)
        else:
            raise ValueError("GT 文件格式不受支持")
        if dose.size != depth.size:
            raise ValueError("GT 灰度与深度数据长度不同。")
        valid = np.isfinite(dose) & np.isfinite(depth) & (dose >= 0) & (dose <= 255)
        dose = dose[valid]
        depth = depth[valid]
        if dose.size < 2:
            raise ValueError("GT 数据不足")
        dose_order = np.argsort(dose)
        self.max_depth_um = float(np.interp(255.0, dose[dose_order], depth[dose_order]))
        depth_order = np.argsort(depth)
        inverse_depth, unique_indices = np.unique(depth[depth_order], return_index=True)
        if inverse_depth.size < 2:
            raise ValueError("GT 至少需要两个不同深度。")
        self.inverse_depth = inverse_depth
        self.inverse_dose = dose[depth_order][unique_indices]
        self.forward_dose = dose[dose_order]
        self.forward_depth = depth[dose_order]
        self.mode = "samples"

    def dose_to_depth(self, dose):
        if hasattr(self,"dose_fn"):
            return np.maximum(0.,self.dose_fn(np.clip(dose,*self.dose_limits)))
        if self.mode == "polynomial":
            return _polyval(np.clip(dose, *self.dose_limits), self.dose_coefficients)
        return np.interp(dose, self.forward_dose, self.forward_depth)

    def depth_to_dose(self, depth_um):
        if hasattr(self, "gt_fn"):
            return np.clip(self.gt_fn(np.clip(depth_um,*self.gt_limits)),*self.dose_limits)
        depth_um = np.asarray(depth_um, dtype=np.float64)
        if self.mode == "polynomial":
            values = np.clip(depth_um, self.inverse_min, self.inverse_max)
            return _polyval(values, self.inverse_coefficients)
        return np.interp(depth_um, self.inverse_depth, self.inverse_dose)

    @property
    def depth_limits(self):
        if hasattr(self,"gt_fn") or self.mode == "polynomial":
            return self.inverse_min, self.inverse_max
        return self.inverse_depth[0], self.inverse_depth[-1]

    def height_to_dose(self, height_um):
        return self.depth_to_dose(self.max_depth_um - np.asarray(height_um, dtype=np.float64))


def load_lp(filename):
    return LPModel(filename)


def _select_numeric(data, key):
    if key:
        if key not in data:
            raise ValueError(f"找不到变量: {key}")
        value = data[key]
    else:
        candidates = []
        for name, candidate in data.items():
            if name.startswith("__"):
                continue
            array = np.asarray(candidate)
            if np.issubdtype(array.dtype, np.number) and array.size:
                candidates.append((array.size, candidate))
        if not candidates:
            raise ValueError("输入文件中没有数值矩阵")
        value = max(candidates, key=lambda item: item[0])[1]
    result = _array(value)
    if result.ndim != 2:
        raise ValueError("输入数据必须是二维矩阵")
    return result


def load_input(filename, key=""):
    path = Path(filename)
    suffix = path.suffix.lower()
    if suffix == ".npy":
        result = _array(np.load(path, allow_pickle=False))
    elif suffix == ".npz":
        with np.load(path, allow_pickle=False) as data:
            result = _select_numeric(dict(data), key)
    elif suffix == ".mat":
        result = _select_numeric(loadmat(path, squeeze_me=True, struct_as_record=False), key)
    else:
        result = np.asarray(Image.open(path).convert("L"), dtype=np.float64)
    if result.ndim != 2:
        raise ValueError("输入数据必须是二维矩阵")
    if not np.all(np.isfinite(result)):
        raise ValueError("输入数据包含无效数值")
    return result


def convert_array(model, values, input_type, wavelength_nm=650.0, refractive_index=1.62, height_offset_um=0.0,
                  lp_model=None, pixel_um=None, max_gain="auto", report=None, progress=None):
    values = np.asarray(values, dtype=np.float64)
    if values.ndim != 2 or not values.size or not np.isfinite(values).all():
        raise ValueError("输入必须为非空且有限的二维矩阵。")
    if input_type in ("phase", "gray_phase"):
        if not np.isfinite(wavelength_nm) or wavelength_nm <= 0 or not np.isfinite(refractive_index) or refractive_index <= 1:
            raise ValueError("波长需为正，材料折射率需大于 1。")
        if input_type == "gray_phase" and (values.min() < 0 or values.max() > 255):
            raise ValueError("灰度相位仅接受 0～255，请核对输入类型。")
        phase = values / 255. * 2 * np.pi if input_type == "gray_phase" else values
        cycles = phase / (2 * np.pi)
        height_um = cycles * wavelength_nm * 1e-3 / (refractive_index - 1)
    elif input_type in ("height_um", "height_m"):
        height_um = values * (1e6 if input_type == "height_m" else 1.)
    elif input_type != "depth_um":
        raise ValueError("输入类型不受支持")
    depth = values if input_type == "depth_um" else model.max_depth_um - (height_um + height_offset_um)
    if not np.isfinite(depth).all():
        raise ValueError("深度无效，请检查高度偏移及 GT 参数。")
    dose = model.depth_to_dose(depth)
    if report is not None:
        low, high = model.depth_limits
        report.clear()
        report["depth_clipped"] = int(np.count_nonzero((depth < low) | (depth > high)))
    if lp_model is not None:
        if lp_model.gt_id and lp_model.gt_id != model.gt_id:
            raise ValueError("LP 使用的 GT 拟合模型不同，请用当前 GT 重新标定 LP。")
        if model.pattern_id and lp_model.pattern_id and model.pattern_id != lp_model.pattern_id:
            raise ValueError("GT 与 LP 标定图案不一致。")
        for calibration in (model, lp_model):
            pitch = calibration.pixel_um
            if pitch is not None:
                if pixel_um is None:
                    pixel_um = pitch
                if not np.isclose(pixel_um, pitch):
                    raise ValueError(f"曝光像素与标定记录 {pitch:g} μm 不符，请检查配置。")
        return lp_model.render(dose, pixel_um, max_gain, report, progress)
    return quantize(dose, report)


def convert_file(gt_file, input_file, output_file, input_type="phase", lp_file="", key="", wavelength_nm=650.0, refractive_index=1.62, height_offset_um=0.0,
                 pixel_um=None, max_gain="auto", report=None, progress=None, predict=False):
    model = GTModel(gt_file)
    lp_model = load_lp(lp_file) if lp_file else None
    if pixel_um is None and lp_model is not None:
        pixel_um = lp_model.pixel_um or model.pixel_um
    values = load_input(input_file, key)
    result = convert_array(model, values, input_type, wavelength_nm, refractive_index, height_offset_um,
                           lp_model, pixel_um, max_gain, report, progress)
    output = Path(output_file)
    targets = [output]
    if predict:
        targets.extend(prediction_paths(output))
    if any(Path(src).resolve() == dest.resolve() for src in (gt_file, input_file, lp_file) if src for dest in targets):
        raise ValueError("输出不能覆盖输入或标定文件。")
    output.parent.mkdir(parents=True, exist_ok=True)
    if predict:
        effective = lp_model.forward(result, pixel_um) if lp_model else result
        depth = model.dose_to_depth(effective)
        np.save(targets[1], depth)
        np.save(targets[2], model.max_depth_um-depth)
    Image.fromarray(result).save(output, format="BMP")
    return result


def prediction_paths(output):
    path = Path(output)
    return [path.with_name(path.stem + suffix) for suffix in ("_depth_um.npy", "_height_um.npy")]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gt", required=True)
    parser.add_argument("--lp", default="")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--type", choices=["phase", "gray_phase", "height_um", "height_m", "depth_um"], default="phase")
    parser.add_argument("--key", default="")
    parser.add_argument("--wavelength", type=float, default=650.0)
    parser.add_argument("--index", type=float, default=1.62)
    parser.add_argument("--offset", type=float, default=0.0)
    parser.add_argument("--pixel-um", type=float, help="可从标定文件读取，曝光像素尺寸（μm/像素）")
    parser.add_argument("--max-gain", default="auto", help="auto 自适应扫描六档（默认），或指定固定上限，例如 2.5")
    parser.add_argument("--predict", action="store_true", help="另存正向模拟深度与高度，单位 μm")
    args = parser.parse_args()
    report = {}
    convert_file(args.gt, args.input, args.output, args.type, args.lp, args.key, args.wavelength, args.index, args.offset,
                 args.pixel_um, args.max_gain, report,
                 lambda i, n, g: print(f"LP 模拟 {i}/{n}，上限 {g:g} 倍", flush=True), predict=args.predict)
    if args.lp:
        print(scan_summary(report))
        print(f"GT + LP，频率上限 {report['f_max']:g} μm⁻¹，频率网格最大增益 {report['peak_gain']:.4g} 倍")
    else:
        print("仅 GT，未启用 LP")
    print(f"深度超出 GT 范围 {report['depth_clipped']} 像素，灰度截断 {report['dose_clipped']} 像素。")


if __name__ == "__main__":
    main()
