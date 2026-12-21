"""Calibration from a 2-D GT height map and a 1-D LP height trace, in µm."""
from itertools import islice
from pathlib import Path
import re

import numpy as np
from scipy import ndimage
from scipy.io import loadmat


def read_measurement(filename, key="", skip=None):
    """Read NPY/MAT or a numeric text block with an optional instrument header."""
    path = Path(filename)
    spacing = {}
    if path.suffix.lower() == ".npy":
        array = np.load(path, allow_pickle=False)
    elif path.suffix.lower() == ".mat":
        data = loadmat(path, squeeze_me=True)
        names = [k for k, v in data.items() if not k.startswith("__")
                 and np.asarray(v).ndim in (1, 2) and np.asarray(v).dtype.kind in "iuf"]
        if not key and len(names) == 1:
            key = names[0]
        if key not in names:
            raise ValueError("请填写 MAT 高度变量名。可选变量 " + "、".join(names))
        array = data[key]
    else:
        with path.open(encoding="utf-8-sig", errors="replace") as stream:
            header = [stream.readline() for _ in range(40)]
        for axis in ("X", "Y"):
            match = re.search(axis + r" resolution \([XY]cv\)\s*=\s*[,;]?\s*([0-9eE.+-]+)", "".join(header), re.I)
            if match:
                spacing[axis] = float(match.group(1))
        if skip is None:
            # Look for a run of numeric rows, not a single number in the metadata.
            def numeric(line):
                fields = re.split(r"[,;\s]+", line.strip().rstrip(",;"))
                try:
                    return len(list(map(float, fields)))
                except ValueError:
                    return 0
            counts = [numeric(line) for line in header]
            skip = next((i for i, n in enumerate(counts[:-2])
                         if n and counts[i:i+3] == [n]*3), None)
        if skip is None or skip < 0:
            raise ValueError("未能找到数据行，请手动填写表头行数。")
        if skip >= len(header):
            with path.open(encoding="utf-8-sig", errors="replace") as stream:
                first = next(islice(stream, skip, skip + 1), "")
        else:
            first = header[skip]
        delimiter = next((c for c in (",", ";", "\t") if c in first), None)
        with path.open(encoding="utf-8-sig", errors="replace") as stream:
            rows = islice(stream, skip, None)
            if delimiter and first.rstrip("\r\n").endswith(delimiter):
                # LEXT appends a delimiter even after the last height.
                rows = (line.rstrip("\r\n").removesuffix(delimiter) for line in rows)
            try:
                # Fast numeric path for large maps, without genfromtxt's Python tuples.
                array = np.loadtxt(rows, delimiter=delimiter, ndmin=2)
            except ValueError:
                stream.seek(0)
                array = np.genfromtxt(stream, skip_header=skip, delimiter=delimiter, ndmin=2)
        if array.shape[1] > 1 and np.isnan(array[:, -1]).all():
            array = array[:, :-1]
    if not np.isrealobj(array):
        raise ValueError("高度数据必须为实数。")
    return np.asarray(array, dtype=float).squeeze(), spacing


def positive(value, name):
    if not np.isfinite(value) or value <= 0:
        raise ValueError(name + "须为正数。")
    return value


def instrument_spacing(data,step):
    """The first column becomes the horizontal axis after transposition."""
    if data.ndim==2 and "X" in step and "Y" in step:
        delta = np.diff(data[:,0])
        if np.allclose(delta,step["Y"],rtol=1e-5,atol=1e-8):
            return {"X":step["Y"],"Y":step["X"]}
    return step


def gt_map(data, instrument=False):
    if data.ndim != 2:
        raise ValueError("GT 需要二维高度矩阵，请检查格式和表头行数。")
    z = data[:, 1:].T if instrument else data
    if min(z.shape) < 2 or not np.isfinite(z).any():
        raise ValueError("GT 高度矩阵太小或没有有效值。")
    return z


