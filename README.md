# GTLP Studio · 灰度光刻标定与 DOE 设计

**[下载 Windows x64 单文件版](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/software-gpu/windows/GTLP-Studio.exe)** · **[七种初始化、多尺度优化和 Dose 平滑使用说明](docs/multiscale.md)** · [文件校验](windows/SHA256SUMS)

**首次使用**　打开「加工与光场」，点击「载入赵钱孙示例」。软件填入 1227 标定、三张 128 × 128 原图和已验证的参数。选空输出目录，在「计算设备」配置并测试 SSH，点击「开始优化」。也可取消 SSH 改用本机 CPU。载入示例不会登录或启动任务。

在「目标与损失 → 初始化与分辨率」可选恒定、随机、单次反传、多轮 GS、解析透镜、解析多焦点、自定义。多尺度与平滑独立控制。示例从恒定 1 μm 开始，启用多尺度和权重 1 的平滑，1000 步后输出 4000 × 4000 的加工 BMP。更换方案时先选预设，再调整初值和约束。

**[旋转双光斑复现与多距离优化](docs/psf.md)** · 多物距、多像距、物像距配对或全部组合、平面波多工作距离。可在「目标与损失」设置每步抽取条件数和种子。

**[正式 RGB 优化与复现](docs/rgb-replay.md)** · [鹦鹉输入](docs/rgb/Parrot.png) · [三圆输入](docs/rgb/Circles.png)

「加工与光场」支持留空初始 BMP，独立设置设计与加工间距。选择「目标与损失 → 正式 RGB」预设后，可直接导入彩色 PNG，在云端进行多轮相位反传与 Dose 联合优化，查看三色合成结果。

**[新版操作说明 · 按高度限制 Dose 与 SSH 自动查找 Python](docs/dose-bounds.md)**

GTLP Studio 用实测的灰度–深度关系（GT）和空间频率响应（LP），预测激光直写后 DOE 的高度与光场。给定目标光强图，还可以**直接优化每个像素的曝光灰度**，得到可送入直写机的 8 位 BMP。

