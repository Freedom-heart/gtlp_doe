# 一张曝光图如何通过 GT 和 LP 参与反向优化

[返回首页](../README.md) · [标定和补偿](calibration.md) · [配置光场与损失](optics.md) · [运行源码](running.md)

本文跟踪[圆环案例](../python/test/optics_demo.py)的实际计算。目标是在 650 nm 平面波照明下，让 1 mm 处的光强接近 [ring.png](../python/test/result/optics/ring.png)。输入是 256 × 256 的 [GT_LP.bmp](../python/test/result/GT_LP.bmp)，曝光间距 0.5 μm。训练变量只有浮点曝光灰度矩阵 **D**，大小与 BMP 相同。

## 先分清三种计算

| 操作 | 已知量 | 怎样得到输出 |
| --- | --- | --- |
| 相位转换 | 希望加工出的相位或高度 | 反查 GT 得目标灰度，施加有上限的 LP 逆响应，选出初始 BMP |
| 实测 GT / LP 直写优化 | 初始 BMP、配套 GT/LP、目标光强 | 正向模拟直写与衍射，用光强误差更新灰度 D，输出一张 8 位 BMP |
| 理想相位设计 | 网格与目标光强 | 直接优化 650 nm 的相位矩阵，每步对 2π 取模，输出 NPY。训练时跳过 GT/LP |

初始 BMP 可以来自相位转换，也可以由外部设计软件产生。第一种操作需要反查标定模型，第二种操作只需反复计算**正向加工响应及其梯度**。在直写优化中重复施加逆 MTF 会改变输入指令的含义。

## 从浮点灰度到观测面

### 1. 限幅与 LP 频率响应

初值由 8 位 BMP 转为浮点数，天然落在 0～255。每次更新后再投影回这个范围。LP 描述的是光刻工艺对不同空间频率的灰度调制保留了多少。软件将一维条纹测得的 MTF 按径向频率扩展到二维，假设不同方向的加工响应相同。

$$
f=\sqrt{f_x^2+f_y^2},\qquad
D_{\rm eff}=\mathcal F^{-1}\!\left[H_{\rm LP}(f)\mathcal F(D)\right].
$$

频率由曝光像素间距决定，单位 μm⁻¹。程序保留直流，带内使用拟合的正 MTF 并将其上限设为 1，超过有效上限的频率响应置零。这里的零表示模型不预测该频段的加工贡献。LP 在原图尺寸上做 FFT，边界按周期延拓。后面用于光学传播的零填充属于另一步计算。

以 [0920 LP 模型](../python/test/result/LP.mat) 为例，0.5 μm 像素的轴向采样上限为 1 μm⁻¹，实测可靠上限为 0.5 μm⁻¹。在 0.25 μm⁻¹ 处，模型响应约为 0.3632。输入余弦灰度的振幅为 10 时，在 GT 映射之前约保留 3.63 个灰度级。相位转换时，带外逆增益保持 1。这两个设置分别用于预测和生成曝光图。

