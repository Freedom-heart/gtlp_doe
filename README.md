# DOE 灰度光刻标定与曝光图转换

## 1. 功能

将 DOE 的**相位、高度或深度矩阵**转换为设备使用的 **8 位灰度 BMP 曝光图**。Python 程序提供中文界面和命令行，可直接加载已有的 MAT 标定表，也可以从仪器导出的高度数据重新标定。运行时无需 MATLAB。

| 功能 | 输入 | 输出 |
| --- | --- | --- |
| GT 灰度标定 | 灰度块的**二维高度图** | 灰度与加工深度的对应关系，保存为 GT MAT |
| LP 空间频率标定 | 周期图案的**一维高度轮廓**和同工艺 GT | 不同空间频率下的相对响应（MTF），保存为 LP MAT |
| 图案转换 | 目标图案、GT 和可选的 LP | 仅 GT 或经过 LP 补偿的曝光图 |

## 2. 处理流程

1. **从 GT 建立灰度与深度的关系。** 在二维高度图中截取穿过灰度块的一条线，扣除基底倾斜，取各块中心窗口的深度中位数。程序合并非单调的测量点，生成可按深度反查灰度的曲线。
2. **从 LP 估计细节衰减。** 用 GT 把一维轮廓的深度换算成等效灰度，按已知周期拟合各段波形，得到归一化的频率响应。周期越短，空间频率越高。
3. **把目标图案换算成曝光灰度。** 弧度相位按 `高度 = 相位 × 波长 / [2π × (折射率 − 1)]` 计算。高度输入按 `目标深度 = GT 最大深度 − (高度 + 高度偏移)` 换算。直接输入深度时跳过这两步。随后用 GT 反查灰度。
4. **按需启用 LP 补偿。** 程序在二维灰度图的频域中放大标定范围内被衰减的分量，保持直流和带外分量不变。默认比较 1.5、2、2.5、3、3.5、4 倍六档增益上限。每档先截断并量化到 0～255，再用 LP 模型模拟响应，选择带内剂量均方根误差（RMSE）最小的一档输出。

已有同工艺的 GT 和 LP 文件时，可以直接从第 3 步开始。只需 GT 转换时，留空或清除 LP。

## 3. 怎么使用

### 安装与启动

