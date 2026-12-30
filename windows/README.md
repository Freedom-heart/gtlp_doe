# GTLP Studio · Windows x64

**[一键载入三波长示例与参数手册](../docs/multiscale.md)**　EXE 内置赵钱孙三张目标和 1227 模型。进入「加工与光场」后点击「载入赵钱孙示例」，指定空输出目录并配置计算设备即可。自定义直写初值之外的优化无需准备初始曝光图。

[旋转双光斑预设、五种光路与每步抽样设置](../docs/psf.md)

[下载免安装 EXE](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/software-gpu/windows/GTLP-Studio.exe) · [下载体验数据](https://github.com/Freedom-heart/gtlp_doe/raw/refs/heads/software-gpu/examples/quick-start.zip) · [功能说明、操作流程和示例](../README.md)

[使用远程 GPU 进行优化](../docs/cloud-gpu.md) · [本机操作流程](../docs/running.md)

双击 `GTLP-Studio.exe`。单文件包含 Python、Tk、计算依赖和 0920 复核配置，启动时会临时解包。真实 CSV、原始标定图片与案例脚本独立保存在仓库内。建议在 64 位 Windows 10 或 11 使用。

文件未签名。下载后可以在 PowerShell 运行以下命令，将结果与 [SHA256SUMS](SHA256SUMS) 中的值核对。

```powershell
Get-FileHash .\GTLP-Studio.exe -Algorithm SHA256
```

[构建脚本](../python/build.py) · [依赖版本](../python/requirements-build.txt) · [第三方许可](THIRD-PARTY-NOTICES.txt)
