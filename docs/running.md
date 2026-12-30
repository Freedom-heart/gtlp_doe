# 安装、运行与远程计算

[新版入门 · 七种初始化、多尺度、平滑与赵钱孙示例](multiscale.md)

[返回首页](../README.md) · [标定与转换](calibration.md) · [直写优化原理](optimization.md) · [光场操作](optics.md) · [运行与部署](running.md)

[云端 GPU 快速开始与实测记录](cloud-gpu.md)

## Windows 免安装版

[下载 Windows x64 单文件 EXE](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/software-gpu/windows/GTLP-Studio.exe) · [快速体验数据](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/software-gpu/examples/quick-start.zip) · [完整分支 ZIP](https://github.com/Freedom-heart/gtlp_doe/archive/refs/heads/software-gpu.zip)

将 [Windows x64 EXE](../windows/README.md) 放在本地可写目录，直接双击。首次启动需要解包运行库，请稍等。文件未做数字签名，可从 [windows](../windows) 核对 SHA-256。点击左侧栏切换工具，各页独立选择输入文件，防止混用不同批次。长任务可在后台运行，进度与结果会显示在相关页面。

1. **标定图案**　选 0.5、1 或 2 μm，也可修改曝光像素和最短周期。载入配置后要改参数，先点线宽重新设置。核对预览下的实际像素尺寸，选择一个新文件夹，点「生成并保存图案」。预览对两个区域分开缩放，加工请使用保存的 BMP。
2. **测量标定**　选实际线宽或载入加工用的 `pattern.json`。选择两份 CSV 和新文件夹，点「自动取样并复核模型」。GT 自动模式按仪器格式去首列后转置，默认用首列位置间距核对转置后的表头步长，也可填 Δx 和 Δy。LP 默认使用位置、高度两列。反向扫描时勾选「LP 从长周期端扫描」。检查每段 R² 及采用状态。
3. **相位转换**　先选 GT，再选配套 LP，最后选相位 NPY。默认相位单位为弧度，输出到相位旁的 `文件名_dose.bmp`，可另选位置。核对波长、折射率、偏移和曝光像素，点「生成 BMP」。检查增益、深度越界和灰度截断提示。也可读取 NPZ、MAT、灰度图片、高度或深度，注意切换输入类型。灰度相位 0～255 对应 0～2π。
4. **加工与光场**　预测时选择 BMP、GT、LP。设计新曝光图时勾选「优化曝光 BMP」，选择 GT、LP，填写设计 N、pitch、波长和距离，选新目录并追加目标强度图。也可以直接点击「载入赵钱孙示例」。

遇到纯高度矩阵、单列 LP 或需要修正取样位置时，使用「手动标定 GT」或「手动标定 LP」。纯矩阵取消「仪器格式」，单列 LP 需在手动窗口填写测量 Δx。旧数据缺少图案配置时，可勾选「手动标定不关联图案」。保存 GT 后，手动 LP 窗口会要求选择同批 GT。若重新标定了 GT，需用更新后的 GT 重算 LP。

## 用快速体验包试运行

解压 [quick-start.zip](../examples/quick-start.zip)。`test/result` 内可直接翻阅 0920 实测复核图和点表。五个练习文件夹可单独使用，保存时请新建目录，避免覆盖参考结果。

- `01-pattern` 含两张原图及配套配置，还有 `0.5um-2um` 的新图案。
- `02-calibration` 含 2 μm 图案的模拟测量。选 2 μm 和其中两份 CSV，步长留空，预期得到 9 个有效 LP 段。
- `03-conversion` 含 0920 实测标定表、模拟相位和参考曝光图。直接使用本目录内两份 MAT 和 `phase.npy`，默认参数对应 3.5 倍上限。此组使用 0.5 μm 工艺，请勿混入上一组 2 μm 的标定表。
- `04-optics` 选择其中的 BMP 和两份 MAT，pitch 0.5 μm，波长 650 nm，距离 1 mm，折射率留空。可选 `ring.png` 做优化。
- `05-point` 选择理想设计，先点三色点源示例，再改为 N = 128，pitch = 1 μm，清空 L，d₂ 填 `1 2`，勾选「全部组合」。按编号追加六张目标图，100 步，学习率 0.02。

## 运行源码和重新打包

下载完整分支 ZIP 并解压。Windows 安装 64 位 Python 3.11 或 3.12，包含 PATH 和 Tcl/Tk。进入 [python](../python) 目录，首次双击 `install.bat` 安装依赖，之后双击 `run.bat`。要重建 EXE，在 Windows x64 上从仓库根目录使用独立的 Python 3.12 环境运行以下命令。输出会更新 `windows/GTLP-Studio.exe`。

```powershell
py -3.12 -m venv outputs/build-env
.\outputs\build-env\Scripts\python.exe -m pip install -r python/requirements-build.txt
.\outputs\build-env\Scripts\python.exe python/build.py
```

## 用命令行生成图案并标定

在仓库根目录执行。Linux 图形界面需要 Tk。Windows 安装后可用 `python\.venv\Scripts\activate.bat` 激活环境。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r python/requirements.txt
python python/app.py
```

以下示例使用新的输出目录，所有命令都在仓库根目录运行。calibrate.py 会弹出两个确认窗口，需要图形环境。第 2 行模拟仪器导出，实际加工时换成真实 CSV。命令行默认读取首列为位置且需转置的 GT 仪器文件，LP 为位置、高度两列。

```bash
python python/patterns.py outputs/job/patterns --line-um 2
python python/test/demo.py outputs/job/data --config outputs/job/patterns/pattern.json
python python/calibrate.py outputs/job/patterns/pattern.json outputs/job/data/gt.csv outputs/job/data/lp.csv outputs/job/models
python python/converter.py --gt outputs/job/models/GT.mat --lp outputs/job/models/LP.mat --input examples/simulated/phase.npy --type phase --output outputs/job/dose.bmp --predict
```

可按需选择下列命令。重现实测数据会读取大文件，`reproduce_0920.py` 会更新仓库中的示例结果。

```bash
python python/patterns.py outputs/custom --shortest-um 1.5 --pixel-um 0.25
python python/patterns.py outputs/half2 --line-um 0.5 --shortest-um 2
python python/patterns.py outputs/custom-list --pixel-um 0.5 --periods 2 3 5 8 20
python python/test/optics_demo.py outputs/optics
python python/test/point_demo.py outputs/point
python python/test/loss_demo.py outputs/loss
python python/test/reproduce_0920.py
python python/test/audit_0920.py
python python/test/run_examples.py --raw
python -B -m unittest discover -s python/test -v
```

## SSH 云端 GPU

![远程 GPU 连接设置](../examples/screenshots/ssh.png)

1. **准备 Linux 实例。** 需要可以用密码登录并执行命令的 SSH 服务、可写的临时目录、Python 3.10 或更新版本、NumPy、SciPy 和带 CUDA 支持的 PyTorch。服务器需要能直接看到分配的 GPU。需要另行排队申请计算节点的平台，请先配置好可直连的计算环境。桌面端不会安装远端依赖。
2. **选择远端优化。** 在理想设计模式，或勾选「优化曝光 BMP」后，进入「计算设备」，勾选「通过 SSH 使用 Linux 云服务器优化」。可分别填主机、端口和用户名，也可以粘贴 `ssh -p 2222 user@node@gpu.example.com`，点击「解析到下方」。程序按最后一个 @ 分隔主机，保留用户名中的 @。支持 `ssh user@host -p 2222` 和 `ssh -l user -p 2222 host`。仅解析连接字段，不执行粘贴的命令。不要把密码放进指令。
3. **核对主机身份。** 点击「获取并核对」，与云平台控制台或管理员独立提供的 SHA256 主机公钥指纹比对，匹配再确认。换地址或端口要重新核对。登录前软件再次校验密钥，指纹不符时不会发送密码。
4. **测试计算。** 在密码框输入密码。Python 可填 `python3` 或服务器上环境的绝对路径，例如 `/opt/conda/bin/python`。设备默认 `cuda:0`，这是当前进程可见的第一个 GPU。选择「自动选择」时，Paratera 域名使用终端与 SFTP，其他地址使用标准 SSH exec。点击「登录并测试计算」。软件先检查 FFT 和反向传播，再用 64×64 合成目标和双平面运行 3 步 630 nm、FWHM 20 nm 优化。检查第 0、2、3 步预览，并用返回的最终相位及最后一步抽样波长复算损失。只有全部成功才会显示通过。CUDA 不可用会报错。填 `cpu` 可明确选择远端 CPU。
5. **开始优化。** 优化时通过一个 SSH 会话发送工作脚本、网格、初值和处理后的目标图数组。实测模式还发送 GT 参数和 LP 响应数组。原始 CSV、MAT、目标路径和密码不写进任务包。远端使用临时目录，桌面接收进度和最后一步浮点结果（每像素 4 字节）。直写模式在本机量化一次，复算最终 BMP 的各面光强和损失并保存。只有优化环节使用远端设备。保持窗口和网络连接，断线不支持续跑。停止后远端会在后续检查点检测断开。

**可选的命令行验收**　在源码环境中从仓库根目录运行 [check_gpu.py](../python/test/check_gpu.py)。它会提示核对主机指纹并隐藏输入密码，先做 FFT 和反向传播，再用 0920 实测标定、三组波长与传播距离、256 × 256 合成目标运行 3 次更新。回传后本机复算，核对初值和末步的两端损失。读取指纹、自检和实测任务分别建立 SSH 连接，脚本不保存密码。

```bash
python python/test/check_gpu.py "ssh -p 2222 user@node@gpu.example.com" --python /opt/conda/bin/python --device cuda:0
```

### SSH 后续认证与故障定位

看到 `Authenticated using "password" with partial success` 表示服务端还没有授予完整会话。后续的 `password,publickey` 列出当前可以继续的认证方法，不能据此推断平台要求什么凭据。也不能据此确认实例密码正确。

如果服务器在首次部分成功后仍列出 `password`，软件会弹出一次遮掩输入的窗口，显示连接地址、用户名和可继续的方式。只有平台明确要求第二阶段口令时才输入。若只拿到一份密码，取消弹窗，先向平台核实是否需要单独的网关口令或实例凭据。不会自动重发原密码。第二阶段仍未成功时停止。登录测试和正式优化分别建立连接，需要分别完成认证。后续口令不保存到配置或任务包。修改主机、端口或用户名会清空密码。

| 现象 | 建议检查 |
| --- | --- |
| 拒绝连接 | 还没进入 SSH 认证。检查实例运行状态、最新地址、端口及来源 IP 规则。 |
| 主机指纹不匹配 | 停止并通过可信渠道重新核实主机身份。 |
| 初次认证失败 | 检查完整用户名（包括平台提供的 @ 和实例名）、密码和登录策略。 |
| 连续两次 partial success | 停止反复尝试，向平台询问两阶段认证的具体要求，核实能否通过普通 SSH 执行非交互命令。 |
| 后续只支持 publickey | 本版本没有私钥选择功能。请确认平台是否提供密码登录。 |
| 已登录、远端计算中断 | 检查非交互 SSH 的 Python 路径、PyTorch、NumPy、SciPy、可用设备及显存。 |

终端模式要求同一个 SSH 会话支持 PTY 和 SFTP。优化数据通过 SFTP 传输，损失和预览通过终端回传。远端登录目录必须可写，且与 SFTP 看到的路径一致。返回的浮点阵列会核对大小和 SHA-256。若实例不支持 SFTP 但允许非交互命令，可手动改用「标准 SSH exec」。如果认证失败，更换传输通道不能解决登录问题。软件不自动重复提交任务，不支持仅网页终端、仅 SFTP、单独跳板机或任意多轮交互认证。分享日志时请隐藏账号、口令、密钥等敏感信息。

所有模式只导出最后一步。启用波长扰动时，按光谱加权复算。实测 GT/LP 模式回传浮点灰度后再量化为 optimized.bmp，理想模式保存 phase_650nm.npy。请用 simulation.json 的 verified_loss 和各面光强核对最终输出。
