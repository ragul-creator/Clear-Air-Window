"""Prepare a bounded, credential-free Lambda source bundle from audited replay config.
No AWS calls; does not build Linux wheels or deploy anything.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import shutil
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INFRA = ROOT / "infra"
OUT = INFRA / "build" / "replay-api"
MARKER = ".clear-air-window-generated"
REQUIRED = {
    "CAW_EVIDENCE_DIR", "CAW_REPLAY_CITY", "CAW_REPLAY_STATION_FILE",
    "CAW_REPLAY_MEASUREMENT_FILES", "CAW_REPLAY_START_IST", "CAW_REPLAY_END_IST",
}
PUBLIC = REQUIRED | {
    "CAW_MODE", "CAW_MAX_PAGE_LIMIT", "CAW_DEFAULT_PAGE_LIMIT",
    "CAW_MAX_HISTORY_HOURS", "CAW_FRESHNESS_TOLERANCE_SECONDS",
    "CAW_COMPARE_MIN_CANDIDATES", "CAW_COMPARE_MAX_CANDIDATES",
    "CAW_COMPARE_MAX_DURATION_MINUTES", "CAW_COMPARE_MAX_STATION_DISTANCE_KM",
    "CAW_COMPARE_POLICY_VERSION", "CAW_COMPARE_ALGORITHM_VERSION",
    "CAW_SCHEMA_VERSION", "CAW_ADAPTER_VERSION", "CAW_SOURCE_TIMEZONE",
    "CAW_ANALYTICS_MAX_STATIONS", "CAW_ANALYTICS_MAX_HOURS",
    "CAW_QUALITY_MAX_HOURS",
}

def within_root(path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(ROOT):
        raise ValueError("Replay inputs must be inside this repository")
    return resolved

def read_config(path: Path) -> dict[str, str]:
    settings = {}
    for line in within_root(path).read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or key not in PUBLIC or key in settings:
            raise ValueError(f"Unsupported or duplicate public replay setting: {key}")
        settings[key] = value
    if missing := REQUIRED - settings.keys():
        raise ValueError("Missing replay settings: " + ", ".join(sorted(missing)))
    if settings.get("CAW_MODE", "historical_replay_only") != "historical_replay_only":
        raise ValueError("Only historical replay may be packaged")
    return settings

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

REPORTS = {
    "chronos_report.json": "retrospective_zero_shot",
    "chronos_weather_comparison.json": "retrospective_weather_candidate_comparison",
    "spatial_report.json": "retrospective_station_holdout",
    "calibration_report.json": "retrospective_split_conformal",
}

def copy_reports(stage: Path, cfg: dict[str,str]) -> None:
    """Only derived reports with a matching checked-in historical archive manifest."""
    archive_root=ROOT/"research"/"forecast_data"
    manifests={}
    for path in archive_root.glob("*/manifest.json"):
        path=within_root(path)
        manifest=json.loads(path.read_text(encoding="utf-8"))
        if manifest.get("city")==cfg["CAW_REPLAY_CITY"]:
            manifests[sha256(path)]=manifest
    destination=stage/"backend"/"data"
    destination.mkdir()
    city=cfg["CAW_REPLAY_CITY"].strip().lower().replace(" ","-").replace("_","-")
    for name,kind in REPORTS.items():
        path=within_root(ROOT/"backend"/"data"/name)
        report=json.loads(path.read_text(encoding="utf-8"))
        if report.get("kind")!=kind or report.get("city_id")!=city or report.get("archive_sha256") not in manifests:
            raise ValueError(f"Unverified report scope or archive: {name}")
        if path.stat().st_size>5_000_000:
            raise ValueError(f"Report too large: {name}")
        shutil.copy2(path,destination/name)

def prepare(config: Path, include_reports: bool=False) -> Path:
    cfg = read_config(config)
    raw_dir = within_root(ROOT / cfg["CAW_EVIDENCE_DIR"])
    names = [cfg["CAW_REPLAY_STATION_FILE"], *cfg["CAW_REPLAY_MEASUREMENT_FILES"].split(",")]
    names = [name.strip() for name in names]
    if len(names) < 2 or len(names) != len(set(names)) or any(not n or Path(n).name != n or not n.endswith(".json") for n in names):
        raise ValueError("Use unique local JSON evidence filenames")
    dependencies = tomllib.loads((ROOT / "backend" / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    if not all("==" in dep for dep in dependencies):
        raise ValueError("Runtime dependencies must be pinned")
    adapter = (INFRA / "lambda-adapter-requirements.txt").read_text(encoding="utf-8").splitlines()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists() and not (OUT / MARKER).is_file():
        raise FileExistsError("Refusing to overwrite a directory not created by this script")
    with tempfile.TemporaryDirectory(prefix="replay-", dir=OUT.parent) as temp:
        stage = Path(temp) / "bundle"
        (stage / "evidence").mkdir(parents=True)
        (stage / "config").mkdir()
        shutil.copytree(ROOT / "backend" / "app", stage / "backend" / "app", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copy2(INFRA / "lambda_handler.py", stage / "lambda_handler.py")
        if include_reports:
            copy_reports(stage,cfg)
        for name in names:
            source = within_root(raw_dir / name)
            if not source.is_relative_to(raw_dir) or not source.is_file():
                raise ValueError("Evidence file outside audited directory or missing")
            shutil.copy2(source, stage / "evidence" / name)
        attribution = raw_dir.parent / "README.md"
        if attribution.is_file():
            shutil.copy2(within_root(attribution), stage / "DATA_ATTRIBUTION.md")
        else:
            raise ValueError("Missing source attribution")
        cfg["CAW_EVIDENCE_DIR"] = "evidence"
        cfg["CAW_MODE"] = "historical_replay_only"
        (stage / "config" / "replay.env").write_text(
            "".join(f"{k}={v}\n" for k, v in sorted(cfg.items())), encoding="utf-8"
        )
        (stage / "requirements.txt").write_text("\n".join(dependencies + adapter) + "\n", encoding="utf-8")
        (stage / MARKER).write_text("generated source staging only\n", encoding="utf-8")
        receipt = {str(p.relative_to(stage)).replace("\\", "/"): sha256(p) for p in sorted(stage.rglob("*")) if p.is_file()}
        (stage / "bundle-manifest.json").write_text(json.dumps(receipt, indent=2, sort_keys=True), encoding="utf-8")
        if OUT.exists():
            shutil.rmtree(OUT)
        stage.rename(OUT)
    return OUT

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config" / "replay.env")
    parser.add_argument('--include-reports',action='store_true',help='Include bounded, archive-provenance-checked derived report JSON only')
    args = parser.parse_args()
    print(f"Staged audited replay source: {prepare(args.config,args.include_reports)}")
