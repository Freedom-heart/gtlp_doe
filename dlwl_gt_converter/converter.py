import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.io import loadmat


def _value(source, name):
    if isinstance(source, dict):
        return source[name]
    if hasattr(source, name):
        return getattr(source, name)
    if isinstance(source, np.ndarray) and source.dtype.names and name in source.dtype.names:
        return source[name].item()
    raise KeyError(name)


def _array(value):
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
        valid = np.isfinite(dose) & np.isfinite(depth) & (dose >= 0) & (dose <= 255)
        dose = dose[valid]
        depth = depth[valid]
        if dose.size < 2:
            raise ValueError("GT 数据不足")
        dose_order = np.argsort(dose)
        self.max_depth_um = float(np.interp(255.0, dose[dose_order], depth[dose_order]))
        depth_order = np.argsort(depth)
        inverse_depth, unique_indices = np.unique(depth[depth_order], return_index=True)
        self.inverse_depth = inverse_depth
        self.inverse_dose = dose[depth_order][unique_indices]
        self.mode = "samples"

    def depth_to_dose(self, depth_um):
        depth_um = np.asarray(depth_um, dtype=np.float64)
        if self.mode == "polynomial":
            values = np.clip(depth_um, self.inverse_min, self.inverse_max)
            return _polyval(values, self.inverse_coefficients)
        return np.interp(depth_um, self.inverse_depth, self.inverse_dose)

    def height_to_dose(self, height_um):
        return self.depth_to_dose(self.max_depth_um - np.asarray(height_um, dtype=np.float64))


def load_lp(filename):
    data = loadmat(filename, squeeze_me=True, struct_as_record=False)
    if "lp_model" not in data and not ("f0" in data and "mod" in data):
        raise ValueError("LP 文件格式不受支持")
    return data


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


def convert_array(model, values, input_type, wavelength_nm=650.0, refractive_index=1.62, height_offset_um=0.0):
    values = np.asarray(values, dtype=np.float64)
    if input_type == "phase":
        if refractive_index == 1:
            raise ValueError("折射率不能等于 1")
        height_um = values / (2 * np.pi) * wavelength_nm * 1e-3 / (refractive_index - 1)
        dose = model.height_to_dose(height_um + height_offset_um)
    elif input_type == "gray_phase":
        if refractive_index == 1:
            raise ValueError("折射率不能等于 1")
        phase = values / 255.0 * 2 * np.pi
        height_um = phase / (2 * np.pi) * wavelength_nm * 1e-3 / (refractive_index - 1)
        dose = model.height_to_dose(height_um + height_offset_um)
    elif input_type == "height_um":
        dose = model.height_to_dose(values + height_offset_um)
    elif input_type == "height_m":
        dose = model.height_to_dose(values * 1e6 + height_offset_um)
    elif input_type == "depth_um":
        dose = model.depth_to_dose(values)
    else:
        raise ValueError("输入类型不受支持")
    return np.clip(dose, 0, 255).astype(np.uint8)


def convert_file(gt_file, input_file, output_file, input_type="phase", lp_file="", key="", wavelength_nm=650.0, refractive_index=1.62, height_offset_um=0.0):
    model = GTModel(gt_file)
    if lp_file:
        load_lp(lp_file)
    values = load_input(input_file, key)
    result = convert_array(model, values, input_type, wavelength_nm, refractive_index, height_offset_um)
    output = Path(output_file)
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
    args = parser.parse_args()
    convert_file(args.gt, args.input, args.output, args.type, args.lp, args.key, args.wavelength, args.index, args.offset)


if __name__ == "__main__":
    main()
