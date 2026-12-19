"""Build a Linux-compatible Lambda zip locally; no AWS calls or native execution."""
from __future__ import annotations
import argparse, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
STAGE=ROOT/"infra"/"build"/"replay-api"
OUT=ROOT/"infra"/"build"/"replay-api-linux-x86_64.zip"

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=OUT)
    args=parser.parse_args()
    if not (STAGE/".clear-air-window-generated").is_file():
        raise ValueError("Stage the replay source with prepare_replay.py first")
    output=args.output.resolve()
    if not output.is_relative_to((ROOT/"infra"/"build").resolve()):
        raise ValueError("Package output must stay within infra/build")
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent,prefix="lambda-linux-") as tmp:
        bundle=Path(tmp)/"bundle"
        shutil.copytree(STAGE,bundle)
        subprocess.run([sys.executable,"-m","pip","install","--platform","manylinux2014_x86_64",
                        "--implementation","cp","--python-version","3.12","--abi","cp312",
                        "--only-binary=:all:","--no-compile","--target",str(bundle),
                        "-r",str(STAGE/"requirements.txt")],check=True)
        files=[p for p in bundle.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix!=".pyc"]
        if any(p.suffix in (".pyd",".dll",".exe") and "bin" not in p.parts for p in files):
            raise RuntimeError("Unexpected Windows binary in Linux Lambda package")
        if not any(p.name=="lambda_handler.py" for p in files):
            raise RuntimeError("Missing Lambda handler")
        temp=output.with_suffix(".tmp")
        with zipfile.ZipFile(temp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for p in files:
                z.write(p,p.relative_to(bundle).as_posix())
        with zipfile.ZipFile(temp) as z:
            if z.testzip() is not None:raise RuntimeError("ZIP integrity test failed")
        temp.replace(output)
        print("Linux-wheel package:",output,"compressed bytes",output.stat().st_size,
              "uncompressed bytes",sum(p.stat().st_size for p in files),flush=True)

if __name__=="__main__":
    main()
