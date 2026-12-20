# DOE 灰度光刻标定与曝光图转换 · v1.0.0

把目标相位、高度或深度转换为 8 位灰度曝光图。**GT 用二维高度图标定灰度与深度，LP 用一维高度轮廓标定不同空间频率的响应。** 主程序支持仅 GT 和 GT + LP 两种输出。

[下载完整 ZIP](https://github.com/Freedom-heart/gtlp_doe/archive/refs/tags/v1.0.0.zip) · [迁移到实验室 Gitea](GITEA.md) · [0920 测试说明](TEST_0920.txt) · [取样位置图](results/sampling.png)

## Windows 首次运行

用有权限的账号登录 GitHub，下载 **v1.0.0**，完整解压到可写目录。以下入口都在解压后的根目录。保留 2 GB 以上磁盘空间便于安装和还原。Python 版无需 MATLAB。

1. 安装 64 位 Python 3.11～3.13，勾选 **Add Python to PATH** 和 **Tcl/Tk**。首次双击 `install.bat`，联网创建本地虚拟环境并安装 NumPy、SciPy 和 Pillow。看到 Done 后关闭窗口。
2. 双击 `demo.bat`。程序自动跑两组示例。打开 `outputs/simulated/` 和 `outputs/0920/`，对比仅 GT 的 `GT.bmp`、加 LP 的 `GT_LP.bmp` 和每档增益的 `scan.csv`。重复运行会更新这些输出。
3. 双击 `run.bat` 打开中文界面。平时只需这一步。需要从原始 CSV 复算时，双击 `rebuild_0920.bat`，程序会合并分卷、校验两份 CSV、复算标定曲线并核对两张参考 BMP。大文件读取期间请等待。

仅将发布包上传至内网仓库可直接运行 `upload.cmd`，只需 Git for Windows 和已授权的 SSH 密钥，详见 [GITEA.md](GITEA.md)。

## 第一次在界面中转换

1. 先选 [GT_0920.mat](results/GT_0920.mat)，再选 [LP_0920.mat](results/LP_0920.mat)。更换 GT 会清空 LP。
2. 选择 [模拟相位 phase.npy](results/phase.npy)，类型选「相位（弧度）」。本例波长 650 nm，折射率 1.62，高度偏移 0 μm，曝光像素 0.25 μm，增益上限选「自适应（六档）」。
3. 另选输出文件名，点击「生成 BMP（GT + LP）」。输出应与 [GT_LP.bmp](results/GT_LP.bmp) 一致。清除 LP，换一个输出名，再生成仅 GT 的 [对照图](results/GT.bmp)。
4. 换成自己的图案时，核对输入单位、材料、波长和**实际曝光像素尺寸**。仅在工艺一致时复用这组标定表。建议先小样验证。

## 两组示例和预期结果

| 示例 | 输入和参考 | GT 最大深度 | LP 波段 | 自动上限 | 模拟剂量 RMSE（灰度级） |
|---|---|---:|---:|---:|---:|
| 全模拟 | [输入](examples/simulated) · [输出](examples/expected) | 2.0007 μm | 9 | 3 倍 | 6.23148 → 0.50273 |
| 0920 实测标定 + 模拟相位 | [原始数据](data/0920) · [输出](results) | 3.0338 μm | 8 | 4 倍 | 4.17498 → 2.62250 |

两个例子均为 256 × 256 的模拟相位，灰度超限比例均为 0。上限随输入图案变化。RMSE 衡量带内模拟剂量误差，实际加工深度需另做曝光测量。

![0920 实测 GT、归一化 MTF 与补偿增益](results/curves.png)

### 在界面中练习标定

- **全模拟**　点「用二维高度图标定 GT」，选择 `examples/simulated/gt.txt`，检查 35 个窗口并保存。点「用一维轮廓标定 LP」，选择同目录的 `lp.csv` 和第一组周期，核对 9 个波段并保存。再选同目录的 `phase.npy`，使用上面的演示参数。可通过 `python dlwl_gt_converter/demo.py outputs/new_example` 在新目录生成数据。
- **实测 0920**　先运行 `rebuild_0920.bat` 或 `python restore_gt.py`。在 `data/0920/` 中先选 `gt_*.csv` 标定、保存，再选 `lp_*.csv`。两次匹配提示都选「是」，载入[复核坐标](dlwl_gt_converter/review_0920.json)。复核后另存 MAT。点击「重新分析」会重置坐标，重新选择原文件即可恢复。
- **注意**　GT 右侧有相邻图案，直接自动选基底会高估至约 3.96 μm。LP 采用 2、3、4、6、8、10、16、60 μm 共 8 个周期。1 μm 信号太弱已排除，2 μm 的拟合 R² 约 0.599，建议复测。请对照[取样图](results/sampling.png)与[标定表](results/LP_curve.csv)。复核坐标只匹配原始文件的 SHA-256。

## macOS、Linux 或命令行

在发布包根目录执行。Linux 如需界面，请安装系统对应的 Tk 包（如 python3-tk）。Windows 可将下面前两行换成根目录的 `install.bat` 和 `.venv\Scripts\activate.bat`（cmd）。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r dlwl_gt_converter/requirements.txt
python run_examples.py
python dlwl_gt_converter/app.py
```

以下命令可独立选用。第一条仅用 Python 标准库还原 GT，第二条自动完成还原和全流程复核。第三条直接转换一张图。省略 `--lp` 和 `--pixel-um` 可生成仅 GT 结果，用 `--max-gain 2.5` 可指定固定上限。请使用新的输出路径以免覆盖文件。

```bash
python restore_gt.py
python run_examples.py --raw
python dlwl_gt_converter/converter.py --gt results/GT_0920.mat --lp results/LP_0920.mat --input results/phase.npy --type phase --pixel-um 0.25 --max-gain auto --output outputs/my_dose.bmp
python -B -m unittest discover -s dlwl_gt_converter -v
```

单元测试使用模拟数据，无图形显示时界面测试会跳过。实测复算由 `--raw` 完成。原始 GT 为 523,957,815 字节，仓库内以 5 个 gzip 分卷无损保存。还原后可在 Linux 运行 `sha256sum -c SHA256SUMS` 检查数据与参考文件。请保留分卷，避免将还原后的大 CSV 再提交到 GitHub。

## 用测量数据标定

高度、横坐标和测量间距均以 **μm** 为单位，凹陷方向的高度应更低。文本支持逗号、分号、制表符和空格分隔。默认从前 40 行寻找连续数值行，识别错误可手动指定表头行数（无表头填 0）。支持实数 NPY 和 SciPy 可读取的传统 MAT 文件。MAT 有多个候选数组时填写高度变量名。MATLAB v7.3 请另存为 `-v7`。

### GT 二维高度图

- [cal_gt_3D.m](matlab_gtlp/cal_gt_3D.m) 对应的仪器文本默认去掉首列再转置，读取表头中的 X、Y resolution。对已经排好的纯高度矩阵，取消「仪器格式」，填写列间距 Δx、行间距 Δy。NPY/MAT 默认按纯矩阵处理。红线预览按窗口缩放，实际截面距离按两个测量间距计算。
- 适用于 [generate_GT.m](matlab_gtlp/generate_GT.m) 的等间距灰度块，首尾各有一个 255 定位块。有效块数不含定位块，默认 35。默认对中心 5 μm 窗口取中位数。选择穿过整排灰度块的截面，首尾留出未曝光的水平基底。
- 程序沿长轴自动取线，用截面两端约 0.4% 的数据估计基底倾斜，识别定位块并判断灰度顺序。可点「重画截面」在上图选两个端点，或在深度图重选基底、首尾定位块中心。若彩色窗口偏离块中心，请先纠正再保存。
- 保存 `dose/dep_list` 及原始取样值、截面和取样位置。使用单调回归合并局部反向波动，再线性插值，省去手动删点和选择多项式阶数。请检查曲线与有效点数，大片平台或异常跳变应复核测量。

### LP 一维高度轮廓

- 先选择同一工艺下的 GT。输入单列高度时填写测量步长 Δx，两列按位置和高度读取。位置须严格单调。两端应保留未曝光基底，可在深度图重选两个基底点。
- 周期按截面从左到右排列。第一组来自 [cal_lp.m](matlab_gtlp/cal_lp.m)，第二组来自 [Gen_Cal.m](matlab_gtlp/Gen_Cal.m)。两组不同，请核对实际样板，必要时直接编辑。可勾选反向读取。归一化振幅填写生成图案时的 `amp_list`，默认 0.25。
- 自动检测安静间隔。若分段有误，点「重选波段」，逐组点击有效波形的左右边界，避开间隔和边缘过渡。每段至少 8 个点、1.5 个周期，步长须小于半周期。
- 先通过 GT 将深度还原为等效灰度，再按已知周期拟合正弦、余弦和线性背景，用所有周期估计峰峰值。保存 `f0/mod`、波段边界和扣除线性趋势后的拟合 R²。R² 低于 0.35 或单段超出 GT 范围的点超过 5% 会提示复核。R² 仅反映波形匹配，不能替代加工验证。

修改参数后点「重新分析」，手动标记将重置。Python 新标定文件采用数值采样表，能直接在本工具中使用。它们不含 MATLAB 的 `cfit` 对象，不能直接替代要求 `gt_model.gt_fit` 或 `lp_model.mtf_fit` 的 MATLAB 脚本。标定方法与 MATLAB 手动选点拟合存在差异。

## 转换已有图案

1. 选择 GT 文件。可读取 `gt_model` 中的 `gt_coeff/dose_coeff/gt_x/dose_x` 或 `dose` 与 `dep_list`、`depth` 中的一项。通过选择按钮更换 GT 会清除之前的 LP。
2. 如需补偿，再选 LP。支持 `f0/mod` 和 `cal_lp.m` 导出的 `lp_model`（`mtf_coeff`、`f_max`、`fit_type`）。支持 exp1、exp2、power1、power2、poly2、poly3、poly5。LP 留空时仅做 GT 转换。
3. 核对输入类型。普通图片按 8 位灰度读取，预选 0～255 对应 0～2π。NPY/NPZ/MAT 预选弧度相位，高度可选米或微米，深度用微米。多变量文件建议填写变量名。输入须为有限实数二维矩阵。
4. 启用 LP 时必须填写实际**曝光像素边长**，单位 μm/像素，不能用轮廓仪测量步长代替。像素假设为正方形。输出文件应另存为 BMP，保留原始数据。
5. 检查结果提示。深度超范围表示部分数据被限制在 GT 可逆区间，可核对单位、相位范围及高度偏移。灰度截断过多时请先检查模型，再考虑降低 LP 上限。频率网格最大增益为 1 时没有频率被放大。首次使用建议小样曝光并复测。

### 计算约定

- 相位转换沿用原 Python 基准。高度等于相位除以 2π 再乘以波长（μm）除以折射率减一。目标深度等于 GT 灰度 255 的标定深度减去高度及偏移。直接输入深度时忽略偏移。
- 在 GT 逆映射之后、量化之前进行二维实数 FFT。按径向频率 `hypot(fx, fy)` 查 MTF，假设响应各向同性、图案周期延拓。非周期图案边界可能有振铃。采样模型按最大响应归一化，补入零频响应 1 后线性插值。拟合模型使用 MATLAB 系数顺序。
- 仅在 `0 < f <= f_max` 内使用 `clip(1/MTF, 1, max_gain)`。直流和未标定高频保持原值。标定带内 MTF 非正或非有限时停止转换。逆变换后限制到 0～255，再截取整数，保存 8 位 BMP。直流保持发生在量化及截断前。

### LP 自适应增益上限

选择 LP 文件后默认使用「自适应（六档）」。每张图单独扫描 1.5、2、2.5、3、3.5、4 倍。可在下拉框选择或直接输入大于等于 1 的固定值。上限只约束各频率的逆 MTF 增益，例如上限为 3 倍时，理论增益 1.81 倍的分量只放大 1.81 倍。

1. 以 GT 反查得到的浮点曝光剂量为目标。六档共用目标频谱和 MTF 矩阵。
2. 每档先补偿，再将灰度截断至 0～255 并转为 8 位整数。正向模拟使用这张实际可输出的图。不会把整张图重新拉伸到 255。
3. 将量化图的频谱乘以正向 MTF（不超过 1，直流为 1）。模拟和目标均只保留标定带内分量，包含直流。按 Parseval 等式计算对应空间域的均方根误差（RMSE），单位为灰度级。
4. 选择未舍入的 RMSE 最小的一档。误差相同时优先选择灰度超限比例低的档位，仍相同则选较小上限。只保存获选的 BMP。界面和命令行都会显示各档误差与超限比例。

超限比例指量化前小于 0 或大于 255 的像素占比。界面显示的是模拟曝光剂量误差，未经过 GT 正向模型换算为加工深度误差。六档均有明显超限时可试用更低的固定上限，并通过小样复测。清除 LP 可直接生成仅 GT 的对照图。
