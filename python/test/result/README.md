# 0920 实测标定复核

使用 [0920 原始测量](../../../examples/0920/measurements) 和 [0.5 μm 图案配置](../../../examples/patterns/0.5um/pattern.json)。只有两份 CSV 的大小和 SHA-256 都与记录一致时，自动标定才会使用[已复核的截面、基底和 LP 窗口](../../../examples/0920/review.json)。

![GT 和 LP 复核页](review.png)

## GT 二维高度

![去倾斜截面与实测深度](GT_review.png)

[手动标定窗口](manual_GT.png) · [35 个实测点](GT_points.csv) · [GT.mat](GT.mat)

- 截面从像素 (0, 513) 到 (30372, 513)。指定基底位于 16 和 3677 μm，使用附近采样点的中位高度确定基底直线。上图显示基底高度减去截面高度，凹陷为正。右侧定位块后的起伏在 GT 取样区之外。
- 绿色窄窗宽 5 μm。下图圆点是各窗中位深度相对零灰度块的差值。低灰度的微小负值保留用于复核。蓝线是单调校正并合并平台后的 32 个标定节点，最大深度 3.0338 μm。
- 本次扫描中灰度从高到低，点表按灰度从低到高排列，因此对应的取样中心从右到左。

## LP 一维轮廓

![去倾斜轮廓与实测 MTF](LP_review.png)

[手动标定窗口](manual_LP.png) · [九段实测点、周期和拟合优度](LP_points.csv) · [LP.mat](LP.mat)

- 基底取 35 和 790 μm。上图窗口按原始段号排列。点击软件中的段号可以放大检查。
- 第 1 段设计周期 1 μm，空间频率 1 μm⁻¹，拟合 R² 为 0.0415，低于 0.35 阈值。保留实测点并标红叉，补偿采用第 2～9 段，最高有效频率为 0.5 μm⁻¹。横轴按空间频率从低到高绘制，段号顺序与上图相反。

## 保存的中间数据

两份 MAT 都包含沿轮廓距离 `distance_um`、去倾斜深度 `depth_um`、各取样窗边界 `windows_um`。本批指定基底坐标在 `refs_um`。GT 的 `raw_dose` 与 `raw_depth` 对应实测点，`dose` 与 `dep_list` 对应校正线。LP 的 `all_periods_um`、`all_mod`、`all_fit_r2` 和 `valid_mask` 保留全部段的信息。

从仓库根目录运行 `python python/test/reproduce_0920.py` 可还原原始测量、重新标定并核对文件。脚本更新两份 MAT、两张复核图、两份点表和 [GT_LP.bmp](GT_LP.bmp)。界面截图另行采集。曝光 BMP 使用[模拟相位](../../../examples/0920/results/phase.npy)，波长 650 nm、折射率 1.62、偏移 0，输出与[参考曝光图](../../../examples/0920/results/GT_LP.bmp)逐像素相同。实际加工高度仍需曝光后测量。
