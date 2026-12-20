# GT / LP 标定与灰度光刻曝光图转换

## 1. 功能

用一套 Python 工具完成 **生成联合标定图案 → 加工测量 → 读取 GT / LP 高度 → 建立标定表 → 补偿目标图案 → 输出曝光 BMP 和预测高度**。支持中文界面和命令行，无需 MATLAB。

| 目录 | 内容 |
| --- | --- |
| [original](original) | 两套原版代码，包含 [MATLAB 标定程序](original/matlab_gtlp) 和[原版 Python 转换器](original/dlwl_gt_converter) |
| [python](python) | 整合版程序、启动脚本、标定与转换工具、测试 |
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

- **先标定 GT。** 沿二维高度图取截面，扣除基底倾斜，根据定位块和配置确定各灰度块中心，取中间 5 μm 窗口的深度中位数。单调校正后保存灰度与深度关系，供正向计算和反查使用。
- **再标定 LP。** 用相同配置的段宽和间隔定位各段，按 GT 把深度反查成等效灰度。在指定周期上拟合正弦、余弦及线性背景，得到各段调制度和归一化响应 MTF。核对段号、周期和 R²。异常时重选基底或波段，避免将后续频率顺次前移。
- 新标定表保存配置标识和曝光像素。程序检查 GT 和 LP 的配置是否匹配。相同图案可以用于不同工艺，仍须核对批次。历史 MAT 可直接加载，缺少曝光像素时需手填。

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

[下载当前分支 ZIP](https://github.com/Freedom-heart/gtlp_doe/archive/refs/heads/release/gtlp-1.0.zip) 并完整解压。Windows 建议安装 64 位 Python 3.11～3.13，勾选 PATH 和 Tcl/Tk。进入 [python](python) 目录，首次双击 `install.bat` 联网安装依赖，之后双击 `run.bat`。

1. 点「生成或选择 GTLP 图案」，选择最小线宽或修改最短周期和曝光像素。点「生成并用于标定」并选一个新目录。已有样片可直接载入当时的 `pattern.json`，也可选择相同档位后点「仅用于标定」。
2. 加工、测量后依次点「用二维高度图标定 GT」「用一维轮廓标定 LP」。核对截面、基底和窗口位置，确认后另存 MAT。使用纯高度矩阵时取消「仪器格式」并填写测量步长。
3. 选择相位、高度或深度图，核对输入类型和单位。支持 NPY、NPZ、MAT 和常用灰度图片。8 位灰度相位按 0～255 对应 0～2π 处理。确认曝光像素与工艺相符，选择输出路径并生成 BMP。
4. 已有标定表时直接选 GT，再选 LP。曝光像素取自标定记录，仪器扫描步长仅用于测量坐标。若提示深度越界或灰度截断，先检查单位和偏移，再核对标定范围。

<details>
<summary>命令行示例，可完整跑通 2 μm 模拟加工与标定</summary>

在仓库根目录执行。Linux 图形界面需要 Tk。Windows 安装后可用 `python\.venv\Scripts\activate.bat` 激活环境。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r python/requirements.txt
python python/app.py
```

以下示例使用新的输出目录。第 2 行模拟仪器导出，实际加工时换成真实 CSV。命令行默认读取首列为位置且需转置的 GT 仪器文件，LP 为位置、高度两列。

```bash
python python/patterns.py outputs/job/patterns --line-um 2
python python/demo.py outputs/job/data --config outputs/job/patterns/pattern.json
python python/calibrate.py outputs/job/patterns/pattern.json outputs/job/data/gt.csv outputs/job/data/lp.csv outputs/job/models
python python/converter.py --gt outputs/job/models/GT.mat --lp outputs/job/models/LP.mat --input examples/simulated/phase.npy --type phase --output outputs/job/dose.bmp --predict
```

自定义图案和测试命令如下。

```bash
python python/patterns.py outputs/custom --shortest-um 1.5 --pixel-um 0.25
python python/audit_0920.py
python python/run_examples.py --raw
python -B -m unittest discover -s python -v
```

</details>

## 4. 示例结果

- **新建实验练习**　[2 μm 示例](examples/patterns/2um) 含联合 BMP、模拟 CSV、九段标定表、曝光 BMP 和预测高度。模拟数据来自生成图案的灰度采样，未做实体加工。
- **0920 实测复核**　双击 `python/rebuild_0920.bat`，自动还原 GT 分卷，校验两份 CSV，重算标定并核对参考输出。建议预留 2 GB 磁盘空间。界面中选择 0.5 μm 档或载入[配套配置](examples/patterns/0.5um/pattern.json)。原始 CSV 校验通过后自动载入取样坐标。已有旧版文件时请同时替换 GT 和 LP 两份 MAT。详见[九段核对表](examples/0920/README.md)。
- **快速演示**　双击 `python/demo.bat` 即可运行全模拟和 0920 两组示例，输出到 `outputs/`。重复运行会更新这个目录中的示例结果。

| 示例 | 曝光像素 | GT 最大深度 | LP 采用段数 | 自动上限 | 模拟剂量 RMSE，灰度级 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [原全模拟示例](examples/simulated/results) | 0.25 μm | 2.0007 μm | 9 | 3 倍 | 0.50273 |
| [0920 实测标定与模拟相位](examples/0920/results) | 0.5 μm | 3.0338 μm | 8 / 9 | 3.5 倍 | 0.51835 |

两组都使用 256 × 256 模拟相位、650 nm 波长、折射率 1.62、偏移 0。不同曝光像素对应不同物理尺寸。表内误差只衡量模型模拟的灰度剂量。

![0920 的 GT 曲线和 LP 响应](examples/0920/results/curves.png)

[GT 标定表](examples/0920/results/GT_0920.mat) · [LP 标定表](examples/0920/results/LP_0920.mat) · [逐段拟合](examples/0920/results/period_check.csv) · [补偿曝光图](examples/0920/results/GT_LP.bmp) · [预测高度矩阵](examples/0920/results/GT_LP_height_um.npy)
