# 按高度限制 Dose

在「加工与光场」选「实测 GT / LP 直写」，勾选「优化曝光 BMP」。在「目标与损失 → 优化策略」勾选「按高度限 Dose（直写）」，输入最低和最高高度（µm）。默认关闭，预填 1 和 3。

程序用 GT 正向曲线枚举 0–255 的整数灰度，选出对应高度落在区间内的最小及最大灰度。对 1227 标定的 1–3 µm，得到 75–176。初值和每次 Adam 更新后直接限制在该区间，区间内仍按浮点值训练。LP 继续参与光学正向计算和梯度计算，不再进行额外的逐步高度投影。

末步仅取整一次，按最终 8 位曝光图做 GT/LP 复算。LP 可能引起局部越界，因此灰度限制不保证最终高度一定合格。即使越界仍保存原始末步 BMP 并弹窗提示，不对它做额外修正。加工前请核对提示及 simulation.json 的 optimization 字段。

| 字段 | 含义 |
| --- | --- |
| height_bounds_um / dose_bounds | 设定高度范围及由 GT 得出的整数灰度范围 |
| actual_height_um / height_passed | 最终预测范围及是否全部落在区间内 |
| outside_pixels / outside_fraction | 越界像素数及比例（0 到 1） |
| below_um / above_um | 超出下限、上限的最大幅度，单位 µm |

## SSH 环境选择

默认 Python 填 `python3` 即启用自动查找。优先查找用户主目录的 gtlp-gpu 虚拟环境，再检查 PATH 的 python3、常用 Conda 目录和 python。候选环境需要能找到 torch、numpy、scipy。CUDA 不可用时会报错。手动指定绝对路径会固定使用该解释器。登录测试与正式优化均使用此逻辑。
