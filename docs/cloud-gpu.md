# GTLP Studio 云端 GPU 使用说明

**[新版操作说明 · 按高度限制 Dose 与 SSH 自动查找 Python](dose-bounds.md)**

[下载 Windows x64 单文件](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/software-gpu/windows/GTLP-Studio.exe) · [校验值](../windows/SHA256SUMS) · [下载练习数据](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/software-gpu/examples/quick-start.zip) · [返回首页](../README.md)

**先用一张圆环目标和 10 步优化验证连接。** Windows 负责输入、预览、最终复算和保存。SSH 服务器负责对设计变量求梯度并迭代更新。桌面端不用安装 Python 或 CUDA，远端不用安装桌面软件。不勾选 SSH 时使用本机 CPU。

## 一、准备服务器

选择允许 SSH 密码登录的 Linux GPU 实例。优先使用预装 CUDA 版 PyTorch 的镜像。服务器需要 Python 3.10 或更新版本、NumPy、SciPy、PyTorch 和可写的临时目录。在云平台终端激活目标环境后执行以下命令。

```bash
nvidia-smi
python -c "import sys, torch; print(sys.executable, torch.__version__); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0))"
python -c "import numpy, scipy; print(numpy.__version__, scipy.__version__)"
```

第二行应输出解释器路径、PyTorch 版本、`True` 和 GPU 型号。复制解释器的完整路径。若已有可用的 PyTorch，只有 SciPy 缺失，可使用下面的命令在新目录创建独立环境。请从能识别 GPU 的 Python 环境执行。

```bash
python -m venv --system-site-packages "$HOME/gtlp-gpu"
"$HOME/gtlp-gpu/bin/python" -m pip install scipy
"$HOME/gtlp-gpu/bin/python" -c "import sys, numpy, scipy, torch; print(sys.executable, torch.cuda.get_device_name(0))"
```

如果最后一行显示 `/root/gtlp-gpu/bin/python`，就在软件中填写这个绝对路径。不同镜像、用户和实例可能有不同路径。不要填 `~`、`$HOME`、环境激活命令或 Windows 路径。

## 二、准备一次小规模优化

解压练习数据，打开 `GTLP-Studio.exe`，进入「加工与光场」。选择一个新建空目录作为输出位置。以下两种模式任选一种。

| 参数 | 理想相位设计 | 实测 GT / LP 直写 |
| --- | --- | --- |
| 输入 | 网格边长 256，不需要标定文件 | 选择练习包 `04-optics` 下的 `GT_LP.bmp`、`GT.mat`、`LP.mat`，勾选「优化曝光 BMP」 |
| pitch | 1 μm | 0.5 μm |
| 光学设置 | 平面波、650 nm、距离 1 mm | 平面波、650 nm、距离 1 mm |
| 目标 | `04-optics/ring.png` | 同左 |
| 损失与迭代 | MSE、目标均值 50%、10 步、学习率 0.02 | MSE、目标均值 50%、10 步、学习率 1 |
| 预览间隔 | 2 步 | 2 步 |

先将 L 和折射率留空，关闭波长扰动。没有练习包也可下载 [BMP](../python/test/result/GT_LP.bmp)、[GT](../python/test/result/GT.mat)、[LP](../python/test/result/LP.mat) 和[圆环图](../python/test/result/optics/ring.png)。多波长、多距离和球面波设置见[光场操作](optics.md)。每个观测面需要一张目标图，添加顺序应和界面列出的观测面一致。

## 三、连接与运行

1. 在「计算设备」勾选「通过 SSH 使用 Linux 云服务器优化」。粘贴平台提供的指令，例如 `ssh -p 2222 user@gpu.example.com`，点击「解析到下方」。示例主机不能用于实际登录。先解析，再填密码。
2. 点击「获取并核对」，与可信控制台或管理员提供的 SHA256 主机公钥指纹比对，一致后确认。输入 SSH 密码，密码只在本次会话使用。不要把密码放进指令、截图或问题报告。
3. Python 可保留 `python3` 自动查找，或填第一节确认的路径，设备填 `cuda:0`。选「自动选择」时，AutoDL 使用标准 SSH exec，Paratera 域名使用交互终端和 SFTP。后者需要同一 SSH 会话支持两种通道，且终端和 SFTP 能访问同一可写工作目录。
4. 点击「登录并测试计算」。软件运行 FFT 反传和 64 × 64 双平面波长扰动优化，验证第 0、2、3 步预览，回传相位并复算损失。看到测试通过及预期显卡型号后，再点击「开始优化」。指定 CUDA 不可用时会报错。
5. 在「迭代监视」查看损失和 650 nm 相位。拖动滑块可以回看缩略图，勾选「跟随最新」恢复自动更新。保持本机、网络和云实例在线，直到输出目录写入完成。断线不支持续跑。

