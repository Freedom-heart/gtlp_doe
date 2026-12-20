import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.io import loadmat

if __package__:
    from .lp import LPModel
else:
    from lp import LPModel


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
        self.mode = "samples"

    def depth_to_dose(self, depth_um):
        depth_um = np.asarray(depth_um, dtype=np.float64)
        if self.mode == "polynomial":
            values = np.clip(depth_um, self.inverse_min, self.inverse_max)
            return _polyval(values, self.inverse_coefficients)
        return np.interp(depth_um, self.inverse_depth, self.inverse_dose)

    @property
    def depth_limits(self):
        if self.mode == "polynomial":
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
                  lp_model=None, pixel_um=None, max_gain=4., report=None):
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
        corrected = lp_model.correct(dose, pixel_um, max_gain, report)
        # Avoid turning FFT round-off near an integer into a one-level error.
        if corrected is not dose:
            dose = np.round(corrected, 10)
    if not np.isfinite(dose).all():
        raise ValueError("计算结果无效，请检查 GT/LP 标定文件。")
    if report is not None:
        report["dose_clipped"] = int(np.count_nonzero((dose < 0) | (dose > 255)))
    return np.clip(dose, 0, 255).astype(np.uint8)


def convert_file(gt_file, input_file, output_file, input_type="phase", lp_file="", key="", wavelength_nm=650.0, refractive_index=1.62, height_offset_um=0.0,
                 pixel_um=None, max_gain=4., report=None):
    model = GTModel(gt_file)
    lp_model = load_lp(lp_file) if lp_file else None
    values = load_input(input_file, key)
    result = convert_array(model, values, input_type, wavelength_nm, refractive_index, height_offset_um,
                           lp_model, pixel_um, max_gain, report)
    output = Path(output_file)
    if any(output.resolve() == Path(src).resolve() for src in (gt_file, input_file, lp_file) if src):
        raise ValueError("输出不能覆盖输入或标定文件。")
    output.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(result).save(output, format="BMP")
    return result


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
    parser.add_argument("--pixel-um", type=float, help="启用 LP 时必填，曝光像素尺寸（μm/像素）")
    parser.add_argument("--max-gain", type=float, default=4., help="最大 LP 倍数，默认 4")
    args = parser.parse_args()
    report = {}
    convert_file(args.gt, args.input, args.output, args.type, args.lp, args.key, args.wavelength, args.index, args.offset,
                 args.pixel_um, args.max_gain, report)
    if args.lp:
        print(f"GT + LP，频率上限 {report['f_max']:g} μm⁻¹，频率网格最大增益 {report['peak_gain']:.4g} 倍")
    else:
        print("仅 GT，未启用 LP")
    print(f"深度超出 GT 范围 {report['depth_clipped']} 像素，灰度截断 {report['dose_clipped']} 像素。")


if __name__ == "__main__":
    main()
