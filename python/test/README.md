# 案例与测试

以下命令从仓库根目录运行。源码依赖安装方式见[主说明](../../README.md)。使用 Windows 免安装版时，只需解压 [quick-start.zip](../../examples/quick-start.zip)，跟随其中的 README.txt 操作。

| 任务 | 命令或脚本 |
| --- | --- |
| 从 data2.0 原始数据复现 [1227 标定](../../examples/1227/README.md) | `python python/test/calibrate_1227.py outputs/calibration_1227` |
| 核对两张百家姓 BMP 和九个观测结果 | `python python/test/surnames_1227.py --check` |
| 重跑 1227 两组百家姓优化 | `python python/test/surnames_1227.py outputs/surnames_1227` |
| 从原始 CSV 生成[复核图、采样数据和标定表](result/) | `python python/test/reproduce_0920.py`，核验后更新 `python/test/result/` 中的计算结果 |
| 单元测试和桌面测试 | `python -B -m unittest discover -s python/test -v`，无图形显示时会跳过 Tk 测试 |
| 模拟测量和 0920 已有标定表示例 | `python python/test/run_examples.py` 或双击 `demo.bat` |
| 从 0920 原始测量重新标定 | `python python/test/run_examples.py --raw` 或双击 `rebuild_0920.bat` |
| 只还原并验证原始 GT、LP CSV | `python python/test/restore_gt.py` |
| 独立核对九段周期和频率 | `python python/test/audit_0920.py` |
| 根据已有图案模拟仪器导出 | `python python/test/demo.py outputs/new-case --config examples/patterns/2um/pattern.json` |
| 重新生成快速体验数据包 | `python python/test/quick_start.py` |

批处理脚本使用 `python/install.bat` 创建的环境。其他示例输出写入 `outputs/`，还原的 GT 保存在 `examples/0920/measurements/`。模拟测量仅用于检查程序。

## 光场优化案例

从仓库根目录运行，使用新的输出目录。圆环和三色脚本使用随仓库提供的数据，运行这些脚本无需登录服务器。运行 Notebook 与自动微分对照测试还需安装 PyTorch。

| 要验证的功能 | 复现命令 | 关键结果 |
| --- | --- | --- |
| 用 0920 标定把光强目标反传到曝光灰度 | `python python/test/optics_demo.py outputs/optics` | [初始图及最终 BMP](result/optics)，30 步 MSE 从 0.34685 降至 0.01185 |
| 多波长、双平面共用一张理想相位图 | `python python/test/point_demo.py outputs/point` | [6 张目标与相位结果](result/point)，100 步平均 MSE 约 0.59104 |
| 同一 8 位输入用四种不同损失训练 | `python python/test/loss_demo.py outputs/loss` | [metrics.csv](result/loss/metrics.csv) 的各面平均值及 [4 组浮点损失记录](result/loss) |
| 多波长、多平面、配对与全部组合 | `python python/test/planes_demo.py outputs/planes` | [四组浮点与量化对照](result/planes.csv) |
| 检查训练梯度与导出量化 | `python -m unittest discover -s python/test -p "test_loss.py" -v` | [有限差分、自动微分与输出复算测试](test_loss.py) |

[实现推导与可运行的 PyTorch 循环](../../docs/optimization.md) · [多面训练 Notebook](optimize_gtlp.ipynb) · [远程 GPU 验收](../../docs/running.md#ssh-云端-gpu)
