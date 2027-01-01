"""Prepare a map for the motorcycle route servers, from start to finish.

    python routing/prepare.py osrm/data/map.osm.pbf

Steps: mark scenic roads, then for each profile read the roads and build the
shortcuts. Finished steps are remembered, so after a stop the same command goes on
with the step that was interrupted. Needs Docker, and osmium from requirements.txt.
"""
import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
IMAGE = "osrm/osrm-backend"
PROFILES = ["motorcycle", "motorcycle_scenic"]
METHODS = {
    "ch": [["osrm-contract", "/data/map.osrm"]],
    "mld": [["osrm-partition", "/data/map.osrm"], ["osrm-customize", "/data/map.osrm"]],
}


class Steps:
    def __init__(self, folder: Path):
        self.folder, self.file = folder, folder / "steps.json"
        self.done = json.loads(self.file.read_text()) if self.file.exists() else {}

    def run(self, name: str, command: list[str], container: str | None = None):
        if name in self.done:
            print(f"{name}: already done", flush=True)
            return
        print(f"{time.strftime('%H:%M')} {name}: started", flush=True)
        started, log = time.time(), self.folder / f"{name}.log"
        with open(log, "w", encoding="utf-8") as output:
            if container:
                code = run_container(container, command, output)
            else:
                code = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT).returncode
        text = log.read_text(encoding="utf-8", errors="replace")
        if code:
            reason = " Its container was stopped, or Docker ran out of memory." if code == 137 else ""
            sys.exit(f"{name} stopped with code {code}.{reason}\n{text[-1500:]}\nFull log: {log}")
        peak = [line.split(":")[-1].split("\x1b")[0].strip() for line in text.splitlines() if "peak bytes" in line]
        self.done[name] = {"seconds": round(time.time() - started), "peak_gb": round(int(peak[-1]) / 1e9, 1) if peak else None}
        self.file.write_text(json.dumps(self.done, indent=2))
        print(f"{time.strftime('%H:%M')} {name}: done, {self.done[name]}", flush=True)


def run_container(name: str, command: list[str], output) -> int:
    """Run a step in the background and wait for it.

    The container goes on if this script is stopped. Started again, the script finds
    the container by its name and waits for it, so that no work is lost.
    """
    found = subprocess.run(["docker", "container", "inspect", name], capture_output=True).returncode == 0
    if not found:
        code = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT).returncode
        if code:
            subprocess.run(["docker", "rm", name], capture_output=True)
            return code
    subprocess.run(["docker", "logs", "-f", name], stdout=output, stderr=subprocess.STDOUT)
    code = int(subprocess.run(["docker", "wait", name], capture_output=True, text=True, check=True).stdout)
    subprocess.run(["docker", "rm", name], capture_output=True)
    return code


def container_name(map_folder: Path, profile: str, command: list[str]) -> str:
    # A clear name, so that nobody takes it for a leftover container and stops it.
    return f"ai-workbench-preparing-{map_folder.name}-{profile}-{command[0].removeprefix('osrm-')}"


def docker(name: str, folder: Path, marked: Path, command: list[str], memory: str | None) -> list[str]:
    options = ["-v", f"{folder}:/data", "-v", f"{marked}:/data/map.osm.pbf:ro"]
    for file in HERE.glob("*.lua"):
        options += ["-v", f"{file}:/opt/{file.name}:ro"]  # next to car.lua, which they use
    if memory:  # the rest goes to swap, which is slower but leaves room for other programs
        options += ["--memory", memory, "--memory-swap", "-1"]
    return ["docker", "run", "-d", "--name", name, *options, IMAGE, *command]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("map", type=Path, help="the .osm.pbf file")
    parser.add_argument("--method", choices=METHODS, default="mld")
    parser.add_argument("--profiles", nargs="+", choices=PROFILES, default=PROFILES)
    parser.add_argument("--memory", help="the most memory a step may use, such as 21g")
    args = parser.parse_args()
    source = args.map.resolve()
    if not source.is_file():
        sys.exit(f"There is no map at {source}")
    target = source.parent / f"{source.name.removesuffix('.osm.pbf')}-motorcycle"
    target.mkdir(exist_ok=True)

    size = source.stat().st_size / 1e9
    free = shutil.disk_usage(target).free / 1e9
    memory = subprocess.run(["docker", "info", "--format", "{{.MemTotal}}"], capture_output=True, text=True)
    if memory.returncode or not memory.stdout.strip().isdigit():
        sys.exit("Docker is not running. Start Docker Desktop first.")
    memory = int(memory.stdout) / 1e9
    print(f"Map {size:.1f} GB, free disk {free:.0f} GB, Docker memory {memory:.0f} GB", flush=True)
    if free < size * 30:
        sys.exit(f"Not enough disk space. About {size * 30:.0f} GB is needed.")
    if memory < size * 14:
        print("Warning: Docker may run out of memory with this map.", flush=True)

    marked = target / "marked.osm.pbf"
    started, steps = time.time(), Steps(target)
    steps.run("mark-scenic", [sys.executable, str(HERE / "mark_scenic.py"), str(source), str(marked)])
    for profile in args.profiles:
        folder = target / profile
        folder.mkdir(exist_ok=True)
        extract = ["osrm-extract", "-p", f"/opt/{profile}.lua", "/data/map.osm.pbf"]
        for command in [extract, *METHODS[args.method]]:
            name = container_name(target, profile, command)
            steps.run(f"{profile}-{command[0].removeprefix('osrm-')}",
                      docker(name, folder, marked, command, args.memory), name)
    print(f"All done in {(time.time() - started) / 60:.0f} min. The files are in {target}")


if __name__ == "__main__":
    main()