def lp_trace(data, dx=None):
    if data.ndim == 1:
        if dx is None:
            raise ValueError("单列 LP 高度必须填写测量步长 Δx（μm）。")
        x, z = np.arange(data.size) * positive(dx, "测量步长"), data
    elif data.ndim == 2 and data.shape[1] == 2:
        x, z = data.T
        if np.all(np.diff(x) < 0):
            x = x[0] - x
        if not np.isfinite(x).all() or not np.all(np.diff(x) > 0):
            raise ValueError("LP 第一列应为严格单调的位置（μm）。")
        x = x - x[0]
    else:
        raise ValueError("LP 需要一维高度，或两列数据（位置、高度）。")
    return clean_trace(x, z)


def clean_trace(x, z):
    valid = np.isfinite(z)
    if valid.sum() < 16 or valid.mean() < .9:
        raise ValueError("截面太短或超过 10% 缺测，请调整取样位置。")
    return x, np.interp(x, x[valid], z[valid])


def auto_line(z):
    """Choose an active row across the long axis. Endpoints are (column, row)."""
    vertical = z.shape[0] > z.shape[1]
    field = z.T if vertical else z
    spread = np.nanstd(np.where(np.isfinite(field), field, np.nan), axis=1)
    active = np.flatnonzero(spread > .65 * np.nanmax(spread))
    if not active.size:
        raise ValueError("未检测到有起伏的 GT 截面，请检查高度数据。")
    row = active[len(active)//2]
    ends = np.array([[0, row], [field.shape[1]-1, row]])
    return ends[:, ::-1] if vertical else ends


def profile(z, ends, dx, dy):
    delta = np.diff(ends, axis=0)[0]
    length = np.linalg.norm(delta * [positive(dx, "Δx"), positive(dy, "Δy")])
    xy = np.linspace(*ends, int(np.ceil(np.linalg.norm(delta))) + 1)
    heights = ndimage.map_coordinates(z, xy.T[::-1], order=1, mode="nearest")
    return clean_trace(np.linspace(0., length, len(xy)), heights)


def depth_trace(x, z, refs=None):
    """Remove tilt from two substrate windows. A depression is positive depth."""
    width = max(2, len(z)//250)
    if refs is None:
        indices = [np.arange(width), np.arange(len(z)-width, len(z))]
    else:
        if len(refs) != 2 or refs[1] <= refs[0]:
            raise ValueError("请从左到右选择两个基底参考点。")
        indices = [np.arange(max(0, i-2), min(i+3, len(z)))
                   for i in (np.argmin(abs(x-r)) for r in refs)]
    x0, x1 = [x[idx].mean() for idx in indices]
    z0, z1 = [np.median(z[idx]) for idx in indices]
    if x1 <= x0:
        raise ValueError("两个基底参考点间距太小。")
    return z0 + (x-x0) * ((z1-z0)/(x1-x0)) - z


def runs(mask):
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)


def calibrate_gt(x, depth, count=35, width=5., markers=None, design=None, *,
                 mean=False, direction="自动", layout="双定位块"):

    if design is not None:
        count = design.count
    if count < 3 or count > min(256, len(x)//2):
        raise ValueError("请核对有效灰度块数，不含首尾两个定位块。")
    if markers is None and layout!="双定位块":
        raise ValueError("请点重选定位块，缺少定位块的一端点选最外侧有效块。")
    if markers is None:
        smooth = ndimage.median_filter(depth, size=3)
        blocks = runs(smooth > .55 * np.percentile(smooth, 99))
        blocks = [(a, b) for a, b in blocks if b-a >= 3]
        if len(blocks) < 2:
            raise ValueError("未识别出两个定位块，请手动点选首尾定位块中心。")
        markers = [np.mean(x[a:b]) for a, b in [blocks[0], blocks[-1]]]
    if len(markers) != 2 or markers[0] >= markers[1]:
        raise ValueError("请从左到右点击两个定位块中心。")
    left,right = {"双定位块":(1,1),"仅左端":(1,0),"仅右端":(0,1),"无定位块":(0,0)}[layout]
    centers = np.linspace(*markers, count+left+right)[left:left+count]
    if design is not None:
        pitch = design.pitch*design.pixel_um
        if abs(centers[1]-centers[0]-pitch) > .08*pitch or width > design.gt_side_um:
            raise ValueError("GT 定位块间距或取样窗与图案不符，请核对截面、步长及配置。")
    if not 0 < width < centers[1]-centers[0]:
        raise ValueError("取样宽度应大于 0 且小于块中心间距。")
    windows = np.stack([centers-width/2, centers+width/2], axis=1)
    pos = np.searchsorted(x, windows)
    if np.any(pos[:, 1] <= pos[:, 0]):
        raise ValueError("取样窗内无数据，请增大取样宽度或检查采样间距。")
    statistic = np.mean if mean else np.median
    measured = np.array([statistic(depth[a:b]) for a, b in pos])
    reversed_scan = (measured[0] > measured[-1]) if direction=="自动" else direction=="递减"
    if reversed_scan:
        measured = measured[::-1]
    # Same integer levels as generate_GT.m, without the two marker blocks.
    levels = np.floor(np.linspace(0, 255, count))
    measured = measured - measured[0]
    if measured[-1] <= 0 or np.corrcoef(levels, measured)[0, 1] < .8:
        raise ValueError("灰度与深度相关性过低，请检查截面、基底、定位块和块数。")
    from fitting import gt_nodes
    dose,unique = gt_nodes(levels,measured)
    result = dict(dose=dose, dep_list=unique, raw_dose=levels, raw_depth=measured,
                  centers_um=centers, descending=int(reversed_scan),
                  distance_um=x, depth_um=depth, windows_um=windows)
    if design is not None:
        result.update(design.metadata())
    return result, windows


def auto_bands(x, depth, count):
    """Find quiet separators between wave blocks, without assuming equal widths."""
    dx = np.median(np.diff(x))
    width = max(3, min(int(round(2./dx)), len(x)//(count*5)))
    avg = ndimage.uniform_filter1d(depth, width)
    std = np.sqrt(np.maximum(0., ndimage.uniform_filter1d(depth**2, width)-avg**2))
    noise = np.percentile(std, 15)
    quiet = std <= max(noise*2.2, np.percentile(std, 98)*.015)
    gaps = [(a, b) for a, b in runs(quiet) if b-a >= width]
    if len(gaps) < count+1:
        raise ValueError("间隔识别不足，请检查周期数量，或手动选取各波段左右边界。")
    gaps = sorted(sorted(gaps, key=lambda g: g[1]-g[0], reverse=True)[:count+1])
    pad = width//2
    return np.array([(x[min(b+pad, len(x)-1)], x[max(0, c-1-pad)]) for (_, b), (c, _) in zip(gaps, gaps[1:])])


def gt_depth(x,z,design,refs=None):
    """Bracket the two deep markers so extra LP pixels cannot tilt the GT baseline."""
    if design and refs is None:
        dx = np.median(np.diff(x))
        side = design.gt_side_um
        # Find abrupt steps across a short distance. The first downward and
        # last upward transitions must enclose the complete pair of markers.
        n = max(1,round(.05*side/dx))
        step = z[n:]-z[:-n]
        if step.size:
            threshold = .55*np.max(abs(step))
            down,up = np.flatnonzero(step < -threshold),np.flatnonzero(step > threshold)
            if len(down) and len(up):
                left,right = x[down[0]+n//2],x[up[-1]+n//2]
                nominal = (design.count+1)*design.pitch*design.pixel_um+side
                if abs((right-left)/nominal-1)<.04:
                    offsets = np.minimum([left-x[0],x[-1]-right],design.gt_gap_um)/2
                    if min(offsets)>n*dx:
                        refs = [left-offsets[0],right+offsets[1]]
    return depth_trace(x,z,refs),refs


def lp_depth(x, z, design, refs=None):
    """Find substrate windows when a scan starts/ends inside a fiducial."""
    depth = depth_trace(x,z,refs)
    if refs is not None or design is None:
        return depth,refs
    try:
        layout_bands(x,depth,design)
        return depth,None
    except ValueError:
        pass
    # Limit the search to the excess scan length. Avoid single spikes and
    # edges by centering each reference in a broad high substrate plateau.
    span = x[-1]-x[0]
    margin = min(.12*span, .45*(span-list(design.bands())[-1][1]*design.pixel_um))
    dx = np.median(np.diff(x))
    if margin < 10*dx:
        return depth,None
    smooth = ndimage.uniform_filter1d(z, max(3,round(min(2.,margin/5)/dx)),mode="nearest")
    tolerance = .04*np.ptp(np.percentile(smooth,[2,98]))
    picked = []
    for side in (x<=x[0]+margin,x>=x[-1]-margin):
        high = np.percentile(smooth[side],95)
        plateaus = runs(side & (smooth >= high-tolerance))
        if not len(plateaus):
            return depth,None
        a,b = max(plateaus,key=lambda r:r[1]-r[0])
        if b-a<5:
            return depth,None
        picked.append(float(x[(a+b)//2]))
    candidate = depth_trace(x,z,picked)
    try:
        bands = layout_bands(x,candidate,design)
    except ValueError:
        return depth,None
    if picked[0]<bands[0,0] and picked[1]>bands[-1,1]:
        return candidate,picked
    return depth,None


def layout_bands(x, depth, design):
    """Anchor the complete LP strip in the scan, keeping every design index."""
    # Require an unexposed margin at each end. Use the contiguous exposed strip,
    # not the order in which a peak finder happened to detect modulations.
    dx = float(np.median(np.diff(x)))
    limit = .18*np.percentile(depth, 98)
    mask = ndimage.binary_closing(depth > limit, iterations=max(1,min(len(x)//10,round(1./dx))))
    spans = runs(mask)
    if len(spans) == 0:
        raise ValueError("找不到 LP 条带，请手动选择各段边界。")
    a, b = max(spans, key=lambda pair: pair[1]-pair[0])
    edges = np.array([(u,v) for u,v,_ in design.bands()])*design.pixel_um
    length = x[b-1]-x[a]+dx
    if abs(length/edges[-1,1]-1) > .05:
        raise ValueError(f"LP 连续条带识别为 {length:.2f} μm，图案要求 {edges[-1,1]:.2f} μm（允许 ±5%）。"
                         "请检查位置单位、线宽、是否扫全两端基底。预设正确时无需 JSON，可在手动 LP 重选两处空白基底或逐段选窗。")
    edges = x[a]+edges*(length/edges[-1,1])
    trim = .06*(edges[:,1]-edges[:,0])
    return edges + np.column_stack((trim,-trim))


MIN_LP_R2 = .35


def calibrate_lp(x, depth, gt, periods=None, amplitude=.25, bands=None, design=None,
                 *, allow_weak=(), prominence=None):
    """Fit every band. Only explicitly reviewed indices may fail the quality check."""
    if design is not None:
        if gt.pattern_id and gt.pattern_id != design.identity:
            raise ValueError("GT 和 LP 不是同一图案配置，请加载匹配的 GT。")
        periods, amplitude = design.periods_um, design.amplitude
        if bands is None:
            bands = layout_bands(x, depth, design)
    periods = np.asarray(periods, dtype=float)
    if (periods.size < 2 or not np.isfinite(periods).all() or min(periods) <= 0
            or np.unique(periods).size != periods.size or not 0 < amplitude <= 1):
        raise ValueError("至少两个不同的正周期，归一化振幅须在 (0, 1] 内。")
    if bands is None:
        bands = auto_bands(x, depth, len(periods))
    bands = np.asarray(bands)
    if bands.shape != (len(periods), 2) or np.any(np.diff(bands.ravel()) <= 0):
        raise ValueError("请从左到右选择每个波段的起点、终点，数量应对应周期列表。")
    dose = gt.depth_to_dose(depth)
    amplitudes, scores, peaks = [], [], []
    if prominence is not None:
        from scipy.signal import find_peaks
        prominence = np.broadcast_to(np.asarray(prominence,float),periods.shape)
        if not np.isfinite(prominence).all() or np.any(prominence<0):
            raise ValueError("峰显著性应为非负数，每段一个或全部共用一个。")
    low, high = gt.depth_limits
    for index, (period, (a, b)) in enumerate(zip(periods, bands), 1):
        mask = (x >= a) & (x <= b)
        t = x[mask]
        if t.size < 8 or t[-1]-t[0] < 1.5*period or np.median(np.diff(t)) >= period/2:
            raise ValueError(f"{period:g} μm 波段太短或采样不足，请核对周期顺序和边界。")
        if np.mean((depth[mask] < low) | (depth[mask] > high)) > .05:
            raise ValueError(f"{period:g} μm 波段超过 GT 深度范围，请核对基底和 GT 文件。")
        # Estimate peak-to-peak dose from all cycles, allowing residual tilt.
        phase = 2*np.pi*(t - t[0])/period
        basis = np.column_stack((np.cos(phase), np.sin(phase), t-t.mean(), np.ones_like(t)))
        y = dose[mask]
        coeff = np.linalg.lstsq(basis, y, rcond=None)[0]
        swing = 2*np.hypot(*coeff[:2])
        # Compare with a tilted baseline so that slope alone cannot pass the check.
        baseline = basis[:, 2:]
        trend = baseline @ np.linalg.lstsq(baseline, y, rcond=None)[0]
        score = 1. - np.var(y-basis@coeff)/max(np.var(y-trend), 1e-15)
        if prominence is not None:
            samples = np.flatnonzero(mask)
            hi,lo = [find_peaks(sign*depth[mask],prominence=prominence[index-1])[0]
                     for sign in (1,-1)]
            if len(hi) and len(lo):
                pair = samples[[hi[0],lo[0]]]
                swing = dose[pair[0]]-dose[pair[1]]
                peaks.append(pair)
            else:
                peaks.append([-1,-1])
                swing = 0.
        if not np.isfinite([swing, score]).all():
            raise ValueError(f"第 {index} 段出现非有限拟合值。")
        if (swing < 1e-8 or score < MIN_LP_R2) and index not in allow_weak and prominence is None:
            raise ValueError(f"第 {index} 段 {period:g} μm 拟合差，请核对周期、扫描方向或手动调整波段。")
        amplitudes.append(swing)
        scores.append(score)
    scores = np.asarray(scores)
    amplitudes = np.asarray(amplitudes)
    valid = (scores >= MIN_LP_R2) & (amplitudes >= 1e-8)
    if prominence is not None:
        valid = amplitudes >= 1e-8
    if valid.sum() < 2:
        raise ValueError("至少需要两个有效波段。")
    result = dict(f0=1./periods[valid], periods_um=periods[valid],
                  mod=amplitudes[valid]/(255.*amplitude), fit_r2=scores[valid],
                  bands_um=bands[valid], amp0=amplitude, band_index=np.flatnonzero(valid)+1,
                  all_periods_um=periods, all_bands_um=bands, all_fit_r2=scores,
                  all_mod=amplitudes/(255.*amplitude), valid_mask=valid,
                  distance_um=x, depth_um=depth, windows_um=bands)
    if design is not None:
        result.update(design.metadata())
    result["dose_trace"] = dose
    if getattr(gt,"gt_id",""):
        result["gt_id"] = gt.gt_id
    if peaks:
        result["peaks"] = np.array(peaks)
    return result, bands
