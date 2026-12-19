"""Local frontend release builder for a confirmed HTTPS API URL; does not deploy."""
from __future__ import annotations
import argparse
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/"infra"/"build"

def validated_api_url(value: str) -> str:
    value=value.strip().rstrip("/")
    u=urlsplit(value)
    if u.scheme!="https" or not u.hostname or u.username or u.password or u.query or u.fragment:
        raise ValueError("Provide the actual HTTPS API endpoint with no credentials, query or fragment")
    if any(c.isspace() for c in value) or not u.path.endswith("/api/v1"):
        raise ValueError("Use the full versioned ApiBaseUrl stack output ending in /api/v1")
    return value

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--api-base",required=True)
    args=p.parse_args()
    endpoint=validated_api_url(args.api_base)
    env=os.environ.copy()
    env["VITE_API_BASE_URL"]=endpoint
    npm=shutil.which("npm.cmd") or shutil.which("npm")
    if not npm: raise RuntimeError("npm not installed")
    subprocess.run([npm,"--prefix",str(ROOT/"frontend"),"run","build"],env=env,check=True)
    dist=ROOT/"frontend"/"dist"
    if not (dist/"index.html").is_file():
        raise RuntimeError("Build output missing index.html")
    if not any(endpoint.encode() in path.read_bytes() for path in dist.rglob("*.js")):
        raise RuntimeError("Frontend JavaScript does not contain the confirmed deployment URL")
    BUILD.mkdir(parents=True,exist_ok=True)
    dest=BUILD/"frontend-amplify.zip"
    temp=dest.with_suffix(".tmp")
    with zipfile.ZipFile(temp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in sorted(dist.rglob("*")):
            if f.is_file():
                if f.is_symlink(): raise RuntimeError("Unexpected link in frontend build")
                z.write(f,f.relative_to(dist).as_posix())
    with zipfile.ZipFile(temp) as z:
        if z.testzip() is not None or "index.html" not in z.namelist():
            raise RuntimeError("Invalid deployment ZIP")
    temp.replace(dest)
    print("Frontend release:",dest,"bytes",dest.stat().st_size)

if __name__=="__main__":
    main()
