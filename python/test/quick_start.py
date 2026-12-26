"""Create a small, standalone set of desktop inputs and reference files."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
GUIDE = """GTLP Studio 快速体验

解压后使用 GTLP-Studio.exe 打开相应文件。四个示例相互独立，输出请另选目录。

01-pattern  标定图案
载入 0.5um 或 1um 下的 pattern.json，点击生成并保存图案。
0.5um-2um 是新设计，曝光像素 0.5 μm、最短周期 2 μm。
两份旧预设可与同目录内原版 BMP 核对，原图分别为 9117 × 240 和 4565 × 122 像素。

02-calibration  测量标定
用 2 μm 预设或本目录内的 pattern.json，选择 gt.csv 和 lp.csv，步长留空。
这组为模拟测量，预计 GT 最大深度 2 μm，LP 采用 9 段。点击“自动取样并复核模型”。
复核页可点击曲线放大，点击段号查看单段反算灰度。依次确认 GT 和 LP 模型后保存 MAT、点表和复核图。
需要重选位置时点“返回调整取样”，再选手动标定 GT 或 LP。

03-conversion  相位转换
此例使用另一批 0.5 μm 实测标定，请选择本目录的 GT_0920.mat 和 LP_0920.mat。
打开 phase.npy 模拟相位，波长 650 nm，折射率 1.62，偏移 0，增益自适应。
预计生成 256 × 256 的 8 位灰度 BMP，自动上限 3.5 倍，可与 GT_LP.bmp 核对。

04-optics  加工与光场
选择本文件夹内 GT_LP.bmp、GT.mat、LP.mat，pitch 填 0.5 μm，L 留空，波长 650 nm，距离 1 mm，折射率留空。
直接运行可预测高度、相位和光强。另选空目录，勾选优化，追加 ring.png 作为目标，迭代 30 次，学习率 1。
输出 optimized.bmp，量化光强 MSE 预计从 0.34685 降至 0.01185。参考结果见 forward 和 optimized 子目录。
此例使用 0920 实测标定和合成目标，未做实物光场验证。

0920 实测复核
test/result 包含 0.5 μm 实测曲线、点表、标定文件和软件截图。
第 1 段信号弱，红叉表示未采用。查看 GT_compare.png 和 LP_compare.png 了解推荐依据。
本版默认 GT 同曲线反求，LP 为 poly5。用这里的 GT.mat 和 LP.mat 转换 03-conversion 的 phase.npy，预计自动上限 3.5 倍。
"""

if __name__ == "__main__":
    with ZipFile(EXAMPLES/"quick-start.zip", "w", ZIP_DEFLATED) as out:
        out.writestr("README.txt", GUIDE.replace("\n","\r\n").encode("utf-8-sig"))
        for name in ("0.5um","1um"):
            base = EXAMPLES/"patterns"/name
            for f in (base/"pattern.json", next(base.glob("26*.bmp"))):
                out.write(f, f"01-pattern/{name}/{f.name}")
        for f in sorted((EXAMPLES/"patterns/0.5um-2um").iterdir()):
            out.write(f,"01-pattern/0.5um-2um/"+f.name)
        base = EXAMPLES/"patterns/2um"
        for f in (base/"pattern.json", base/"measurements/gt.csv", base/"measurements/lp.csv"):
            out.write(f, "02-calibration/"+f.name)
        for name in ("GT_0920.mat","LP_0920.mat","phase.npy","GT_LP.bmp"):
            out.write(EXAMPLES/"0920/results"/name, "03-conversion/"+name)
        for item in sorted(Path(__file__).with_name("result").iterdir()):
            if item.suffix in (".mat",".png",".bmp",".csv"):
                out.write(item, "test/result/"+item.name)
        data = Path(__file__).with_name("result")
        for name in ("GT.mat","LP.mat","GT_LP.bmp"):
            out.write(data/name,"04-optics/"+name)
        for f in sorted((data/"optics").rglob("*")):
            if f.is_file():
                out.write(f,"04-optics/"+f.relative_to(data/"optics").as_posix())
