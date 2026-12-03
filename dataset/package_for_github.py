"""
package_for_github.py
=====================
Exports JSON representations of all legal datasets and splits/compresses large
(>45 MB) SQLite DB and CSV files into <40 MB chunks for regular Git pushes to
GitHub without Git LFS.
"""

import csv
import gzip
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

try:
    csv.field_size_limit(sys.maxsize)
except OverflowError:
    csv.field_size_limit(2147483647)

HERE = Path(__file__).parent
ROOT = HERE.parent
OUT_DIR = ROOT / "output"
JSON_DIR = HERE / "json"
PARTS_DIR = HERE / "parts"

MAX_JSON_CHUNK_BYTES = 34 * 1024 * 1024  # Keep every JSON file < 35 MB
MAX_PART_BYTES = 38 * 1024 * 1024        # Keep every split binary part < 40 MB

JSON_ARRAY_COLS = {
    "bench_members",
    "questions_json",
    "laws_json",
    "precedents_json",
    "cited_by_json",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def parse_row_for_json(row_dict: dict) -> dict:
    """Normalizes JSON-array columns into native Python lists where valid."""
    out = {}
    for k, v in row_dict.items():
        if k in JSON_ARRAY_COLS:
            if isinstance(v, str) and v.strip():
                try:
                    out[k] = json.loads(v)
                    continue
                except Exception:
                    pass
            elif v is None or v == "":
                out[k] = []
                continue
        out[k] = v
    return out


def export_csv_to_json_chunks(csv_path: Path, prefix: str, max_bytes: int = MAX_JSON_CHUNK_BYTES):
    """Streams a CSV file into one or more valid JSON array files under max_bytes."""
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        rows = [parse_row_for_json(r) for r in csv.DictReader(f)]

    serialized = [json.dumps(r, ensure_ascii=False, separators=(",", ":")).encode("utf-8") for r in rows]
    total_raw_bytes = sum(len(b) + 1 for b in serialized) + 2

    if total_raw_bytes <= max_bytes:
        out_path = JSON_DIR / f"{prefix}.json"
        out_path.write_bytes(b"[\n" + b",\n".join(serialized) + b"\n]\n")
        return [{
            "file": f"dataset/json/{out_path.name}",
            "records": len(rows),
            "bytes": out_path.stat().st_size,
        }], len(rows)

    chunks_meta = []
    cur_items = []
    cur_size = 4
    part_idx = 1

    def flush_part(items, idx):
        out_path = JSON_DIR / f"{prefix}_part_{idx:02d}.json"
        out_path.write_bytes(b"[\n" + b",\n".join(items) + b"\n]\n")
        chunks_meta.append({
            "file": f"dataset/json/{out_path.name}",
            "records": len(items),
            "bytes": out_path.stat().st_size,
        })

    for item_b in serialized:
        add_len = len(item_b) + 2
        if cur_items and (cur_size + add_len > max_bytes):
            flush_part(cur_items, part_idx)
            part_idx += 1
            cur_items = []
            cur_size = 4
        cur_items.append(item_b)
        cur_size += add_len

    if cur_items:
        flush_part(cur_items, part_idx)

    return chunks_meta, len(rows)


def export_all_json():
    JSON_DIR.mkdir(exist_ok=True)
    for old in JSON_DIR.glob("*.json"):
        old.unlink()

    datasets_spec = [
        ("fst_cases", HERE / "fst_cases.csv", "Federal Service Tribunal (FST) judgments"),
        ("referred_cases", HERE / "referred_cases.csv", "Referred external precedent cases linked to FST"),
        ("supreme_court_cases", HERE / "supreme_court_cases.csv", "Supreme Court of Pakistan judgments"),
        ("extraction_referred_cases", OUT_DIR / "referred_cases.csv", "Offline regex citation extraction edges from FST"),
        ("extraction_unique_referred_cases", OUT_DIR / "unique_referred_cases.csv", "Deduplicated cited entities from FST extraction"),
    ]

    manifest = {"datasets": {}}
    for key, src_csv, desc in datasets_spec:
        files_meta, total_rows = export_csv_to_json_chunks(src_csv, key)
        manifest["datasets"][key] = {
            "description": desc,
            "source_csv": str(src_csv.relative_to(ROOT)).replace("\\", "/"),
            "total_records": total_rows,
            "files": files_meta,
        }
        total_mb = sum(x["bytes"] for x in files_meta) / (1024 * 1024)
        print(f"[JSON] {key}: {total_rows:,} records -> {len(files_meta)} file(s), {total_mb:.2f} MB total")

    (JSON_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def compress_and_split(src_path: Path, part_size: int = MAX_PART_BYTES):
    """Gzip-compresses src_path and splits into <40 MB chunks with SHA-256 verification."""
    # Remove any old parts for this file
    for old in PARTS_DIR.glob(f"{src_path.name}.gz.part_*"):
        old.unlink()

    raw_sha = sha256_file(src_path)
    raw_size = src_path.stat().st_size

    gz_tmp = PARTS_DIR / f"{src_path.name}.gz.tmp"
    with open(src_path, "rb") as fin, gzip.open(gz_tmp, "wb", compresslevel=6) as fout:
        while buf := fin.read(4 * 1024 * 1024):
            fout.write(buf)

    gz_sha = sha256_file(gz_tmp)
    gz_size = gz_tmp.stat().st_size

    parts_meta = []
    idx = 1
    with open(gz_tmp, "rb") as fgz:
        while chunk := fgz.read(part_size):
            part_name = f"{src_path.name}.gz.part_{idx:02d}"
            part_path = PARTS_DIR / part_name
            part_path.write_bytes(chunk)
            parts_meta.append({
                "file": part_name,
                "bytes": len(chunk),
                "sha256": hashlib.sha256(chunk).hexdigest(),
            })
            idx += 1

    gz_tmp.unlink()
    print(
        f"[SPLIT] {src_path.name}: {raw_size/1024/1024:.2f} MB raw -> "
        f"{gz_size/1024/1024:.2f} MB gz across {len(parts_meta)} parts"
    )
    return {
        "target": str(src_path.relative_to(ROOT)).replace("\\", "/"),
        "raw_bytes": raw_size,
        "raw_sha256": raw_sha,
        "gz_bytes": gz_size,
        "gz_sha256": gz_sha,
        "parts": parts_meta,
    }


def split_large_files():
    PARTS_DIR.mkdir(exist_ok=True)
    targets = [
        HERE / "supreme_court.db",
        HERE / "supreme_court_cases.csv",
    ]
    manifest = {"files": [compress_and_split(p) for p in targets]}
    (PARTS_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    export_all_json()
    split_large_files()
    print("Packaging complete!")
