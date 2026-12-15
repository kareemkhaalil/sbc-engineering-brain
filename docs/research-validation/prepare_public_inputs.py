"""Materialize checksummed public datasets and the audit scripts in a scratch folder."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
PHASES = {
    "external": ("03-external", ("sources.json", "schependomlaan-sources.json")),
    "advanced": ("04-advanced", ("sources.json", "extra-sources.json", "smiley-source.json")),
}


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def manifest(phase, names):
    for name in names:
        data = json.loads((phase / name).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = [data | {"file": "Smiley-West.ifc", "archive": "zip_single_ifc"}]
        yield from data


def stage(row, out, cache):
    destination = (out / row["file"]).resolve()
    if not destination.is_relative_to(out):
        raise ValueError(f"Invalid dataset path {row['file']}")
    expected = row["sha256"]
    if destination.exists():
        if checksum(destination) != expected:
            raise ValueError(f"Existing file differs: {destination}")
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, suffix=".part", delete=False) as temporary:
        temp = Path(temporary.name)
    try:
        cached = cache / row["file"] if cache else None
        if cached and cached.is_file():
            shutil.copyfile(cached, temp)
        else:
            request = Request(row["url"], headers={"User-Agent": "SBC-research-replay/1.0"})
            with urlopen(request, timeout=90) as source, temp.open("wb") as output:
                if row.get("archive") == "zip_single_ifc":
                    with NamedTemporaryFile() as archive:
                        shutil.copyfileobj(source, archive)
                        archive.flush()
                        with ZipFile(archive) as bundle:
                            member, = [p for p in bundle.namelist() if p.lower().endswith(".ifc")]
                            with bundle.open(member) as f:
                                shutil.copyfileobj(f, output)
                else:
                    shutil.copyfileobj(source, output)
        if checksum(temp) != expected:
            raise ValueError(f"Received file differs from recorded digest: {destination}")
        temp.replace(destination)
    finally:
        temp.unlink(missing_ok=True)
    print(f"Verified {row['file']}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=PHASES)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cache", type=Path, help="Optional folder containing previously downloaded sources")
    args = parser.parse_args()
    folder, names = PHASES[args.phase]
    phase = ROOT / folder
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for row in manifest(phase, names):
        stage(row, out, args.cache)
    for script in phase.glob("*.py"):
        destination = out / script.name
        if destination.exists() and checksum(destination) != checksum(script):
            raise ValueError(f"Existing script differs: {destination}")
        if not destination.exists():
            shutil.copyfile(script, destination)
    print(out)


if __name__ == "__main__":
    main()