[下载 Windows x64 软件](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/software-gpu/windows/GTLP-Studio.exe) · [下载案例包](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/software-gpu/examples/quick-start.zip) · [完整源码和数据](https://github.com/Freedom-heart/gtlp_doe/archive/refs/heads/software-gpu.zip) · [安装与运行](docs/running.md)

## 云端 GPU 版快速开始

[SSH 设置、示例与故障排查](docs/cloud-gpu.md) · [核对 SHA-256](windows/SHA256SUMS)

在 Windows 上设定参数并查看实时相位和损失。勾选 SSH 后，Linux 服务器用 PyTorch 执行迭代，桌面端接收最后一步的设计，完成复算并写入所选目录。本机无需 NVIDIA 显卡。也可不勾选 SSH，直接使用本机 CPU。

1. 打开「加工与光场」，选择「理想相位设计」，或在「实测 GT / LP 直写」勾选「优化曝光 BMP」。
2. 添加目标图，设置波长、距离和迭代次数。到「计算设备」勾选 SSH，粘贴平台指令并解析，核对主机指纹，输入密码，Python 保留 python3 自动查找或填绝对路径。
3. 选 `cuda:0`，点击「登录并测试计算」。看到预期显卡型号后选择空目录，开始优化。

**统一导出末步。** 设定 1000 步时，导出第 1000 次更新后的相位或曝光图。第 0 步是初值。中间缩略图可回看，损失曲线保留在 `loss.csv`。固定波长、波长扰动、各损失函数和两种计算设备遵循同一规则。

仓库原有的案例、截图及预生成文件保留为历史参考，部分旧报告中的字段名或结果可能有差异。新版字段见[结果说明](docs/cloud-gpu.md#输出文件)。

## 光源线宽

在「加工与光场 → 光学设置」中勾选「波长扰动」，例如选 630 nm、FWHM 20 nm，训练在 620–640 nm 内随机抽取波长，导出最后一步并按光谱加权复算光强。「验证 Dose」支持相同参数。两处都支持浮点光强 NPY 目标。[查看抽样、验证与使用说明](docs/optics.md#光源线宽与波长扰动)

## 2 mm 平面波 DOE 与 Dose 验证

[下载 2 mm 案例包](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/software-gpu/examples/1227-2mm.zip) · [查看结果和复算步骤](examples/1227/2mm/README.md)

1 μm 设计网格，0.5 μm 曝光，每个灰度复制成 2×2。单距离 30 mm 和双距离 30、50 mm 分别训练 1000 步。在「加工与光场 → 验证 Dose…」中载入案例或自己的 8 位曝光图，可独立预测高度、相位和光强。

## 1227 实测标定与百家姓 DOE

从 [data2.0](https://github.com/Freedom-heart/gtlp_doe/releases/tag/data2.0) 的二维 GT 和一维 LP 提取 35 个灰度点和 9 段响应。下图为第二张 DOE 在三种平面波分别照明时的预测结果。每个波长对应两个观测距离，六幅光强共用一张曝光图。

[1227 标定、取样窗与操作说明](examples/1227/README.md) · [下载 1227 体验包](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/software-gpu/examples/1227-studio.zip) · [单平面 BMP](examples/1227/single/optimized.bmp) · [双平面 BMP](examples/1227/dual/optimized.bmp)

![1227 三波长双平面模拟光强](examples/1227/dual.png)

## 用实测标定设计圆环光场

给定一张初始曝光图，希望 650 nm 平面波经过 DOE 后，在 1 mm 处形成圆环。用 0920 实测 GT/LP 预测加工响应，优化 30 步，**8 位曝光图的模拟光强 MSE 从 0.34685 降至 0.01185**。

| 目标光强 | 初始 BMP 的预测光强 | 优化 BMP 的预测光强 |
| --- | --- | --- |
| ![合成圆环目标](python/test/result/optics/ring.png) | ![初始光强](python/test/result/optics/forward/01_intensity.png) | ![优化光强](python/test/result/optics/optimized/01_intensity.png) |

实测数据来自标定片。圆环是合成目标，右侧两张图为模拟结果。各预览图独立拉伸，定量比较请用 [NPY 和损失记录](python/test/result/optics)。实际加工后还需测量高度与光强。

### 在桌面软件里复现

解压案例包，双击 EXE。只用 `04-optics` 文件夹就能完成本例。

1. 在「加工与光场 → 光学设置」选「实测 GT / LP 直写」，载入 [GT_LP.bmp](python/test/result/GT_LP.bmp)、[GT.mat](python/test/result/GT.mat) 和 [LP.mat](python/test/result/LP.mat)。
2. 设 pitch 为 **0.5 μm**，L 留空，选平面波，波长 650 nm，d₂ 为 1 mm，折射率留空。先关闭「优化曝光 BMP」，选择空目录运行，查看[初始高度、相位与光强](python/test/result/optics/forward)。
3. 换一个空目录，勾选「优化曝光 BMP」。在「目标与损失」追加 [ring.png](python/test/result/optics/ring.png)，选 MSE，目标均值 50%，迭代 30 步，学习率 1。使用本机 CPU，点击「开始优化」。
4. 在「迭代监视」查看损失和相位。完成后核对 [loss.csv](python/test/result/optics/optimized/loss.csv) 和 [simulation.json](python/test/result/optics/optimized/simulation.json)。本例导出第 30 步，曝光文件是 [optimized.bmp](python/test/result/optics/optimized/optimized.bmp)。

[逐像素计算示例与 PyTorch 代码](docs/optimization.md) · [一键复现脚本](python/test/optics_demo.py) · [界面与输出字段](docs/optics.md)

## 软件怎样优化曝光灰度

「实测 GT / LP 直写」按所选初始化方式生成浮点灰度矩阵 **D**。只有自定义直写初值需要载入曝光文件。GT、LP、照明和传播参数保持固定，训练结束后做一次 8 位量化并复算。

```mermaid
flowchart TD
    A["选择初值 · 可选自定义 BMP 或 NPY"] --> D["当前网格浮点灰度 → 插值至设计网格"]
    D --> L["LP 正向频率响应 → 有效灰度"]
    L --> G["GT 灰度到深度 → 预测高度"]
    G --> P["按波长计算相位 → 调制入射光场"]
    P --> I["衍射传播 → 各观测面光强"]
    T["目标光强图"] --> M["逐面计算 MSE，再取平均"]
    I --> M
    D --> S1["可选相邻灰度平滑项"]
    S1 --> B
    M --> B["反向求梯度 → Adam 更新 → 限幅到可用灰度区间"]
    B --> D
    M --> Q["完成指定更新次数，取末步浮点灰度"]
    Q -->|训练结束| S["取整一次，生成 8 位 optimized.bmp"]
    S --> O["按实际 BMP 灰度复算各面，报告量化误差"]
```

- **训练**使用浮点 D，梯度从光强误差经衍射、相位、高度、GT 和 LP 传回 D。默认灰度范围为 0～255。启用高度约束时按 GT 缩小灰度窗口，再对末步 BMP 检查预测高度。
- **导出**时仅取整一次，采用最后一次更新的浮点灰度。「迭代监视」与 `loss.csv` 记录浮点损失。圆环案例的浮点 MSE 为 0.01185422，最终 BMP 复算为 0.01184546，变化为 −0.00000876。
- **多波长、多平面**共用一张曝光图和同一份预测高度，各配置按波长、入射波和距离分别传播。默认最小化各面 MSE 的算术平均，也可选 RRMSD、目标区域能量或[自定义损失](docs/optics.md#损失函数与能量)。

[完整公式、梯度实现与源码位置](docs/optimization.md) · [多平面训练 Notebook](python/test/optimize_gtlp.ipynb)

## 从自己的数据开始

四个工具可以独立使用。已有同工艺的标定表时，可以直接做相位转换或光场优化。

| 手头的数据或任务 | 软件入口 | 操作和结果 | 对应案例 |
| --- | --- | --- | --- |
| 要制作标定片 | 标定图案 | 选曝光像素和 LP 周期，保存联合曝光图与配套配置 | [0.5 μm 像素、2 μm 最短周期](examples/patterns/0.5um-2um) |
| 已测量标定片 | 测量标定 | 二维 GT 高度 CSV 和一维 LP 轮廓 CSV，依次复核模型并保存两份 MAT | [0920 实测取样、拟合与选模](python/test/result/README.md) |
| 已有目标相位 | 相位转换 | 按 GT 反查灰度，用有上限的 LP 逆响应预补偿，生成曝光 BMP | [0920 标定与模拟相位](examples/0920/results) |
| 已有直写 BMP | 加工与光场 → 实测 GT / LP 直写 | 按 LP 正向响应、GT、相位和传播预测光强。加入目标图后可优化曝光 | [圆环案例](python/test/result/optics) |
| 只有目标光强，尚无标定 | 加工与光场 → 理想相位设计 | 优化 650 nm 基准相位，保存 `phase_650nm.npy`。取得工艺标定后可交给「相位转换」 | [三色点源、两个观测面](python/test/result/point) |

### 案例一 · 加工新标定片

在「标定图案」选 **0.5 μm / 周期 2 μm**，或直接使用 [GTLP.bmp](examples/patterns/0.5um-2um/GTLP.bmp) 和 [pattern.json](examples/patterns/0.5um-2um/pattern.json)。按原尺寸加工，测量左侧 GT 的二维高度和右侧 LP 的一维轮廓。回到「测量标定」载入同一份配置，再选择两份 CSV。

| 图案 | 从左到右九段周期（μm） | 首段每周期像素数 | 设计最高频率 |
| --- | --- | ---: | ---: |
| 新图案 | 2、3、4、5、6、8、10、16、60 | 4 | 0.5 μm⁻¹ |
| [0920 原图](examples/patterns/0.5um) | 1、2、3、4、6、8、10、16、60 | 2 | 1 μm⁻¹ |

两张图的曝光像素都是 0.5 μm，LP 总长也都是 698.5 μm，**只核对总长无法区分周期表**。0920 首段 R² 约为 0.0427，复核后采用第 2～9 段，有效上限为 0.5 μm⁻¹。[1227 实测](examples/1227/README.md)使用新图案，统一避开每段两端各 5 μm 的过渡区后保留九段。请为新批次重新标定，保留配套的 GT 和 LP。

[加工尺寸、扫描位置与手动标定](docs/calibration.md) · [0920 逐段核对](examples/0920/README.md) · [曲线复核示例](python/test/result/review.png)

### 案例二 · 把相位文件变成曝光图

用案例包 `03-conversion` 中的 `phase.npy`、`GT_0920.mat` 和 `LP_0920.mat`，填 650 nm、折射率 1.62、偏移 0、曝光像素 0.5 μm，选择自适应增益。软件比较六档增益上限。本例选中 **3.5 倍**，带内剂量 RMSE 为 **0.50081 个灰度级**，生成的 BMP 可作为圆环案例的初值。

「相位转换」按目标高度反推曝光，评价的是剂量偏差。「加工与光场」从实际曝光预测光强，评价的是观测面偏差。已有补偿 BMP 可以直接送进第四页，避免重复逆补偿。[查看换算与增益选择](docs/calibration.md#相位转换与曝光补偿)

### 案例三 · 三色点源与两个观测面

用案例包 `05-point` 的六张目标图，波长设为 `650 520 450` nm，点源到 DOE 的距离 d₁ 设为 100 mm，DOE 到屏的距离 d₂ 设为 `1 2` mm，勾选「全部组合」。按编号添加六张目标图。两种设计方式使用不同网格，物理宽度均为 0.128 mm。

| 设计方式 | 网格与初值 | 迭代参数 | 六面平均 MSE |
| --- | --- | --- | --- |
| [理想相位设计](python/test/result/point/design) | 128 × 128，pitch 1 μm，初始相位 π | 100 步，学习率 0.02 | 1.21364 → 0.59104 |
| [实测 GT / LP 直写](python/test/result/loss/metrics.csv) | 256 × 256，pitch 0.5 μm，初值用 `04-optics/GT_LP.bmp` | 30 步，学习率 1 | 1.13817 → 0.62715 |

两组的初值、采样和步数不同，表中数字用于复现各自案例。[单独多波长、多平面、逐项配对及全部组合的实测标定仿真](docs/optics.md#波长和观测面怎样组合)列出了目标顺序和量化误差。想比较不同损失，请看[同一张直写图的四组对照](docs/optics.md#怎样在图形和能量之间选择)。

## 详细说明

| 我想了解 | 文档 |
| --- | --- |
| 如何选周期、测量、复核 GT 与 LP、在 MATLAB 中读取 MAT | [标定与相位转换](docs/calibration.md) |
| 浮点灰度如何更新，为什么 LP 在 GT 前，如何核对每一步 | [直写优化实现](docs/optimization.md) |
| 如何设置光源、损失和预览，怎样读懂多面结果 | [光场操作与案例](docs/optics.md) |
| Windows 软件、源码运行、SSH GPU 自检和打包 | [运行与部署](docs/running.md) |
| 复现实测和模拟案例、运行测试 | [案例与测试](python/test/README.md) |

[整合版 Python](python) · [原版 MATLAB 与 Python](original) · [案例数据](examples) · [Windows 软件与校验值](windows)
