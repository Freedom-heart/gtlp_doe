"""Reproduce the same 0920 exposure under each loss and compare verified metrics."""
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from losses import Loss,PRESETS
from simulation_ui import simulate,planes_for

DATA = Path(__file__).with_name("result")


def compare(output):
    output.mkdir(parents=True,exist_ok=False)
    planes = planes_for("650 520 450","1 2",None,"100",True)
    targets = sorted((DATA/"point").glob("*.png"))
    with (output/"metrics.csv").open("w",newline="",encoding="utf-8-sig") as fp:
        table = csv.writer(fp)
        keys = ["mse","rrmsd","energy","total"]
        table.writerow(["mode","expression","step","first_loss","final_float_loss","verified_loss","quantization_delta",*keys])
        with TemporaryDirectory() as tmp:
            for i,mode in enumerate(PRESETS):
                loss = Loss(mode)
                root,_,summary = simulate(DATA/"GT_LP.bmp",DATA/"GT.mat",DATA/"LP.mat",
                    Path(tmp)/str(i),planes,.5,targets=targets,steps=30,rate=1.,criterion=loss)
                meta = json.loads((root/"simulation.json").read_text(encoding="utf8"))
                opt = meta["optimization"]
                values = [sum(p[key] for p in meta["planes"])/len(planes) for key in keys]
                table.writerow([mode,loss.expression,opt["export_step"],opt["loss_history"][0],
                                opt["final_loss"],opt["verified_loss"],opt["quantization_delta"],*values])
                (output/f"loss_{i+1}.csv").write_bytes((root/"loss.csv").read_bytes())
                print(summary,flush=True)


if __name__=="__main__":
    compare(Path(sys.argv[1]) if len(sys.argv)>1 else DATA.parents[2]/"outputs/loss")