实现见 [LPModel._prepare](../python/lp.py#L85)、[Process.filter](../python/optics.py#L191) 与 [DirectWrite.forward](../python/torch_process.py#L32)。

### 2. GT 映射与预测高度

LP 之后得到的有效灰度受邻域影响。GT 拟合的输入是灰度，输出是深度，所以先在灰度域滤波，再逐像素计算深度。非线性 GT 和空间滤波通常不能交换顺序。

$$
d=\operatorname{GT}\!\left(\operatorname{clip}(D_{\rm eff},g_{\min},g_{\max})\right),
\qquad h=d_{\max}-d .
$$

第一次限幅约束可曝光的指令 D。这里第二次限幅保护的是 GT 有效拟合区间，两者位置不同。整合版解析模型还将负深度截到零。0920 的 [GT 模型](../python/test/result/GT.mat) 使用 logsoftplus，有效灰度为 0～255，最大深度约 3.033786 μm。灰度增大时深度增大，剩余高度降低。[查看实际系数](../python/test/result/README.md)

### 3. 高度、相位与衍射

各观测配置共享同一张高度图。第 j 个配置的相位、出射复场和屏上强度为

$$
\phi_j=\frac{2\pi(n_j-1)}{\lambda_j}h,\qquad
U_j=U_{{\rm in},j}\exp(i\phi_j),\qquad
I_j=\left|\mathcal P_j(U_j)\right|^2 .
$$

计算相位时，高度和波长统一用 μm。折射率留空时按材料色散计算，圆环例在 650 nm 下取 1.6208673。正入射平面波取单位复振幅。轴上点光源增加球面相位，d₁ 控制入射波曲率，d₂ 决定向屏传播的距离。

[传播代码](../python/optics.py#L96) 在光场四周补零，按采样条件选择角谱法 ASM 或瑞利–索末菲卷积 RSC，最后裁回原尺寸并计算强度。圆环例的传播方法为 RSC。所谓「同一张 DOE 的多波长优化」，就是用不同的相位因子、入射场和传播核观察同一个 h。

### 4. 默认损失与反向更新

每个目标图转灰度并缩放到设计网格。默认将目标均值调整至入射强度的 50%。令 K 为配置数，N 为每张图的像素总数，T 为处理后的目标强度。

$$
\mathcal L(D)=\frac{1}{K}\sum_{j=1}^{K}\frac{1}{N}
\sum_{p=1}^{N}\left(I_j(p)-T_j(p)\right)^2 .
$$

各面分别与自己的目标比较，再平均损失。把六张强度图先相加再和一张目标比较，会丢掉各波长和距离的独立约束。选择 RRMSD、区域能量或自定义公式时，只替换每面的标量损失。[公式和使用建议](optics.md#损失函数与能量)

- **本机 CPU** 使用 [objective](../python/optics.py#L215) 手算伴随梯度。先用共轭传播核反传光场误差，按各波长的相位系数累积高度梯度。再乘以 GT 的局部斜率并取负号，最后用同一 LP 频响滤波。负号来自高度等于最大深度减去深度。LP 滤波器是实数且径向对称，因此其伴随等于自身。
- **远程 PyTorch** 在 [gpu_worker.solve](../python/gpu_worker.py#L50) 中先计算一次高度，然后逐面反向传播，累加高度梯度。代码临时建立独立的高度张量以释放每个面的计算图，最后调用 `height.backward(leaf.grad)`，把合计梯度继续传回 GT、LP 和 D。
- **Adam 更新**使用浮点灰度的梯度，每步结束后执行 `D ← clip(D, 0, 255)`。直写模式默认学习率为 1 个灰度级，理想相位模式的默认学习率为 0.02 rad。GT、LP 和光路参数都保持固定。

## 训练结束后只量化一次

以下描述适用于固定波长。[开启波长扰动](optics.md#光源线宽与波长扰动)时，程序保留最后一步并对光谱平均光强复算。

[本机求解器](../python/optics.py#L257)和[远端求解器](../python/gpu_worker.py#L73)每一步只对浮点 D 做一次前向计算。同一次计算产生损失、梯度和按需采样的相位预览。若损失创下新低，就复制当前浮点 D。相同最低值保留先出现的设计。初始图也参与比较。

30 次 Adam 更新对应 31 次浮点前向计算，含第 0 步和第 30 步。第 30 步只计算损失，无需反传。结束后[本机导出](../python/simulation_ui.py#L203)对最佳浮点 D 取最近整数（恰好半级时取偶数），转为 8 位。保存 `optimized.bmp` 和复算高度、相位、各面光强使用同一个灰度数组。每个面的光强只复算一次。理想相位设计直接输出浮点相位。

| 文件或字段 | 含义 |
| --- | --- |
| `loss.csv`、`optimization.loss_history` | 每步浮点损失。直写 MSE 模式下顶层 `float_mse` 取代旧的 `rounded_mse` |
| `optimization.best_loss`、`best_step` | 最佳浮点损失和对应的步数 |
| `optimization.verified_loss` | 导出结果复算的各面平均损失 |
| `optimization.quantization_delta` | 直写模式下的复算损失减去最佳浮点损失。正数表示变差，负数表示改善 |

量化可能改变损失排序，不能保证导出的 BMP 是所有历史步骤取整后的最优图。远程训练用单精度，本机复算用本地精度，因此差值也可能包含数值精度差异。建议同时检查各面的 `mse` 与 `energy`。

### 用圆环例核对中间值

以从 0 开始的数组下标 `[128, 128]` 为例。前五列数值描述 DOE 平面，最后一列来自观测屏的相同下标。

| 设计 | BMP 灰度 | LP 后有效灰度 | GT 深度（μm） | 高度（μm） | 650 nm 相位（rad） | 屏上强度 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 初始 | 152 | 164.8496 | 1.8048 | 1.2289 | 7.3756 | 1.9801 |
| 第 30 步 | 151 | 178.1193 | 2.0115 | 1.0223 | 6.1355 | 0.1975 |

该点的指令灰度只下降了 1 级，有效灰度却上升了约 13.27 级，因为周围像素也在更新。屏上中心变暗来自**整个出射波前的干涉**，无法由单个像素独立解释。这里列出未缠绕相位，界面预览将其映射到 0～2π。

| 输出 | 预测高度 | DOE 相位 | 观测面光强 |
| --- | --- | --- | --- |
| 最终 8 位曝光 | ![高度](../python/test/result/optics/optimized/height_um.png) | ![相位](../python/test/result/optics/optimized/01_phase_rad.png) | ![光强](../python/test/result/optics/optimized/01_intensity.png) |

| 迭代步数 | 0 | 1 | 10 | 20 | 30 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 浮点 MSE | 0.346849 | 0.274988 | 0.064838 | 0.028485 | 0.011854 |

[初始数组](../python/test/result/optics/forward) · [最佳曝光与数组](../python/test/result/optics/optimized) · [全部 31 个浮点损失](../python/test/result/optics/optimized/loss.csv) · [参数和逐面复算值](../python/test/result/optics/optimized/simulation.json)

## 可直接运行的 PyTorch 示例

在仓库的 `python` 目录中运行，需安装 [源码依赖](../python/requirements.txt) 和 PyTorch。此例直接使用已保存的 256 × 256 目标，无需额外缩放。输出目录须为新目录。为方便和本机求解器对照，示例用 CPU 双精度。桌面版远端求解器用单精度。

```python
from pathlib import Path
import numpy as np
from PIL import Image
import torch
from optics import Plane
from torch_process import DirectWrite, Observation

data = Path("test/result")
out = Path("../outputs/ring-torch")
out.mkdir(parents=True, exist_ok=False)

def read_gray(path):
    with Image.open(path) as im:
        return torch.tensor(np.array(im.convert("L")), dtype=torch.float64)

D = torch.nn.Parameter(read_gray(data / "GT_LP.bmp"))
target = read_gray(data / "optics/ring.png")
target = target * (0.5 / target.mean())
process = DirectWrite(data / "GT.mat", data / "LP.mat", D.shape, pitch_um=0.5)
screen = Observation(process, Plane(650, 1))
adam = torch.optim.Adam([D], lr=1.0, eps=1e-12)

def mse(dose):
    height_um = process(dose)
    intensity = screen(height_um)
    return (intensity - target).square().mean()

best_loss = float("inf")
for step in range(31):
    adam.zero_grad(set_to_none=True)
    with torch.set_grad_enabled(step < 30):
        loss = mse(D)
    score = loss.item()
    if score < best_loss:
        best_loss, best_step, best = score, step, D.detach().clone()
    if step == 30:
        break
    loss.backward()
    adam.step()
    with torch.no_grad():
        D.clamp_(0, 255)

pixels = best.round().byte()
Image.fromarray(pixels.numpy()).save(out / "optimized.bmp")
verified = mse(pixels.to(D.dtype)).item()
print(best_step, best_loss, verified, verified - best_loss)
```

本例应在第 30 步得到浮点 MSE 0.01185422。量化后 MSE 为 0.01184546，下降约 0.074%。多面训练见 [Notebook](../python/test/optimize_gtlp.ipynb)。可用 [有限差分与伴随测试](../python/test/test_optics.py#L67)、[不同损失的梯度与最佳图测试](../python/test/test_loss.py#L53) 和 [SSH 回传测试](../python/test/test_ssh.py#L118) 核对实现。

## 实验验证要看什么

模型按各向同性 MTF、固定 GT、单位振幅照明和标量衍射预测。超出 LP 有效带宽的响应、材料变化和设备漂移都可能造成偏差。验证时可同批加工初始 BMP 和最佳 BMP，先比较同一坐标的实测高度与 `height_um.npy`，再在相同照明、曝光和观测距离下比较目标光强。PNG 预览各自拉伸，不能直接用来比较能量。
