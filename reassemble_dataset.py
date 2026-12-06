"""
reassemble_dataset.py
=====================
Reconstructs large (>95 MB) SQLite database and CSV files from compressed chunks
in dataset/parts/, verifying SHA-256 checksums at every stage.

Usage:
  python reassemble_dataset.py               # Reassemble missing/outdated files
  python reassemble_dataset.py --force       # Rebuild even if files already exist
  python reassemble_dataset.py --merge-json  # Also merge chunked JSON arrays into single files
  python reassemble_dataset.py --verify-only # Verify part checksums without writing output
"""

import argparse
import gzip
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).parent
PARTS_DIR = ROOT / "dataset" / "parts"
JSON_DIR = ROOT / "dataset" / "json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def reassemble_parts(force=False, verify_only=False):
    manifest_path = PARTS_DIR / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing manifest: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for entry in manifest["files"]:
        target = ROOT / entry["target"]
        print(f"\n[Reassemble] {entry['target']} ({entry['raw_bytes'] / (1024*1024):.2f} MB)...")

        # Verify all split parts first
        for p in entry["parts"]:
            pp = PARTS_DIR / p["file"]
            if not pp.exists():
                raise FileNotFoundError(f"Missing chunk: {pp}")
            actual = sha256_file(pp)
            if actual != p["sha256"]:
                raise ValueError(f"Checksum mismatch on {pp}: expected {p['sha256']}, got {actual}")
        print(f"  Verified {len(entry['parts'])} part checksums.")

        if verify_only:
            if target.exists():
                t_sha = sha256_file(target)
                status = "MATCH" if t_sha == entry["raw_sha256"] else "MISMATCH"
                print(f"  Existing target SHA-256: {status}")
            continue

        if target.exists() and not force:
            if sha256_file(target) == entry["raw_sha256"]:
                print("  Target already exists with matching SHA-256 "
                      "(skipping; pass --force to overwrite).")
                continue

        gz_tmp = PARTS_DIR / f".{target.name}.gz.reassemble"
        with open(gz_tmp, "wb") as fout:
            for p in entry["parts"]:
                with open(PARTS_DIR / p["file"], "rb") as fpart:
                    shutil.copyfileobj(fpart, fout)

        gz_sha = sha256_file(gz_tmp)
        if gz_sha != entry["gz_sha256"]:
            gz_tmp.unlink(missing_ok=True)
            raise ValueError(f"Combined .gz SHA-256 mismatch for {target.name}")

        target_tmp = target.with_suffix(target.suffix + ".tmp")
        with gzip.open(gz_tmp, "rb") as fin, open(target_tmp, "wb") as fout:
            shutil.copyfileobj(fin, fout)
        gz_tmp.unlink(missing_ok=True)

        raw_sha = sha256_file(target_tmp)
        if raw_sha != entry["raw_sha256"]:
            target_tmp.unlink(missing_ok=True)
            raise ValueError(f"Decompressed SHA-256 mismatch for {target.name}")

        target_tmp.replace(target)
        print(f"  Restored & SHA-256 verified -> {target}")


def merge_json_chunks(force=False):
    manifest_path = JSON_DIR / "manifest.json"
    if not manifest_path.exists():
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for key, info in manifest["datasets"].items():
        files = [ROOT / f["file"] for f in info["files"]]
        if len(files) <= 1:
            continue
        merged_out = JSON_DIR / f"{key}.json"
        if merged_out.exists() and not force:
            print(f"[JSON Merge] {merged_out.name} already exists (skipping).")
            continue
        all_rows = []
        for fp in files:
            all_rows.extend(json.loads(fp.read_text(encoding="utf-8")))
        merged_out.write_text(
            json.dumps(all_rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
        print(f"[JSON Merge] Merged {len(files)} chunks "
              f"({len(all_rows):,} records) -> {merged_out.name}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Reassemble split dataset files from dataset/parts/.")
    p.add_argument("--force", action="store_true", help="Overwrite existing reassembled files.")
    p.add_argument("--verify-only", action="store_true",
                   help="Only verify chunk SHA-256 checksums.")
    p.add_argument("--merge-json", action="store_true",
                   help="Also merge chunked JSON files into monolithic .json files.")
    args = p.parse_args()

    reassemble_parts(force=args.force, verify_only=args.verify_only)
    if args.merge_json and not args.verify_only:
        merge_json_chunks(force=args.force)
