# GTLP Studio · 灰度光刻标定、加工仿真与 DOE 优化

## 1. 功能

[下载 Windows x64 单文件 EXE](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/release/gtlp-1.0/windows/GTLP-Studio.exe) · [快速体验数据](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/release/gtlp-1.0/examples/quick-start.zip) · [完整分支 ZIP](https://github.com/Freedom-heart/gtlp_doe/archive/refs/heads/release/gtlp-1.0.zip)

双击 `GTLP-Studio.exe` 即可使用，无需安装 Python 或 MATLAB。四个工具可独立打开，窗口切换会保留各页的设置。已有标定表时可直接从「相位转换」开始。

| 工具 | 输入 | 保存内容 |
| --- | --- | --- |
| 标定图案 | 最小线宽、自定义像素与周期，或已有配置 | 8 位联合图案 `GTLP.bmp`、`pattern.json`、GT 和 LP 位置表 |
| 测量标定 | 同批次的二维 GT 高度 CSV、一维 LP 轮廓 CSV 和图案参数 | `GT.mat`、`LP.mat`，两张实测曲线图和点表。界面显示模型公式、系数和候选模型误差 |
| 相位转换 | `GT.mat`、可选 `LP.mat` 和二维相位 `.npy` | 8 位曝光 BMP，可选预测高度和深度 NPY |
| 加工与光场 | 曝光 BMP 和 GT / LP，或理想相位网格。支持平面波、点光源、多波长和多观测面 | 高度、相位、光强、最优曝光 BMP 或基准相位。支持本机 CPU 和 SSH 云 GPU |

![标定图案页面](examples/screenshots/pattern.png)

[测量标定](examples/screenshots/calibration.png) · [0920 曲线复核](python/test/result/review.png) · [相位转换](examples/screenshots/conversion.png) · [加工与光场](examples/screenshots/simulation.png) · [目标与损失](examples/screenshots/loss.png) · [迭代监视](examples/screenshots/live.png) · [三色点源](examples/screenshots/point.png) · [SSH 登录](examples/screenshots/ssh.png) · [可微优化 Notebook](python/test/optimize_gtlp.ipynb)

| 目录 | 内容 |
| --- | --- |
| [original](original) | 两套原版代码，包含 [MATLAB 标定程序](original/matlab_gtlp) 和[原版 Python 转换器](original/dlwl_gt_converter) |
| [windows](windows) | x64 桌面软件、校验值和第三方许可 |
| [python](python) | 整合版源码、启动和打包脚本。案例脚本和测试集中在 [python/test](python/test) |
| [examples](examples) | [标定图案和参数表](examples/patterns)、[0920 实测 CSV 与标定结果](examples/0920)、[全模拟示例](examples/simulated) |

**0920 对应 [0.5 μm 图案](examples/patterns/0.5um)。** 原版 MATLAB 的 `cal_lp.m` 默认使用 1 μm 图案的周期表，直接用于这组数据会把前四段的频率标错。整合版按 0.5 μm 配置拟合全部九段。首段设计周期 1 μm，信号过弱，补偿使用第 2～9 段。[查看九段拟合结果](examples/0920/README.md)

## 2. 完整流程

### ① 生成 GTLP 联合图案

GT 在左，LP 在右。GT 含 35 个从高到低的灰度块，首尾各有一个 255 定位块。标准 LP 含九段余弦灰度条纹。每段的空间频率为 **f = 1 / T**，T 用 μm，f 用 μm⁻¹。每周期像素数为 **T / p**，p 是曝光像素边长。

| 档位 | 曝光像素 p | LP 周期 T（从左向右，μm） | 最高频率 | 依据 |
| --- | --- | --- | --- | --- |
| [0.5 μm](examples/patterns/0.5um) | 0.5 μm | 1、2、3、4、6、8、10、16、60 | 1 μm⁻¹ | 0.5 μm 原图 |
| [0.5 μm / 周期 2 μm](examples/patterns/0.5um-2um) | 0.5 μm | 2、3、4、5、6、8、10、16、60 | 0.5 μm⁻¹ | 新设计，首段每周期 4 像素 |
| [1 μm](examples/patterns/1um) | 1 μm | 2、3、4、5、6、8、10、16、60 | 0.5 μm⁻¹ | 1 μm 原图 |
| [2 μm](examples/patterns/2um) | 2 μm | 4、6、8、10、12、16、20、32、120 | 0.25 μm⁻¹ | 新设计，将 1 μm 档的 LP 周期和段宽加倍 |

两个原图的第一段都是一个暗像素、一个亮像素循环，因此最小线宽对应半个周期。**曝光像素 1 μm 时，最短可表示周期为 2 μm**。如需 1 μm 完整周期，请设曝光像素 ≤ 0.5 μm。自定义时可分别填写最短周期和曝光像素。最短周期为 1 μm 时使用 0.5 μm 图的周期表，其他值按 1 μm 图等比例缩放周期和段宽。

**用 0.5 μm 像素加工最短 2 μm 的 LP**，在「标定图案」和「测量标定」都点击「0.5 μm / 周期 2 μm」，或在测量时载入生成的配置。首段每周期 4 个像素，半周期宽 1 μm。这个新图案与 0920 的旧图像素尺寸相同，周期表不同，不能混用。

**逐段指定周期**时，在「LP 周期表」填入如 `2 3 5 8 20` 的递增数列，单位 μm。周期表优先于最短周期，清空后恢复自动设置。每段至少满足 T ≥ 2p。与预设相同的表保留原段宽，其他段宽取 20 μm 和 4T 中的较大值。建议保留足够多的有效段，用于拟合和验证。测量时可填相同周期表，程序按各段 1/T 提取频率。

程序输出 `GTLP.bmp`、`pattern.json`、`GT_blocks.csv` 和 `LP_bands.csv`。配置记录灰度块数、几何尺寸、曝光像素、周期、段宽和振幅。位置表列出每段频率、像素范围和相对位置。**每次加工都应保留本批实际曝光的 BMP 和配套配置。**

### ② 加工和测量

1. 按配置中的 μm/像素曝光 8 位灰度 BMP，保持原尺寸、灰度和方向。记录设备、镜头、功率、材料和显影条件。
2. **GT 测二维高度。** 扫描整排灰度块及首尾定位块，左右保留未曝光区域，避免把右侧 LP 一起当作基底。导出二维高度 CSV，保留测量步长和单位。
3. **LP 测一维轮廓。** 沿长轴从短周期扫到长周期，覆盖图案全部条纹段、间隔和两端基底。导出位置和高度两列 CSV，单位 μm。若方向相反，标定时勾选反向读取。测量步长应小于最短周期的一半，建议每周期采集多个点。

### ③ 提取 GT 和 LP

**标准图案无需载入 `pattern.json`。** 四个工具独立。在「测量标定」页按实际加工参数选择预设，或填写曝光像素和最短周期。0920 选 0.5 μm 档，曝光像素 0.5 μm，最短周期 1 μm，GT 步长留空。若加工时还改过段宽、间隔、块数或振幅，请载入原配置。

**LP 长度检查。** 软件核对连续曝光条带的长度，扫描两端留白不计入。0920 设计长 698.5 μm，允许偏差 ±5%。起点包含定位块时，用扫描端点估计基底可能只找到单个波段。新版会在两侧寻找空白平台重试，并保留长度检查。仍不符时核对位置列是否为 μm、是否扫全所有条纹段及两侧基底，然后在手动 LP 重选基底或依序指定全部段窗。GT 也会尝试在定位块外选取基底，避免把后面的 LP 当成空白。对原始 0920 文件，软件按文件校验值自动使用已复核坐标。

**必须先复核才能保存。** 选择「自动取样并复核模型」或手动调整截面和窗口，再进入同一复核窗口。自动模式先确认 GT，按该模型重新提取 LP，确认 LP 后才写出两份 MAT、两张复核图和两份点表。取消任一步不会写出这批文件。手动模式单独确认、另存当前模型。

1. **GT**　按序号设置拟合区间，双击排除或恢复。默认用单调模型描述灰度到深度，「同曲线反求」从它求得目标深度对应的灰度。若要复现以前分别拟合的流程，可在反向菜单指定独立模型。检查实测点、有效范围和往返误差。出现回折须换模型或调整范围。
2. **LP**　用刚确认的 GT 反算灰度。正弦法利用全段，段 R² 低于 0.35 时默认排除。手动模式可用首对峰谷并填写统一或逐段的显著性阈值（μm），此时按峰谷有效性判断。可查看单段反算灰度，双击调整采用状态。检查全局 MTF 及理论倍率，非正 MTF 不能保存。
3. **确认**　每次勾选「我已检查取样、有效范围和拟合曲线」再点「确认此模型」。换模型、修改范围或排除点会清空确认状态。GT 和 LP 使用同一图案配置。若新版 LP 记录的 GT 标识不同，转换会拒绝混用。旧表缺少标识时请自行核对批次。

[GT 模型选择截图](python/test/result/GT_fit.png) · [LP 模型选择截图](python/test/result/LP_fit.png) · [0920 实测模型对比及新 MAT](python/test/result/README.md)

#### 如何选模型

「模型与误差」显示当前公式、可复制的数值系数和实测点。「解析模型比较与推荐」对当前取样逐点留出验证，按合格模型的留点 RMSE 排序。固定两端点和 LP 归一化参考，最多验证 33 个内部点。

GT 支持 logsoftplus、softplus、单调五次 Bernstein 和一至八次多项式，要求斜率严格为正。Softplus 系列和一次多项式直接用反函数，其他多项式用二分法求唯一实根。LP 支持高斯、两种洛伦兹、单指数、双指数和二、三、五次多项式。从零频至有效上限使用单个公式，直流响应为 1。解析性仅指有效域内的标定函数，限幅、带外处理和 BMP 量化仍保留。

旧版插值表、仅含采样点、幂律或低频分段延拓的 MAT 请从 CSV 重新生成。GT 同曲线反求只保存正向系数。多项式系数按降幂排列。[实测公式和推荐依据](python/test/result/README.md)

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

### ⑤ 用第四个工具模拟直写与光场

![加工与光场界面](examples/screenshots/simulation.png)

1. 选择直写机要曝光的 **8 位灰度 BMP** 和同工艺的 `GT.mat`、`LP.mat`。程序对灰度做一次 LP 正向滤波，再用 GT 得到深度。高度为 GT 最大深度减去深度。已补偿的 BMP 可以直接输入，无需重复反补偿。模型假定 LP 各向同性，直流保留，超过实测上限的响应置零。
2. **pitch** 是曝光像素间距（μm），**L** 是整张图的横向宽度（mm），两者任选一个，若只填 L 请清空默认 pitch。关系是 `L = 列数 × pitch / 1000`。例如 2000 列、2 mm 对应 1 μm。用 0920 的 0.5 μm 标定覆盖 2 mm 需要 4000 列，软件不会自动重采样。若标定文件带像素信息，软件会拒绝不匹配的间距。
3. 填波长（nm）、传播距离（mm）。波长 `650`、距离 `10 20 30 40` 得到四个面。两行都填多个值时逐项配对。折射率留空沿用实验 Notebook 的材料色散 `n = 1.591 + 13400/λ² − 3.3×10⁸/λ⁴`，式中 λ 用 nm。也可填固定 n。若要和相位转换使用完全相同的折射率，请两页都填写相同数值。
4. 选择平面波，点「运行并保存」。程序按 `φ = 2π(n−1)h/λ` 计算未缠绕相位（h 和 λ 统一用 μm），以空气中单位振幅平面波照明。复场 `exp(iφ)` 零填充后按采样条件选择角谱法 ASM 或瑞利–索末菲卷积 RSC，裁回原网格，输出相对光强 `|U|²`。通过下拉框切换观测面。
5. 保存的 `height_um.npy`、`01_phase_rad.npy`、`01_intensity.npy` 是数值阵列。PNG 按各图的最小和最大值分别显示，跨面比较亮度请用 NPY。`simulation.json` 记录尺寸、频带、波长、距离、折射率、方法和峰值等。每次选择新目录。

**端到端优化**　在「光学设置」勾选「优化曝光 BMP」，或直接选择「理想相位设计」。进入「目标与损失」，按观测面顺序追加目标图，每面一张。在「计算设备」选择本机或 SSH 后，点击「开始优化」。多面目标先分别计算损失，再取算术平均。直写模式从输入 BMP 开始更新连续曝光灰度，每一步都用取整后的 8 位指令复算，保留指定损失最低的图（含初始图）。纯模拟时无需准备目标图。

#### 损失函数与能量

![目标与损失](examples/screenshots/loss.png)

| 选项 | 每个面的损失 | 适用情况 |
| --- | --- | --- |
| MSE（默认） | `mean((I - T)²)` | 关注强度绝对误差，保持原版计算方式 |
| RRMSD | `‖I - T‖₂ / ‖T‖₂` | 按目标图二范数归一化，比较不同强度分布的相对误差 |
| 目标区域能量 | `(energy - goal)**2` | 约束亮区能量，不单独约束亮区内部图形 |
| 自定义 | 默认 `rrmsd + 0.5 * (energy - goal)**2` | 兼顾形状和区域能量，可自行调节权重 |

I 为观测面预测强度，T 为缩放后的灰度目标。**目标均值**设置整张目标图的平均强度，按单位入射强度的百分比填写，默认 50%。**区域能量**设置亮区应接收的入射总能量比例，填 50 时公式中的 `goal` 为 0.5。两者可以分别设置。仅使用区域能量时，改变目标均值不改变掩膜。

按实验 Notebook 的定义，亮区为 `T > mean(T)`，`energy` 为亮区光强总和除以输入像素数，`total` 为整个观测窗口光强总和除以输入像素数。分母对应单位振幅照明下的入射总能量。均匀图无法划分亮区，全黑图无法归一化。传播模型和有限窗口会影响这些数值，实际能量效率需测量验证。

自定义公式支持 `mse`、`rrmsd`、`energy`、`total`、`goal`、数值、括号、加减乘、除以正常量和 `**2`。软件最小化公式值，不执行 Python 代码。以下公式可以直接粘贴：

- `rrmsd + 2 * (energy - goal)**2` 增大亮区能量偏差的权重。
- `mse + 0.1 * (1 - energy)` 在拟合强度时鼓励更多能量进入亮区。
- `rrmsd + (total - goal)**2` 用目标比例约束整个观测窗口的能量。

#### 实时监视与复核

![迭代中的光场设计](examples/screenshots/live.png)

每一步更新损失记录，橙点标出目前最低值。相位默认每 5 步采样一次，同时包含第 0 步和末步。设为 1 可逐步采样。拖动滑块回看，勾选「跟随最新」恢复同步。界面保留最多 160 张抽样缩略图，长任务自动稀疏保留。SSH 任务仅发送最长边不超过 192 像素的相位缩略图和损失值。

预览统一显示 **650 nm 的 DOE 调制相位**，颜色范围固定为 0 至 2π。直写模式的相位来自当前 8 位曝光经过 LP 和 GT 正向计算后的高度。预览不含入射球面波相位。完成后「模拟结果」显示最佳设计，可逐面检查其他波长的相位、光强和能量。最终保存的各面相位 NPY 为全分辨率、未缠绕值。

- `loss.csv` 记录每一步及历史最低损失。
- `simulation.json` 中的 `optimization` 记录公式、目标均值、区域能量目标、最低损失、最佳步数和本机复算结果 `verified_loss`。每个面的 `mse`、`rrmsd`、`energy` 和 `total` 可用于比较不同损失。不同公式的损失值不能直接横向比较。
- [结果界面](examples/screenshots/observation.png) · [三色、双平面实测标定测试](python/test/result/loss/metrics.csv)


**接入 PyTorch**　桌面软件内置 CPU 伴随梯度，无需安装 PyTorch。自行训练时另装 PyTorch，打开 [可直接运行的多平面示例](python/test/optimize_gtlp.ipynb)。在 `python` 目录可以这样连接到已有训练循环。

```python
from optics import Plane
from torch_process import DirectWrite, Observation

# gray 是形状 (..., H, W) 的浮点张量，单位为 0～255 的曝光灰度
process = DirectWrite("GT.mat", "LP.mat", gray.shape[-2:], pitch_um=0.5).to(gray.device)
view = Observation(process, Plane(650, 10)).to(gray.device)
height_um = process(gray)
intensity = view(height_um)
loss = (intensity - target).square().mean()
loss.backward()
```

传播核和标定参数固定，梯度回传到曝光灰度。原优化脚本若从理想相位出发，可先用「相位转换」生成初始灰度，再优化这个灰度变量。大图会使用约两倍边长的复数网格，建议先小图试算。材料色散、照明、孔径和工艺稳定性都影响预测，模拟结果仍需实测光场验证。

### ⑥ 多波长、多平面与点光源设计

![点光源与三色设置](examples/screenshots/point.png)

在「加工与光场」里，两种设计模式共用照明设置和目标图列表。**一组配置对应一张目标强度图，所有配置共同优化一张 DOE**。各面损失等权平均。每张图单独转灰度、缩放，均值默认为 0.5。若原图尺寸不同，软件使用 Pillow Lanczos 缩放，和 Notebook 的 OpenCV Lanczos4 可能有细微差异。

| 模式 | 需要准备 | 优化变量和输出 |
| --- | --- | --- |
| 理想相位设计 | 正方形边长 N、pitch 或 L、每面目标图。无需 BMP 和 MAT | 从 π 开始，Adam 更新 650 nm 基准相位并对 2π 取模。保存最优 `phase_650nm.npy`，可交给第三页做曝光转换。高度图为等效浮雕 |
| 实测 GT / LP 直写 | 选择曝光 BMP 和同工艺两份 MAT，勾选「优化曝光 BMP」 | 优化连续曝光灰度，保留 8 位量化后预测效果最好的 `optimized.bmp`。高度图为标定模型预测结果 |

**复现三色点源设置**　选「理想相位设计」，点「三色点源示例」。参考网格 N = 3000，L = 3 mm，pitch = 1 μm。波长依次是 650、520、450 nm，d₁ 和 d₂ 都为 100 mm。折射率留空使用材料色散。按顺序追加三张目标图，把迭代次数设为 1000，学习率为 0.02 rad。大任务前建议先用下方小样例。切换到实测直写时，实际图像宽度和标定的曝光像素必须对应，切勿直接把 1 μm 网格标为 0.5 μm。

- **平面波**采用正入射、单位振幅，忽略 d₁。
- **球面波点光源**位于光轴上，d₁ 是光源至 DOE 的距离，d₂ 是 DOE 至观测面的距离，单位均为 mm。沿用实验 Notebook 的单位振幅模型，入射相位是 `2π(√(x²+y²+d₁²)−d₁)/λ`，坐标含两端点。减去轴上常量相位不改变强度。此处未模拟 1/r 振幅衰减。保存的相位图表示 DOE 本身的相位调制。
- **逐项配对**时每栏可以给一个共用值，也可以逐项填写。例如波长 `650 520 450`，d₁ `100`，d₂ `10 20 30` 对应三个配置。
- **全部组合**按波长、d₁、d₂ 的顺序遍历，d₂ 变化最快。例如三个波长、一个 d₁、两个 d₂ 共六个配置。按界面编号逐行核对目标路径，数量不一致会拒绝运行。
- **查看结果**时在下拉框切换各面。`simulation.json` 中的 `mse`、`rrmsd` 是每个面的复算误差，`verified_mse` 是所有面的平均复算误差。远端用单精度优化，回传后本机复算，末位可能略有差异。

### ⑦ SSH 云端 GPU

![远程 GPU 连接设置](examples/screenshots/ssh.png)

1. **准备 Linux 实例。** 需要可以用密码登录并执行命令的 SSH 服务、可写的临时目录、Python 3.10 或更新版本、NumPy、SciPy 和带 CUDA 支持的 PyTorch。服务器需要能直接看到分配的 GPU。需要另行排队申请计算节点的平台，请先配置好可直连的计算环境。桌面端不会安装远端依赖。
2. **选择远端优化。** 在理想设计模式，或勾选「优化曝光 BMP」后，进入「计算设备」，勾选「通过 SSH 使用 Linux 云服务器优化」。可分别填主机、端口和用户名，也可以粘贴 `ssh -p 2222 user@node@gpu.example.com`，点击「解析到下方」。程序按最后一个 @ 分隔主机，保留用户名中的 @。支持 `ssh user@host -p 2222` 和 `ssh -l user -p 2222 host`。仅解析连接字段，不执行粘贴的命令。不要把密码放进指令。
3. **核对主机身份。** 点击「获取并核对」，与云平台控制台或管理员独立提供的 SHA256 主机公钥指纹比对，匹配再确认。换地址或端口要重新核对。登录前软件再次校验密钥，指纹不符时不会发送密码。
4. **测试计算。** 在密码框输入密码。Python 可填 `python3` 或服务器上环境的绝对路径，例如 `/opt/conda/bin/python`。设备默认 `cuda:0`，这是当前进程可见的第一个 GPU。点击「登录并测试计算」，核对返回的 PyTorch 版本、设备名和 FFT 反向传播结果。CUDA 不可用会报错。填 `cpu` 可明确选择远端 CPU 做小规模测试。
5. **开始优化。** 优化时通过一个 SSH 会话发送工作脚本、网格、初值和处理后的目标图数组。实测模式还发送 GT 参数和 LP 响应数组。原始 CSV、MAT、目标路径和密码不写进任务包。远端使用临时目录，桌面接收进度和最佳结果，随后在本机复算并保存。只有优化环节使用远端设备。保持窗口和网络连接，断线不支持续跑。停止后远端会在后续检查点检测断开。

**可选的命令行验收**　在源码环境中从仓库根目录运行 [check_gpu.py](python/test/check_gpu.py)。它会提示核对主机指纹并隐藏输入密码，先做 FFT 和反向传播，再用 0920 实测标定、三组波长与传播距离、256 × 256 合成目标运行 3 次更新。回传后本机复算，检查误差是否下降、两端结果是否一致。需要两次 SSH 连接，脚本不保存密码。

```bash
python python/test/check_gpu.py "ssh -p 2222 user@node@gpu.example.com" --python /opt/conda/bin/python --device cuda:0
```

**常见问题**　连接被拒绝时，先检查实例是否开机、SSH 对外端口和平台来源 IP 规则。认证失败时检查用户名中是否有额外的 @ 和完整实例名。缺少库时核对非交互 SSH 使用的 Python 路径。仅有网页终端、需要二次验证、只允许 SFTP 或需跳板机的服务不在当前直接登录范围内。


## 3. 怎么运行

### Windows 免安装版

将上方 EXE 放在本地可写目录，直接双击。首次启动需要解包运行库，请稍等。文件未做数字签名，可从 [windows](windows) 核对 SHA-256。点击左侧栏切换工具，各页独立选择输入文件，防止混用不同批次。长任务可在后台运行，完成时会弹窗。

1. **标定图案**　选 0.5、1 或 2 μm，也可修改曝光像素和最短周期。载入配置后要改参数，先点线宽重新设置。核对预览下的实际像素尺寸，选择一个新文件夹，点「生成并保存图案」。预览对两个区域分开缩放，加工请使用保存的 BMP。
2. **测量标定**　选实际线宽或载入加工用的 `pattern.json`。选择两份 CSV 和新文件夹，点「自动取样并复核模型」。GT 自动模式按仪器格式去首列后转置，默认用首列位置间距核对转置后的表头步长，也可填 Δx 和 Δy。LP 默认使用位置、高度两列。反向扫描时勾选「LP 从长周期端扫描」。检查每段 R² 及采用状态。
3. **相位转换**　先选 GT，再选配套 LP，最后选相位 NPY。默认相位单位为弧度，输出到相位旁的 `文件名_dose.bmp`，可另选位置。核对波长、折射率、偏移和曝光像素，点「生成 BMP」。检查增益、深度越界和灰度截断提示。也可读取 NPZ、MAT、灰度图片、高度或深度，注意切换输入类型。灰度相位 0～255 对应 0～2π。
4. **加工与光场**　选择 BMP、GT、LP，填写 pitch 或 L、波长和距离，选新目录运行。需要优化时再追加目标强度图。

遇到纯高度矩阵、单列 LP 或需要修正取样位置时，使用「手动标定 GT」或「手动标定 LP」。纯矩阵取消「仪器格式」，单列 LP 需在手动窗口填写测量 Δx。旧数据缺少图案配置时，可勾选「手动标定不关联图案」。保存 GT 后，手动 LP 窗口会要求选择同批 GT。若重新标定了 GT，需用更新后的 GT 重算 LP。

### 用快速体验包试运行

解压 `quick-start.zip`。`test/result` 内可直接翻阅 0920 实测复核图和点表。五个练习文件夹可单独使用，保存时请新建目录，避免覆盖参考结果。

- `01-pattern` 含两张原图及配套配置，还有 `0.5um-2um` 的新图案。
- `02-calibration` 含 2 μm 图案的模拟测量。选 2 μm 和其中两份 CSV，步长留空，预期得到 9 个有效 LP 段。
- `03-conversion` 含 0920 实测标定表、模拟相位和参考曝光图。直接使用本目录内两份 MAT 和 `phase.npy`，默认参数对应 3.5 倍上限。此组使用 0.5 μm 工艺，请勿混入上一组 2 μm 的标定表。
- `04-optics` 选择其中的 BMP 和两份 MAT，pitch 0.5 μm，波长 650 nm，距离 1 mm，折射率留空。可选 `ring.png` 做优化。
- `05-point` 选择理想设计，先点三色点源示例，再改为 N = 128，pitch = 1 μm，清空 L，d₂ 填 `1 2`，勾选「全部组合」。按编号追加六张目标图，100 步，学习率 0.02。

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
python python/patterns.py outputs/half2 --line-um 0.5 --shortest-um 2
python python/patterns.py outputs/custom-list --pixel-um 0.5 --periods 2 3 5 8 20
python python/test/optics_demo.py outputs/optics
python python/test/point_demo.py outputs/point
python python/test/loss_demo.py outputs/loss
python python/test/reproduce_0920.py
python python/test/audit_0920.py
python python/test/run_examples.py --raw
python -B -m unittest discover -s python/test -v
```

</details>

## 4. 示例结果

### 怎样在图形和能量之间选择

用 0920 的 GT、LP 和 256 × 256 初始曝光 BMP，pitch 为 0.5 μm。三色点光源 d₁ 为 100 mm，d₂ 为 1、2 mm，按波长和距离组合成六个面。每一组使用相同的六张合成目标图，学习率 1，30 步，目标均值和区域能量均设为 50%。表中是最佳 8 位指令在六个面上的复算平均值。

| 优化方式 | MSE | RRMSD | 亮区能量占入射能量 |
| --- | ---: | ---: | ---: |
| MSE | 0.6272 | 0.7084 | 21.69% |
| RRMSD | 0.6597 | 0.6946 | 22.29% |
| 目标区域能量 | 2.4156 | 1.4292 | 42.80% |
| 默认自定义组合 | 0.6503 | 0.6945 | 23.91% |

本例单独优化能量时更接近 50% 的亮区目标，图形误差也更大。关注图形时建议从 MSE 或 RRMSD 开始。结果由实测标定模型预测，未进行实体曝光和光场测量。

[复现脚本](python/test/loss_demo.py) · [完整指标和四组损失曲线数据](python/test/result/loss)

### 三色点源与两平面

[六张目标和完整结果](python/test/result/point) · [误差记录](python/test/result/point/design/simulation.json) · [复现脚本](python/test/point_demo.py)

下图是 128 × 128 理想相位设计的小规模数值测试。d₁ = 100 mm，6 个合成目标共用一张相位图，100 步平均 MSE 从 1.21364 降到 0.59104。各面仍有误差，显示图按各自范围拉伸。

| 观测面 | 650 nm | 520 nm | 450 nm |
| --- | --- | --- | --- |
| 1 mm | ![红 1](python/test/result/point/design/01_intensity.png) | ![绿 1](python/test/result/point/design/03_intensity.png) | ![蓝 1](python/test/result/point/design/05_intensity.png) |
| 2 mm | ![红 2](python/test/result/point/design/02_intensity.png) | ![绿 2](python/test/result/point/design/04_intensity.png) | ![蓝 2](python/test/result/point/design/06_intensity.png) |

### 0920 实测标定与模拟圆环目标

| 目标 | 输入 BMP 预测光强 | 优化后 BMP 预测光强 |
| --- | --- | --- |
| ![目标](python/test/result/optics/ring.png) | ![输入](python/test/result/optics/forward/01_intensity.png) | ![优化](python/test/result/optics/optimized/01_intensity.png) |

[重现实验](python/test/optics_demo.py) · [初始 BMP](python/test/result/GT_LP.bmp) · [优化 BMP](python/test/result/optics/optimized/optimized.bmp) · [误差记录](python/test/result/optics/optimized/simulation.json) · [高度、相位与光强](python/test/result/optics)

256 × 256，pitch 0.5 μm，L 0.128 mm，650 nm，材料色散 n ≈ 1.62087。输入曝光图预测高度 0.7856～1.229 μm。以合成圆环为目标、学习率 1、优化 30 步，在 1 mm 面上 8 位曝光的光强 MSE 从 0.34685 降到 0.01185。同样参数单独改为 10 mm 后，MSE 从 0.31402 降到 0.18775，中心仍较亮。小孔径下不同距离的效果差异明显。这里实测的是 GT 和 LP，圆环和传播光强均为仿真。

### 标定与转换

当前拟合样例见 [0920 新模型及实测对照](python/test/result/README.md)。

- **新建实验练习**　[2 μm 示例](examples/patterns/2um) 含联合 BMP、模拟 CSV、九段标定表、曝光 BMP 和预测高度。模拟数据来自生成图案的灰度采样，未做实体加工。
- **0920 实测复核**　双击 `python/test/rebuild_0920.bat`，自动还原 GT 分卷，校验两份 CSV，重算标定并核对参考输出。建议预留 2 GB 磁盘空间。界面中选择 0.5 μm 档或载入[配套配置](examples/patterns/0.5um/pattern.json)。原始 CSV 校验通过后自动载入取样坐标。已有旧版文件时请同时替换 GT 和 LP 两份 MAT。详见[九段核对表](examples/0920/README.md)。
- **快速演示**　双击 `python/test/demo.bat` 即可运行全模拟和 0920 两组示例，输出到 `outputs/`。重复运行会更新这个目录中的示例结果。

| 示例 | 曝光像素 | GT 最大深度 | LP 采用段数 | 自动上限 | 模拟剂量 RMSE，灰度级 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [原全模拟示例](examples/simulated/results) | 0.25 μm | 2.0007 μm | 9 | 3 倍 | 0.50667 |
| [0920 本版推荐模型与模拟相位](python/test/result) | 0.5 μm | 3.0338 μm | 8 / 9 | 3.5 倍 | 0.50081 |

各组都使用 256 × 256 模拟相位、650 nm 波长、折射率 1.62、偏移 0。不同曝光像素对应不同物理尺寸。表内误差只衡量模型模拟的灰度剂量。

![0920 的 GT 曲线和 LP 响应](python/test/result/review.png)

[GT 标定表](examples/0920/results/GT_0920.mat) · [LP 标定表](examples/0920/results/LP_0920.mat) · [逐段拟合](examples/0920/results/period_check.csv) · [补偿曝光图](examples/0920/results/GT_LP.bmp) · [预测高度矩阵](examples/0920/results/GT_LP_height_um.npy)