只有优化任务使用 SSH。单纯正向模拟、验证 Dose、8 位量化和最终光场复算仍在桌面运行。大网格需预留本机内存和磁盘空间。优化会把工作脚本、初值、处理后的目标数组和必要的模型参数发送给服务器，请使用可信实例。

## 输出文件

**所有优化都采用最后一次更新后的设计。** 设置 N 步时记录第 0 到第 N 步共 N+1 个损失，第 N 步只评估。即使中间一步损失更低，也不会回退。预览是缩略图，不会把每次迭代保存为完整设计文件。

| 文件 | 如何使用 |
| --- | --- |
| `phase_650nm.npy` | 理想模式的末步基准相位，单位 rad，参考波长 650 nm |
| `optimized.bmp` | 直写模式的末步浮点灰度取整一次得到的 8 位曝光图 |
| `height_um.npy`、`01_phase_rad.npy`、`01_intensity.npy` | 高度、第一观测面相位和强度。后续观测面按编号排列 |
| `loss.csv` | 各步训练损失。开启扰动时额外记录各面抽样波长 |
| `simulation.json` | 在 `optimization` 中核对 `selection="last"`、`export_step`、`final_loss` 和 `verified_loss` |

`final_loss` 是末步训练损失，包含开启的平滑项。`verified_loss` 是按输出设计复算的纯光学损失，双光斑预设记录九个预览条件的 `preview_loss`。8 位量化、网格、浮点精度和光谱加权都可能带来差异。固定波长直写、同网格且平滑关闭时，`quantization_delta` 记录复算值减去末步训练值。读取旧报告的脚本应将 `best_step`、`best_loss` 改为 `export_step`、`final_loss`。参见[初始化、多尺度与平滑](multiscale.md)。

## 常见问题

| 现象 | 处理方法 |
| --- | --- |
| 在网页终端能用 Python，软件却找不到 | SSH 非交互会话可能不加载环境。填 `sys.executable` 输出的绝对路径 |
| 登录失败或仅部分认证 | 核对实例状态、端口和完整用户名。只在平台明确要求时输入后续口令，详见[认证说明](running.md#ssh-后续认证与故障定位) |
| CUDA 不可用或设备编号错误 | 核对第一节的输出及当前进程可见的 GPU。单卡通常填 `cuda:0` |
| 显存不足 | 缩小网格或减少观测面，待小规模任务完成再逐步扩大 |
| 没有 GPU 进度 | 检查是否选了理想相位设计或勾选了优化曝光。完成迭代后还要等待本机复算 |

## 验证范围

在 Linux、Tesla V100S 32 GB 和 PyTorch 2.5.1+cu124 上，SSH、网关模拟、光学、线宽和末步导出共 25 项测试通过。另经实际 AutoDL SSH 通道传输两组任务，收到预览和最终数组，将返回值送回云端独立复算。下表是通信验证数据，与上方单波长练习的参数不同。

| 任务 | 初始 MSE | 末步 MSE | 返回数组复算 MSE |
| --- | ---: | ---: | ---: |
| 64 × 64，双平面波长扰动，3 步 | 0.227259 | 0.21692227 | 0.21692229 |
| 256 × 256，实测 GT/LP 三波长，10 步 | 0.296577 | 0.07463167 | 0.07463165 |

复算分别采用末步抽样波长和量化前的浮点灰度。另一次测试刻意让损失从 0.444654 上升到 0.859665，回传结果对应 0.859665。Windows 单文件已打包并提供校验值，未在 Windows 上启动界面做交互验收。Paratera 传输方式经过模拟测试，尚未在该平台完成实机验收。
