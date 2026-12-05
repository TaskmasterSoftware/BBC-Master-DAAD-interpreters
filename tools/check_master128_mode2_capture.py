"""Capture production-game split frames using the optional patched BeebEm."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from tools.build_master128_mode2_package import png
from tools.check_beebem_split_capture import check_capture
from tools.master128_production_split_probe import read_labels

ROOT = Path(__file__).resolve().parents[1]


def capture(emulator, directory, runs=2):
    results = []
    for language in ("english", "spanish"):
        folder = directory / language
        labels = read_labels(folder / "runner.lbl")
        home = directory / "beebem-home"
        home.mkdir(exist_ok=True)
        for launch in range(1, runs + 1):
            prefix = directory / f"frames-{language}-{launch}"
            env = dict(os.environ)
            env.update({
                "HOME": str(home.resolve()), "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy",
                "SPLIT_IMAGE": str((folder / "DAADRUN").resolve()), "SPLIT_LOAD": "0e00",
                "SPLIT_RUNTIME": str((folder / "DAADRUN").resolve()),
                "SPLIT_ASSETS": str(folder.resolve()),
                "SPLIT_REFERENCE": str((folder / "expected-upper.bin").resolve()),
                "SPLIT_SCROLL": f"{labels['condact_xmes']:04x}",
                "SPLIT_IDLE": f"{labels['condact_pause']:04x}",
                "SPLIT_CLEANUP": f"{labels['raster_restore_split_irq']:04x}",
                "SPLIT_CAPTURE": str(prefix.with_suffix(".ppm").resolve()),
                "SPLIT_SNAPSHOT": "12000000" if launch % 2 == 0 else "18000000",
            })
            with prefix.with_suffix(".log").open("w") as log:
                subprocess.run([str(emulator.resolve()), "-Model", "3"], env=env,
                               stdout=log, stderr=subprocess.STDOUT, timeout=60, check=True)
            text = prefix.with_suffix(".log").read_text()
            count = check_capture(text, production=True)
            phases = {name: int(value) for name, value in
                      re.findall(r"PHASE (SCROLL|IDLE|CLEANUP) (\d+)", text)}
            duration = phases["CLEANUP"] - phases["IDLE"]
            if not 10_000_000 <= duration <= 10_500_000:
                raise ValueError(f"MOS clock did not keep 510 centiseconds: {duration} cycles")
            header, payload = prefix.with_suffix(".ppm").read_bytes().split(b"\n255\n", 1)
            width, height = map(int, header.splitlines()[1].split())
            physical = ((int(payload[i] != 0) | (int(payload[i + 1] != 0) << 1)
                         | (int(payload[i + 2] != 0) << 2)) for i in range(0, len(payload), 3))
            prefix.with_suffix(".png").write_bytes(png(width, height, physical))
            results.append({"language": language, "launch": launch, "clean_frames": count,
                            "phases": phases, "pause_cycles": duration})
            print(f"PASS {language} launch {launch}: {count} clean frames; MOS pause {duration} cycles")
    (directory / "rendered-results.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emulator", type=Path, required=True)
    parser.add_argument("--directory", type=Path, default=ROOT / "generated-artifacts/mode2-test")
    parser.add_argument("--runs", type=int, choices=range(1, 11), default=2)
    args = parser.parse_args()
    capture(args.emulator, args.directory, args.runs)
