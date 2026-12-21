# 0920 实测数据复核

[新版软件的曲线复核和取样数据](../../python/test/result/README.md) · [GT 实测标定曲线](../../python/test/result/GT_review.png) · [LP 实测 MTF](../../python/test/result/LP_review.png)

本批 LP 已确认为 **0.5 μm/像素**。标定与图案生成共用 [pattern.json](../patterns/0.5um/pattern.json)。原版 [cal_lp.m](../../original/matlab_gtlp/cal_lp.m) 的默认周期表对应另一张 1 μm 图，直接用于 0920 会错标前四段。新版 [GT_0920.mat](results/GT_0920.mat) 和 [LP_0920.mat](results/LP_0920.mat) 已重新计算，请配套使用。

## 两张原图和九段实测的对应关系

[1 μm 原图](../patterns/1um/260122_gt_lp_1um.bmp) 为 4565 × 122 像素，[0.5 μm 原图](../patterns/0.5um/2600111_gt_lp_5mm_0_5um.bmp) 为 9117 × 240 像素。两图首段都以 96、159 两个灰度交替。一次完整重复占两像素，分别对应 2 μm 和 1 μm。两张图的 GT 都有 35 个有效块和两个定位块，横向节距 100 μm。仅凭 GT 节距无法区分这两张图。

[九段实测周期、窗口和拟合结果](results/period_check.csv) 按当前解析 GT 反算。第 1 段 R² 为 0.0427，低于 0.35，采用第 2～9 段，有效上限 0.5 μm⁻¹。

## 从 CSV 复算

在仓库根目录运行 `python python/test/run_examples.py --raw`，或者双击 `python/test/rebuild_0920.bat`。程序合并 [5 个 GT 分卷](measurements/parts)，校验两份原始文件，再按[复核位置](review.json)重新计算。还原后的 GT 为 523,957,815 字节。只检查周期时可运行 `python python/test/audit_0920.py`。

界面中选择 **0.5 μm** 档或加载配套配置，依次选择还原后的 GT 和 [LP 原始文件](measurements/lp_ml3_normal_0.6_0.9_160_f0_130s_0920.csv)。未预选配置时程序也会自动识别这组文件。仅当原始 CSV 的 SHA-256 匹配时才使用复核坐标。误选其他档位会提示切换。

- **GT**　30,373 个位置，每个位置 1,020 个高度样本。转置后 Δx 为 0.125 μm，Δy 为 0.125601 μm。选第 514 行，基底选 16 和 3677 μm，避免右侧相邻图案把最大深度高估到约 3.96 μm。35 个取样窗宽 5 μm，合并平台后保留 32 个深度点。中心截面最大深度 3.0338 μm，26 条截面复核范围为 3.000～3.076 μm。
- **LP**　26,488 个高度点，测量间距 0.03125 μm，基底选 35 和 790 μm。标称归一化振幅为 0.25，按最长周期响应归一化。测量间距只用于构造仪器位置轴。
- **补偿演示**　使用模拟相位、650 nm 波长、折射率 1.62、偏移 0 和曝光像素 0.5 μm。256 × 256 像素对应 128 × 128 μm。自适应选中 3.5 倍上限，模拟剂量 RMSE 从 3.32927 降至 0.50081 灰度级，灰度超限比例为 0。预测高度约 0.786～1.229 μm，尚未进行该目标图案的实物复测。

![实际截面与九个位置的复核](../../python/test/result/review.png)

[35 个 GT 取样点](results/GT_35.csv) · [GT 曲线](results/GT_curve.csv) · [LP 曲线](results/LP_curve.csv) · [增益扫描](results/simulation.csv)
