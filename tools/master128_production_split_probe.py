"""Build an emulator-only caller of the real production split IRQ."""

import argparse
import os
from pathlib import Path
import subprocess

from tools.check_beebem_split_capture import check_capture

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "generated-artifacts"


def read_labels(path: Path) -> dict[str, int]:
    return {
        fields[-1].removeprefix("."): int(fields[1], 16)
        for line in path.read_text().splitlines()
        if len(fields := line.split()) >= 3
    }


def build(language: str = "english") -> tuple[Path, Path]:
    subprocess.run(
        ["make", "-C", str(ROOT / "src/master128"), f"v3raster-{language}"],
        check=True,
    )
    runtime = BUILD / f"master128_interpreter_v3raster_{language}.bin"
    labels = read_labels(runtime.with_suffix(".lbl"))
    (BUILD / "production_split_symbols.inc").write_text(
        "\n".join(
            f"{name} = ${value:04X}" for name, value in labels.items()
            if name.startswith("raster_") or name == "graphics_palette"
        ) + "\n"
    )
    probe = BUILD / f"production_split_probe_{language}.bin"
    subprocess.run([
        "ca65", "-I", str(BUILD), "-o", str(probe.with_suffix(".o")),
        str(ROOT / "src/master128/master128_v3_production_split_probe.s"),
    ], check=True)
    subprocess.run([
        "ld65", "-C", str(ROOT / "src/master128/master128_v3_production_split_probe.cfg"),
        "-o", str(probe), "-Ln", str(probe.with_suffix(".lbl")),
        str(probe.with_suffix(".o")),
    ], check=True)
    symbols = read_labels(probe.with_suffix(".lbl"))
    print(f"SPLIT_IMAGE={probe}\nSPLIT_RUNTIME={runtime}\nSPLIT_LOAD=0a00")
    print(f"SPLIT_SCROLL={symbols['scroll_loop']:04x}\nSPLIT_IDLE={symbols['idle_loop']:04x}")
    print(f"SPLIT_CLEANUP={symbols['cleanup']:04x}")
    return runtime, probe


def capture(emulator: Path, language: str, runs: int) -> None:
    runtime, probe = build(language)
    labels = read_labels(probe.with_suffix(".lbl"))
    home = BUILD / "beebem-home"
    home.mkdir(exist_ok=True)
    for number in range(1, runs + 1):
        prefix = BUILD / f"production-split-{language}-{number}"
        env = dict(os.environ)
        env.update(
            HOME=str(home), SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy",
            SPLIT_IMAGE=str(probe), SPLIT_RUNTIME=str(runtime), SPLIT_LOAD="0a00",
            SPLIT_SCROLL=f"{labels['scroll_loop']:04x}",
            SPLIT_IDLE=f"{labels['idle_loop']:04x}",
            SPLIT_CLEANUP=f"{labels['cleanup']:04x}",
            SPLIT_CAPTURE=str(prefix.with_suffix(".ppm")),
            SPLIT_SNAPSHOT="6500000" if number % 2 == 0 else "10000000",
        )
        with prefix.with_suffix(".log").open("w") as log:
            subprocess.run(
                [str(emulator.resolve()), "-Model", "3"], env=env,
                stdout=log, stderr=subprocess.STDOUT, check=True, timeout=45,
            )
        count = check_capture(prefix.with_suffix(".log").read_text(), production=True)
        print(f"PASS {language} launch {number}: {count} clean rendered frames.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", choices=("english", "spanish"), default="english")
    parser.add_argument("--emulator", type=Path)
    parser.add_argument("--runs", type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.runs <= 10:
        parser.error("--runs must be between 1 and 10")
    if args.emulator:
        capture(args.emulator, args.language, args.runs)
    else:
        build(args.language)
