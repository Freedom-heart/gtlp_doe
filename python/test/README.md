# 案例与测试

以下命令从仓库根目录运行。源码依赖安装方式见[主说明](../../README.md)。使用 Windows 免安装版时，只需解压 [quick-start.zip](../../examples/quick-start.zip)，跟随其中的 README.txt 操作。

| 任务 | 命令或脚本 |
| --- | --- |
| 从原始 CSV 生成[复核图、采样数据和标定表](result/) | `python python/test/reproduce_0920.py`，核验后更新 `python/test/result/` 中的计算结果 |
| 单元测试和桌面测试 | `python -B -m unittest discover -s python/test -v`，无图形显示时会跳过 Tk 测试 |
| 模拟测量和 0920 已有标定表示例 | `python python/test/run_examples.py` 或双击 `demo.bat` |
| 从 0920 原始测量重新标定 | `python python/test/run_examples.py --raw` 或双击 `rebuild_0920.bat` |
| 只还原并验证原始 GT、LP CSV | `python python/test/restore_gt.py` |
| 独立核对九段周期和频率 | `python python/test/audit_0920.py` |
| 根据已有图案模拟仪器导出 | `python python/test/demo.py outputs/new-case --config examples/patterns/2um/pattern.json` |
| 重新生成快速体验数据包 | `python python/test/quick_start.py` |

批处理脚本使用 `python/install.bat` 创建的环境。其他示例输出写入 `outputs/`，还原的 GT 保存在 `examples/0920/measurements/`。模拟测量仅用于检查程序。
