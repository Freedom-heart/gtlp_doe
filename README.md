# GTLP Studio · 灰度光刻标定与相位转换

## 1. 功能

[下载 Windows x64 单文件 EXE](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/release/gtlp-1.0/windows/GTLP-Studio.exe) · [快速体验数据](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/release/gtlp-1.0/examples/quick-start.zip) · [完整分支 ZIP](https://github.com/Freedom-heart/gtlp_doe/archive/refs/heads/release/gtlp-1.0.zip)

双击 `GTLP-Studio.exe` 即可使用，无需安装 Python 或 MATLAB。三个工具可独立打开，窗口切换会保留各页的设置。已有标定表时可直接从「相位转换」开始。

| 工具 | 输入 | 保存内容 |
| --- | --- | --- |
| 标定图案 | 最小线宽、自定义像素与周期，或已有配置 | 8 位联合图案 `GTLP.bmp`、`pattern.json`、GT 和 LP 位置表 |
| 测量标定 | 同批次的二维 GT 高度 CSV、一维 LP 轮廓 CSV 和图案参数 | `GT.mat`、`LP.mat`，两张实测曲线图和点表。界面显示模型公式、系数和候选模型误差 |
| 相位转换 | `GT.mat`、可选 `LP.mat` 和二维相位 `.npy` | 8 位曝光 BMP，可选预测高度和深度 NPY |

![标定图案页面](examples/screenshots/pattern.png)

[测量标定](examples/screenshots/calibration.png) · [0920 曲线复核](python/test/result/review.png) · [查看相位转换界面](examples/screenshots/conversion.png)

| 目录 | 内容 |
| --- | --- |
| [original](original) | 两套原版代码，包含 [MATLAB 标定程序](original/matlab_gtlp) 和[原版 Python 转换器](original/dlwl_gt_converter) |
| [windows](windows) | x64 桌面软件、校验值和第三方许可 |
| [python](python) | 整合版源码、启动和打包脚本。案例脚本和测试集中在 [python/test](python/test) |
| [examples](examples) | [三档图案和参数表](examples/patterns)、[0920 实测 CSV 与标定结果](examples/0920)、[全模拟示例](examples/simulated) |

**0920 对应 [0.5 μm 图案](examples/patterns/0.5um)。** 原版 MATLAB 的 `cal_lp.m` 默认使用 1 μm 图案的周期表，直接用于这组数据会把前四段的频率标错。整合版按 0.5 μm 配置拟合全部九段。首段设计周期 1 μm，信号过弱，补偿使用第 2～9 段。[查看九段拟合结果](examples/0920/README.md)

## 2. 完整流程

### ① 生成 GTLP 联合图案

GT 在左，LP 在右。GT 含 35 个从高到低的灰度块，首尾各有一个 255 定位块。LP 含九段余弦灰度条纹。每段的空间频率为 **f = 1 / T**，T 用 μm，f 用 μm⁻¹。每周期像素数为 **T / p**，p 是曝光像素边长。

| 最小线宽 | 默认曝光像素 p | LP 周期 T（从左向右，μm） | 最高频率 | 依据 |
| --- | --- | --- | --- | --- |
| [0.5 μm](examples/patterns/0.5um) | 0.5 μm | 1、2、3、4、6、8、10、16、60 | 1 μm⁻¹ | 0.5 μm 原图 |
| [1 μm](examples/patterns/1um) | 1 μm | 2、3、4、5、6、8、10、16、60 | 0.5 μm⁻¹ | 1 μm 原图 |
| [2 μm](examples/patterns/2um) | 2 μm | 4、6、8、10、12、16、20、32、120 | 0.25 μm⁻¹ | 新设计，将 1 μm 档的 LP 周期和段宽加倍 |

两个原图的第一段都是一个暗像素、一个亮像素循环，因此最小线宽对应半个周期。**曝光像素 1 μm 时，最短可表示周期为 2 μm**。如需 1 μm 完整周期，请设曝光像素 ≤ 0.5 μm。自定义时可分别填写最短周期和曝光像素。最短周期为 1 μm 时使用 0.5 μm 图的周期表，其他值按 1 μm 图等比例缩放周期和段宽。需要逐段指定时，编辑一份独立的 `pattern.json`，重新生成整套文件。

程序输出 `GTLP.bmp`、`pattern.json`、`GT_blocks.csv` 和 `LP_bands.csv`。配置记录灰度块数、几何尺寸、曝光像素、周期、段宽和振幅。位置表列出每段频率、像素范围和相对位置。**每次加工都应保留本批实际曝光的 BMP 和配套配置。**

### ② 加工和测量

1. 按配置中的 μm/像素曝光 8 位灰度 BMP，保持原尺寸、灰度和方向。记录设备、镜头、功率、材料和显影条件。
2. **GT 测二维高度。** 扫描整排灰度块及首尾定位块，左右保留未曝光区域，避免把右侧 LP 一起当作基底。导出二维高度 CSV，保留测量步长和单位。
3. **LP 测一维轮廓。** 沿长轴从短周期扫到长周期，覆盖全部九段、间隔和两端基底。导出位置和高度两列 CSV，单位 μm。若方向相反，标定时勾选反向读取。测量步长应小于最短周期的一半，建议每周期采集多个点。

### ③ 提取 GT 和 LP

**标准图案无需载入 `pattern.json`。** 三个工具独立。在「测量标定」页按实际加工参数选择预设，或填写曝光像素和最短周期。0920 选 0.5 μm 档，曝光像素 0.5 μm，最短周期 1 μm，GT 步长留空。若加工时还改过周期表、段宽、间隔、块数或振幅，请载入原配置。

**LP 长度检查。** 软件核对连续曝光条带的长度，扫描两端留白不计入。0920 设计长 698.5 μm，允许偏差 ±5%。起点包含定位块时，用扫描端点估计基底可能只找到单个波段。新版会在两侧寻找空白平台重试，并保留长度检查。仍不符时核对位置列是否为 μm、是否扫全九段及两侧基底，然后在手动 LP 重选基底或依序指定全部段窗。GT 也会尝试在定位块外选取基底，避免把后面的 LP 当成空白。对原始 0920 文件，软件按文件校验值自动使用已复核坐标。

**必须先复核才能保存。** 选择「自动取样并复核模型」或手动调整截面和窗口，再进入同一复核窗口。自动模式先确认 GT，按该模型重新提取 LP，确认 LP 后才写出两份 MAT、两张复核图和两份点表。取消任一步不会写出这批文件。手动模式单独确认、另存当前模型。

1. **GT**　按序号设置拟合区间，双击排除或恢复。默认用单调模型描述灰度到深度，「同曲线反求」从它求得目标深度对应的灰度。两个方向各选一次 PCHIP 会得到两条不同曲线。若要复现以前分别拟合的流程，可在反向菜单指定独立模型。检查实测点、有效范围和往返误差。出现回折须换模型或调整范围。
2. **LP**　用刚确认的 GT 反算灰度。正弦法利用全段，段 R² 低于 0.35 时默认排除。手动模式可用首对峰谷并填写统一或逐段的显著性阈值（μm），此时按峰谷有效性判断。可查看单段反算灰度，双击调整采用状态。检查全局 MTF 及理论倍率，非正 MTF 不能保存。
3. **确认**　每次勾选「我已检查取样、有效范围和拟合曲线」再点「确认此模型」。换模型、修改范围或排除点会清空确认状态。GT 和 LP 使用同一图案配置。若新版 LP 记录的 GT 标识不同，转换会拒绝混用。旧表缺少标识时请自行核对批次。

[GT 模型选择截图](python/test/result/GT_fit.png) · [LP 模型选择截图](python/test/result/LP_fit.png) · [0920 实测模型对比及新 MAT](python/test/result/README.md)

#### 如何选模型

「模型与误差」显示当前公式、可复制的数值系数和实测点。PCHIP 系数逐段列出，向下滚动可看全部。GT 两张图的 RMSE 分别以 μm 和灰度级计，LP 的 MTF 无量纲。往返误差描述曲线的一致性，无法衡量加工精度。

「模型比较与推荐」使用当前勾选的点，展示各候选的拟合 RMSE、R²、留点 RMSE 和检查结果。固定端点和 LP 归一化参考，每次去掉一个内部点重拟合，再预测该点，最多均匀取 33 个内部点。回折、负深度、MTF 超出 (0,1] 或局部上升、留点拟合失败的候选不推荐。GT 以正向留点误差排序，若线性模型最低，优先选择误差在最低值 1.05 倍以内的一阶连续模型。LP 选合格模型中留点误差最低者。这是选型偏好，数据不足时不作推荐。调整取样会重算排名，点击「使用推荐模型」可更新当前选择。双击候选行可试用其他模型。

[GT 候选表](python/test/result/GT_compare.png) · [LP 候选表](python/test/result/LP_compare.png) · [0920 对比数据](python/test/result/comparison.csv)

#### 拟合选项

| 用途 | 原有模型 | 新增及保留选项 |
|---|---|---|
| GT 正向及可选独立反向 | poly2～poly8 | pchip 保形三次插值，bernstein5 单调五次多项式，linear 线性插值 |
| LP 全局 MTF | exp1、exp2、power1、power2、poly2、poly3、poly5 | gaussian、lorentz、lorentz2、pchip、linear |

PCHIP 在区间内一阶连续，适合保持单调和局部形状。bernstein5 约束控制点递增。LP 新增三种连续可微模型分别为 exp(−a f²)、1/(1+a f²)、(1+a f²)^(−b)，均在直流处等于 1，参数非负。原有 LP 解析模型在零频到最低有效频点之间线性接到 1，避免负指数幂在零频发散。可微性指拟合函数，范围裁剪、增益限制和 BMP 量化仍有不连续或不可微处。

#### 精简 MAT 和兼容性

GT.mat 保存模型类型、有效范围、边界值、系数、最大深度和图案信息。选择同曲线反求时，`gt_type` 为 `inverse`，不重复保存 `gt_coeff`。加载时在正向曲线上生成 65537 点的反查表，PCHIP 额外保留所有节点，线性模型直接交换节点。有效区间外仍限幅。新表请配合本版软件或本版 MATLAB 读取函数使用。LP.mat 保存 lp_model 的类型、系数、频率范围和必要配对信息。插值模型的系数按全部 x 节点、全部 y 节点拼接，多项式按降幂存储。原始轮廓不再写入 MAT，保留原 CSV 以便重做。第三页仍支持旧采样表和带数值系数的 MATLAB 模型。LP 反补偿带外保留、前向带外置零和六档自动选增益规则不变。

在 MATLAB 中从仓库根目录运行下面的代码可恢复调用接口。数值 MAT 不包含 MATLAB 专有 cfit 对象。旧程序中直接 load 后调用拟合对象的地方应改用 [load_gtlp](matlab/load_gtlp.m)，并保持两表配套。

```matlab
addpath('matlab')
[g, p] = load_gtlp('python/test/result/GT.mat', 'python/test/result/LP.mat');
dose = g.gt_fit(1.0)
depth = g.dose_fit(128)
mtf = p.mtf_fit(0.25)
```

#### 如何判断取样和标定是否可靠

两个模型确认后，软件保存两份 MAT、点表和复核图，并显示「曲线复核」。点击图形可放大，按 Esc 关闭。点击 LP 段号可单独查看该段反算灰度。切换到其他工具后，返回「测量标定」仍能查看本次结果。

![0920 实测标定的复核结果](python/test/result/review.png)

| 图形 | 核对方法 |
| --- | --- |
| GT 实测深度 | 绿色点为实测灰度与相对深度，蓝线为所选正向模型。留意偏离蓝线的点和连续平台。 |
| LP 实测 MTF | 按有效段最大调制度归一化，横坐标为 1 / 周期。绿色圆点参与补偿，红叉仅作复核。 |

若有异常，点「返回调整取样」。[手动 GT](python/test/result/manual_GT.png) 可重画截面、重选两处基底与首尾定位块。[手动 LP](python/test/result/manual_LP.png) 可重选基底和每段左右边界。每次选完自动重算，再点「下一步 · 选择并复核拟合模型」。基底校正仍用于计算，轮廓仅用于手动选点，详见[字段与 0920 实测结果](python/test/result/README.md)。

### ④ 补偿目标并预测加工高度

相位输入按 `高度 = 相位 × 波长 / [2π × (折射率 − 1)]` 换算，计算时波长先转为 μm。高度输入按 `深度 = GT 最大深度 − (高度 + 偏移)` 换算。深度输入直接用于 GT 反查。

GT 反查得到目标灰度后，LP 按二维空间频率施加有上限的逆 MTF，直流和带外增益保持 1。默认比较 1.5、2、2.5、3、3.5、4 倍六档上限，按截断、量化后模拟的带内剂量 RMSE 选档。清除 LP 可只做 GT 转换。

| 输出 | 含义 |
| --- | --- |
| `*.bmp` | 可用于曝光的 8 位灰度指令 |
| `*_depth_um.npy` | 正向模拟深度。对量化 BMP 应用标定带内的 MTF，再用 GT 正向换算 |
| `*_height_um.npy` | 预测高度，按 GT 最大深度减预测深度计算，单位 μm |

勾选「另存模拟深度和高度」才会写入两份 NPY。LP 模型假设响应各向同性，预测仅保留标定带内和直流。实际加工高度需将补偿 BMP 再次曝光、显影、测量，并与同位置的目标高度比较。

## 3. 怎么运行

### Windows 免安装版

将上方 EXE 放在本地可写目录，直接双击。首次启动需要解包运行库，请稍等。文件未做数字签名，可从 [windows](windows) 核对 SHA-256。点击左侧栏切换工具，各页独立选择输入文件，防止混用不同批次。长任务可在后台运行，完成时会弹窗。

1. **标定图案**　选 0.5、1 或 2 μm，也可修改曝光像素和最短周期。载入配置后要改参数，先点线宽重新设置。核对预览下的实际像素尺寸，选择一个新文件夹，点「生成并保存图案」。预览对两个区域分开缩放，加工请使用保存的 BMP。
2. **测量标定**　选实际线宽或载入加工用的 `pattern.json`。选择两份 CSV 和新文件夹，点「自动取样并复核模型」。GT 自动模式按仪器格式去首列后转置，默认用首列位置间距核对转置后的表头步长，也可填 Δx 和 Δy。LP 默认使用位置、高度两列。反向扫描时勾选「LP 从长周期端扫描」。检查每段 R² 及采用状态。
3. **相位转换**　先选 GT，再选配套 LP，最后选相位 NPY。默认相位单位为弧度，输出到相位旁的 `文件名_dose.bmp`，可另选位置。核对波长、折射率、偏移和曝光像素，点「生成 BMP」。检查增益、深度越界和灰度截断提示。也可读取 NPZ、MAT、灰度图片、高度或深度，注意切换输入类型。灰度相位 0～255 对应 0～2π。

遇到纯高度矩阵、单列 LP 或需要修正取样位置时，使用「手动标定 GT」或「手动标定 LP」。纯矩阵取消「仪器格式」，单列 LP 需在手动窗口填写测量 Δx。旧数据缺少图案配置时，可勾选「手动标定不关联图案」。保存 GT 后，手动 LP 窗口会要求选择同批 GT。若重新标定了 GT，需用更新后的 GT 重算 LP。

### 用快速体验包试运行

解压 `quick-start.zip`。`test/result` 内可直接翻阅 0920 实测复核图和点表。三个练习文件夹可单独使用，保存时请新建目录，避免覆盖参考结果。

- `01-pattern` 含 0.5 μm 和 1 μm 两张原图及配套配置。
- `02-calibration` 含 2 μm 图案的模拟测量。选 2 μm 和其中两份 CSV，步长留空，预期得到 9 个有效 LP 段。
- `03-conversion` 含 0920 实测标定表、模拟相位和参考曝光图。直接使用本目录内两份 MAT 和 `phase.npy`，默认参数对应 3.5 倍上限。此组使用 0.5 μm 工艺，请勿混入上一组 2 μm 的标定表。

### 运行源码和重新打包

下载完整分支 ZIP 并解压。Windows 安装 64 位 Python 3.11～3.13，包含 PATH 和 Tcl/Tk。进入 [python](python) 目录，首次双击 `install.bat` 安装依赖，之后双击 `run.bat`。要重建 EXE，在 Windows x64 上从仓库根目录使用独立的 Python 3.11 环境运行以下命令。输出会更新 `windows/GTLP-Studio.exe`。

```powershell
py -3.11 -m venv outputs/build-env
.\outputs\build-env\Scripts\python.exe -m pip install -r python/requirements-build.txt
.\outputs\build-env\Scripts\python.exe python/build.py
```

<details>
<summary>命令行示例，可完整跑通 2 μm 模拟加工与标定</summary>

在仓库根目录执行。Linux 图形界面需要 Tk。Windows 安装后可用 `python\.venv\Scripts\activate.bat` 激活环境。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r python/requirements.txt
python python/app.py
```

以下示例使用新的输出目录。calibrate.py 会弹出两个确认窗口，需要图形环境。第 2 行模拟仪器导出，实际加工时换成真实 CSV。命令行默认读取首列为位置且需转置的 GT 仪器文件，LP 为位置、高度两列。

```bash
python python/patterns.py outputs/job/patterns --line-um 2
python python/test/demo.py outputs/job/data --config outputs/job/patterns/pattern.json
python python/calibrate.py outputs/job/patterns/pattern.json outputs/job/data/gt.csv outputs/job/data/lp.csv outputs/job/models
python python/converter.py --gt outputs/job/models/GT.mat --lp outputs/job/models/LP.mat --input examples/simulated/phase.npy --type phase --output outputs/job/dose.bmp --predict
```

自定义图案和测试命令如下。

```bash
python python/patterns.py outputs/custom --shortest-um 1.5 --pixel-um 0.25
python python/test/reproduce_0920.py
python python/test/audit_0920.py
python python/test/run_examples.py --raw
python -B -m unittest discover -s python/test -v
```

</details>

## 4. 示例结果

当前拟合样例见 [0920 新模型及实测对照](python/test/result/README.md)。下列演示和旧截图保留用于采样插值版本的回归对照。

- **新建实验练习**　[2 μm 示例](examples/patterns/2um) 含联合 BMP、模拟 CSV、九段标定表、曝光 BMP 和预测高度。模拟数据来自生成图案的灰度采样，未做实体加工。
- **0920 实测复核**　双击 `python/test/rebuild_0920.bat`，自动还原 GT 分卷，校验两份 CSV，重算标定并核对参考输出。建议预留 2 GB 磁盘空间。界面中选择 0.5 μm 档或载入[配套配置](examples/patterns/0.5um/pattern.json)。原始 CSV 校验通过后自动载入取样坐标。已有旧版文件时请同时替换 GT 和 LP 两份 MAT。详见[九段核对表](examples/0920/README.md)。
- **快速演示**　双击 `python/test/demo.bat` 即可运行全模拟和 0920 两组示例，输出到 `outputs/`。重复运行会更新这个目录中的示例结果。

| 示例 | 曝光像素 | GT 最大深度 | LP 采用段数 | 自动上限 | 模拟剂量 RMSE，灰度级 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [原全模拟示例](examples/simulated/results) | 0.25 μm | 2.0007 μm | 9 | 3 倍 | 0.50273 |
| [0920 本版推荐模型与模拟相位](python/test/result) | 0.5 μm | 3.0338 μm | 8 / 9 | 4 倍 | 0.48857 |
| [0920 历史采样表与模拟相位](examples/0920/results) | 0.5 μm | 3.0338 μm | 8 / 9 | 3.5 倍 | 0.51835 |

各组都使用 256 × 256 模拟相位、650 nm 波长、折射率 1.62、偏移 0。不同曝光像素对应不同物理尺寸。表内误差只衡量模型模拟的灰度剂量。

![0920 的 GT 曲线和 LP 响应](examples/0920/results/curves.png)

[GT 标定表](examples/0920/results/GT_0920.mat) · [LP 标定表](examples/0920/results/LP_0920.mat) · [逐段拟合](examples/0920/results/period_check.csv) · [补偿曝光图](examples/0920/results/GT_LP.bmp) · [预测高度矩阵](examples/0920/results/GT_LP_height_um.npy)
