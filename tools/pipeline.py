"""Полная проверка исследования и, по запросу, запуск закреплённого релиза."""
import argparse
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deploy", action="store_true", help="Запустить релиз ДЗ 1 через Compose")
    args = parser.parse_args()
    os.chdir(Path(__file__).resolve().parents[1])
    os.environ["PATH"] = str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]
    os.environ.setdefault("DVC_NO_ANALYTICS", "1")

    def run(*cmd):
        print(">", *cmd, flush=True)
        subprocess.run(cmd, check=True)

    if not Path("input/winequality-red.csv").exists() or not Path("input/split_manifest.csv").exists():
        run("dvc", "pull", "-r", "seed", "input.dvc")
    run("dvc", "repro")
    run(sys.executable, "-m", "tools.runs")
    run(sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v")
    run(sys.executable, "-m", "tools.stage")
    run("dvc", "push")
    if args.deploy:
        run("docker", "compose", "up", "--build", "-d", "--wait")


if __name__ == "__main__":
    main()