[下载当前分支的完整 ZIP](https://github.com/Freedom-heart/gtlp_doe/archive/refs/heads/release/gtlp-1.0.zip)，解压到可写目录。建议使用带 Tcl/Tk 的 64 位 Python 3.11～3.13。首次安装依赖需要联网。

**Windows** 安装 Python 时勾选 `Add Python to PATH`。在解压后的根目录双击 `install.bat`，看到 `Done` 后选择需要的操作。

| 双击文件 | 用途 |
| --- | --- |
| `run.bat` | 打开中文界面，转换自己的图案或标定新数据 |
| `demo.bat` | 自动运行两组示例，用现有 0920 标定表，无需解压 GT 原始数据 |
| `rebuild_0920.bat` | 自动还原原始 CSV、复算 0920 标定表并核对参考结果，建议预留 2 GB 磁盘空间 |

<details>
<summary>macOS、Linux 和命令行用法</summary>

在根目录执行以下命令。Linux 使用图形界面时需安装 Tk，例如 `python3-tk`。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r dlwl_gt_converter/requirements.txt
python dlwl_gt_converter/app.py
```

激活环境后也可以单独执行以下命令。Windows 在命令提示符中执行 `.venv\Scripts\activate.bat` 即可使用安装好的环境。

```bash
# 快速示例
python run_examples.py

# 还原原始数据并复算标定结果
python run_examples.py --raw

# 用已有模型转换一张图案
python dlwl_gt_converter/converter.py --gt results/GT_0920.mat --lp results/LP_0920.mat --input results/phase.npy --type phase --pixel-um 0.25 --max-gain auto --output outputs/my_dose.bmp

# 自动化测试
python -B -m unittest discover -s dlwl_gt_converter -v
```

省略 `--lp` 和 `--pixel-um` 可仅做 GT 转换。`--max-gain 2.5` 可指定固定上限。命令行会覆盖同名输出文件。

</details>

### 用现有模型转换一张图

1. 在「标定文件」中先选 [GT_0920.mat](results/GT_0920.mat)，再选 [LP_0920.mat](results/LP_0920.mat)。更换 GT 时界面会清空原来的 LP。
2. 选择 [phase.npy](results/phase.npy)，输入类型选「相位（弧度）」。本例使用波长 **650 nm**、折射率 **1.62**、高度偏移 **0 μm**。
3. 将「曝光像素」设为 **0.25 μm**，增益上限选「自适应（六档）」。另选输出路径，点击「生成 BMP（GT + LP）」。
4. 如需对照，点击「清除 LP」，更换输出文件名，再点击「生成 BMP（仅 GT）」。

**换成自己的图案时**，请填写实际波长、折射率和曝光图每个像素的物理边长。轮廓仪的测量步长只用于标定。灰度相位图按 0～255 对应 0～2π 读取，NPY、NPZ 和 MAT 默认按弧度相位读取。高度可选米或微米，深度用微米。若提示深度越界或灰度截断，请先核对单位、偏移和标定范围。

### 从原始数据重新标定

| 数据 | GT 文件 | LP 文件 | 取样方式 |
| --- | --- | --- | --- |
| [全模拟](examples/simulated) | `gt.txt` | `lp.csv` | 使用默认 GT 参数和第一组 LP 周期，共 9 段 |
| [0920 实测](data/0920) | `gt_*.csv` | `lp_*.csv` | 先运行 `python restore_gt.py` 或 `rebuild_0920.bat`，两次匹配提示都选「是」 |

1. 点「用二维高度图标定 GT」，选择 GT 文件。检查截面是否穿过整排灰度块，确认 35 个取样窗位于块中心后保存。使用自己的纯高度矩阵时取消「仪器格式」，填写列间距和行间距。
2. 点「用一维轮廓标定 LP」，选择 LP 文件。两列按位置、高度读取，单列需另填测量步长。按实际样板核对周期顺序、归一化振幅和各段边界，保存后两个模型会自动填回主窗口。
3. 选择对应的目标图案，按上面的转换步骤生成 BMP。请将新模型和图案另存，保留参考文件。

0920 的 GT 原始文件以 5 个无损分卷保存。程序会校验两份 CSV 的 SHA-256，匹配后才提供[复核坐标](dlwl_gt_converter/review_0920.json)。GT 右侧有相邻图案，直接自动选基底会把最大深度高估到约 3.96 μm。「重新分析」会清除复核位置，重新选择原文件即可恢复。详见[取样位置图](results/sampling.png)和[复核记录](TEST_0920.txt)。

## 4. 示例结果

两组示例使用同一张 **256 × 256 模拟相位图**。第一组使用模拟高度数据，第二组使用 0920 实测 GT 和 LP 标定表。运行 `demo.bat` 后，在 `outputs/simulated/` 和 `outputs/0920/` 中查看 `GT.bmp`、`GT_LP.bmp` 和逐档误差表 `scan.csv`。再次运行会更新这些文件。

| 标定数据 | GT 最大深度 | LP 有效周期数 | 自动上限 | 仅 GT 的 RMSE | GT + LP 的 RMSE |
| --- | ---: | ---: | ---: | ---: | ---: |
| [全模拟](examples/expected/scan.csv) | 2.0007 μm | 9 | 3 倍 | 6.23148 | 0.50273 |
| [0920 实测](results/simulation.csv) | 3.0338 μm | 8 | 4 倍 | 4.17498 | 2.62250 |

### LP 补偿前后

![两组示例的曝光灰度图与同一水平截面的补偿前后对比](results/dose_comparison.png)

左侧显示各图左上角 96 × 96 像素，统一按 0～255 显示。右侧比较同一行的曝光灰度。0920 示例中，补偿使灰度范围从 **164～194** 扩展到 **143～215**。两组示例的灰度超限比例均为 0。表中 RMSE 的单位为灰度级，衡量模拟剂量误差。实际加工深度仍需用曝光样片验证。

[仅 GT 的 BMP](results/GT.bmp) · [GT + LP 的 BMP](results/GT_LP.bmp) · [全模拟参考输出](examples/expected)

### 0920 实测标定曲线

![实测 GT 灰度与深度关系、LP 归一化响应及逆响应增益](results/curves.png)

[GT 曲线](results/GT_curve.csv)由 [35 个灰度块](results/GT_35.csv)合并得到 32 个深度点。[LP 曲线](results/LP_curve.csv)保留 2、3、4、6、8、10、16、60 μm 共 8 个周期。1 μm 信号过弱已排除，2 μm 波段拟合 R² 约为 0.599，建议复测。4 倍是本图选出的增益上限，各频率的实际增益由 MTF 决定。
