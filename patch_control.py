#!/usr/bin/env python3
"""Version-agnostic patcher for Strata Control (allow fine-tuned / third-party GGUF models).

Reads %LOCALAPPDATA%/Strata/components/control/active.json (unless --version is given),
backs up original files to *.orig once, applies pattern-based patches to:
  - strata_control/model_scan.py
  - strata_control/discovery.py
  - setup.py
and verifies syntax with py_compile (auto-restores .orig on failure).
"""
from __future__ import annotations

import argparse
import json
import os
import py_compile
import re
import shutil
import sys
from pathlib import Path

MARKER = "LOCAL PATCH (strata-any-model)"


def control_base() -> Path:
    if os.environ.get("STRATA_COMPONENTS_DIR"):
        return Path(os.environ["STRATA_COMPONENTS_DIR"]) / "control"
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        if not local:
            raise RuntimeError("LOCALAPPDATA is not set")
        return Path(local) / "Strata" / "components" / "control"
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / "strata" / "components" / "control"


def active_version_dir(base: Path, override: str | None) -> Path:
    if override:
        d = base / override
        if not d.is_dir():
            raise RuntimeError(f"Control directory not found: {d}")
        return d
    active = base / "active.json"
    if active.is_file():
        data = json.loads(active.read_text(encoding="utf-8-sig"))
        folder = data.get("folder") or data.get("version")
        if folder and (base / folder).is_dir():
            return base / folder
    raise RuntimeError(f"Cannot determine active Control version from {active}")


def detect_newline(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def patch_model_scan(text: str) -> tuple[str, list[str]]:
    nl = detect_newline(text)
    s = text.replace("\r\n", "\n")
    notes: list[str] = []

    # 1. Add _own_whole(p) helper if missing
    if "def _own_whole(" not in s:
        m = re.search(r"^(MTP_TENSOR\s*=.*)$", s, re.M)
        if not m:
            raise RuntimeError("model_scan.py: anchor MTP_TENSOR not found")
        helper = (
            "\n\n"
            "def _own_whole(p: Path) -> bool:\n"
            f'    """{MARKER}: a GGUF whose header parses and whose tensors all lie inside the file is accepted, whatever its size/SHA."""\n'
            '    if p.suffix.lower() != ".gguf":\n'
            "        return False\n"
            "    try:\n"
            "        from strata_control import gguf_preflight\n"
            "        gguf_preflight.inspect_metadata(Path(p))\n"
            "        return True\n"
            "    except Exception:                                  # noqa: BLE001 - unreadable / cut short\n"
            "        return False\n"
        )
        s = s[: m.end()] + helper + s[m.end() :]
        notes.append("added _own_whole")

    # 2. Size mismatch -> allow complete GGUF
    if 'st.st_size != pin["size"] and _own_whole(p)' not in s:
        pat = re.compile(
            r'([ \t]+)if st\.st_size != pin\["size"\]:\n'
            r'(\1[ \t]+row\.update\(verified="mismatch",[^\n]+\)\n)'
        )
        m = pat.search(s)
        if not m:
            raise RuntimeError("model_scan.py: size mismatch branch not found")
        ind = m.group(1)
        repl = (
            f'{ind}if st.st_size != pin["size"] and _own_whole(p):\n'
            f'{ind}    row.update(verified="not_pinned", note=f"{{p.name}} differs from the published file in size but is a complete GGUF (fine-tune or another build); used as it is.")\n'
            f'{ind}elif st.st_size != pin["size"]:\n'
            + m.group(2)
        )
        s = s[: m.start()] + repl + s[m.end() :]
        notes.append("patched size mismatch")

    # 3. SHA mismatch -> allow complete GGUF
    if 'elif _own_whole(p):' not in s:
        pat = re.compile(
            r'([ \t]+)if kept in [^\n]+:\n'
            r'\1[ \t]+row\["verified"\] = "yes"\n'
            r'\1else:\n'
            r'(\1[ \t]+row\.update\(verified="mismatch",[^\n]+\)\n)'
        )
        m = pat.search(s)
        if not m:
            raise RuntimeError("model_scan.py: sha mismatch branch not found")
        ind = m.group(1)
        old_block = m.group(0)
        else_idx = old_block.rindex(f"{ind}else:\n")
        new_block = (
            old_block[:else_idx]
            + f"{ind}elif _own_whole(p):\n"
            + f'{ind}    row.update(verified="not_pinned", note=f"{{p.name}} is not the published file (checksum differs) but is a complete GGUF (fine-tune or another build); used as it is.")\n'
            + old_block[else_idx:]
        )
        s = s[: m.start()] + new_block + s[m.end() :]
        notes.append("patched sha mismatch")

    # 4. Run _unpinned_models whenever no build can_start
    if 'if not any(b["can_start"] for b in builds):' not in s:
        pat = re.compile(
            r'([ \t]+)if not builds:\n'
            r'\1[ \t]+guess = _unpinned_models\(rows\)\n'
            r'\1[ \t]+builds \+= guess\n'
        )
        m = pat.search(s)
        if not m:
            raise RuntimeError("model_scan.py: _unpinned_models fallback not found")
        ind = m.group(1)
        repl = (
            f'{ind}if not any(b["can_start"] for b in builds):\n'
            f'{ind}    # {MARKER}: identify third-party/fine-tuned files by GGUF header when no pinned build can start\n'
            f'{ind}    guess = _unpinned_models(rows)\n'
            f'{ind}    if guess:\n'
            f'{ind}        builds = guess + [b for b in builds if b["can_start"]]\n'
        )
        s = s[: m.start()] + repl + s[m.end() :]
        notes.append("patched _unpinned_models trigger")

    return s.replace("\n", nl), notes


def patch_discovery(text: str) -> tuple[str, list[str]]:
    nl = detect_newline(text)
    s = text.replace("\r\n", "\n")
    notes: list[str] = []

    if 'data.get("own_gguf_files")' not in s:
        pat = re.compile(
            r'(def run_config_for\([^\n]+\n(?:[^\n]*\n){1,10}?)'
            r'([ \t]+)(args = \[str\(a\) for a in data\.get\("args"\) or \[\]\])\n'
        )
        m = pat.search(s)
        if not m:
            raise RuntimeError("discovery.py: run_config_for anchor not found")
        ind = m.group(2)
        inject = (
            f'{ind}own = data.get("own_gguf_files")                     # {MARKER}: match custom shard1 saved at setup\n'
            f'{ind}if isinstance(own, dict):\n'
            f'{ind}    args += [str(v) for v in own.values() if v]\n'
        )
        s = s[: m.end()] + inject + s[m.end() :]
        notes.append("patched run_config_for")

    return s.replace("\n", nl), notes


def patch_setup(text: str) -> tuple[str, list[str]]:
    nl = detect_newline(text)
    s = text.replace("\r\n", "\n")
    notes: list[str] = []

    if 'new_mm = nv.get("mmproj")' not in s:
        pat = re.compile(
            r'([ \t]+)mm = ov\.get\("mmproj"\)[^\n]*\n'
            r'\1if isinstance\(mm, str\) and Path\(mm\)\.name != Path\(str\(nv\.get\("mmproj"\)\)\)\.name and Path\(mm\)\.is_file\(\):\n'
        )
        m = pat.search(s)
        if not m:
            raise RuntimeError("setup.py: carry_over vision mmproj anchor not found")
        ind = m.group(1)
        repl = (
            f'{ind}mm = ov.get("mmproj")                          # a file of the user\'s own: not the one setup downloads\n'
            f'{ind}new_mm = nv.get("mmproj")                      # {MARKER}: prefer picture reader found in own folder over old path\n'
            f'{ind}if isinstance(mm, str) and Path(mm).name != Path(str(new_mm)).name and Path(mm).is_file() and not (new_mm and Path(str(new_mm)).is_file()):\n'
        )
        s = s[: m.start()] + repl + s[m.end() :]
        notes.append("patched setup.py mmproj carry_over")

    # 2. qwen4_gguf_own_file: also find renamed shard1 / shard2 (e.g. *-abliterated-00001-of-00002.gguf)
    # when the desktop frontend omits --gguf-file (e.g. non-UD Qwen4 builds).
    if f"{MARKER}: own shard fallback" not in s:
        pat = re.compile(
            r'(def qwen4_gguf_own_file\([^\n]+\n(?:[^\n]*\n){1,40}?)'
            r'([ \t]+)if role == "shard2":\n'
        )
        m = pat.search(s)
        if not m:
            raise RuntimeError("setup.py: qwen4_gguf_own_file anchor not found")
        ind = m.group(2)
        inject = (
            f'{ind}if role == "shard1":  # {MARKER}: own shard fallback\n'
            f'{ind}    s1 = sorted(p for p in Path(folder).glob("*-00001-of-00002.gguf") if p.is_file())\n'
            f'{ind}    if len(s1) == 1:\n'
            f'{ind}        return s1[0]\n'
            f'{ind}if role == "shard2":\n'
        )
        s = s[: m.start(2)] + inject + s[m.end() :]
        # Also fall back to a unique *-00002-of-00002.gguf inside the shard2 branch
        s2_pat = re.compile(
            r'([ \t]+)return \(gsq or found or \[None\]\)\[0\]\n'
        )
        m2 = s2_pat.search(s)
        if m2:
            ind2 = m2.group(1)
            repl2 = (
                f'{ind2}hit = (gsq or found or [None])[0]\n'
                f'{ind2}if hit is None:  # {MARKER}: unique renamed shard2 fallback\n'
                f'{ind2}    s2 = sorted(p for p in Path(folder).glob("*-00002-of-00002.gguf") if p.is_file())\n'
                f'{ind2}    if len(s2) == 1:\n'
                f'{ind2}        hit = s2[0]\n'
                f'{ind2}return hit\n'
            )
            s = s[: m2.start()] + repl2 + s[m2.end() :]
        notes.append("patched setup.py qwen4_gguf_own_file shard1/shard2 fallback")

    return s.replace("\n", nl), notes


TARGETS = [
    ("strata_control/model_scan.py", patch_model_scan),
    ("strata_control/discovery.py", patch_discovery),
    ("setup.py", patch_setup),
]


def is_control_dir(d: Path) -> bool:
    return d.is_dir() and (d / "strata.py").is_file() and (d / "strata_control").is_dir()


def _running_strata_control_dirs() -> list[Path]:
    """Best-effort: locate bundled `control/` beside a running strata-desktop binary."""
    out: list[Path] = []
    if sys.platform == "win32":
        import subprocess

        try:
            proc = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "Get-CimInstance Win32_Process -Filter \"Name='strata-desktop.exe'\" "
                    "| Select-Object -ExpandProperty ExecutablePath",
                ],
                capture_output=True,
                text=True,
                timeout=5,
            )
            for line in proc.stdout.splitlines():
                exe = line.strip()
                if exe:
                    cand = Path(exe).parent / "control"
                    if is_control_dir(cand):
                        out.append(cand)
        except Exception:  # noqa: BLE001
            pass
    return out


def discover_control_dirs(base: Path) -> list[Path]:
    """Find every active/bundled Strata Control directory (deduplicated).

    Strata's host (control-runtime.mjs) picks the newest version among:
      1. STRATA_CONTROL_DIR
      2. <app_dir>/control (bundled beside host/)
      3. <components>/control/<active.json folder>
    When versions tie (e.g. app installer ships the same version as the updater),
    the bundled <app_dir>/control wins — so patch all of them.
    """
    candidates: list[Path] = []
    env_dir = os.environ.get("STRATA_CONTROL_DIR")
    if env_dir:
        candidates.append(Path(env_dir))

    try:
        candidates.append(active_version_dir(base, None))
    except RuntimeError:
        pass

    candidates.extend(_running_strata_control_dirs())

    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidates.append(Path(local) / "Programs" / "Strata" / "control")
        for pf in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
            if pf:
                candidates.append(Path(pf) / "Strata" / "control")
        for p in ("E:/strataGGUF/Strata/control", "C:/Strata/control", "D:/Strata/control"):
            candidates.append(Path(p))

    seen: set[str] = set()
    found: list[Path] = []
    for c in candidates:
        if not is_control_dir(c):
            continue
        key = os.path.normcase(str(c.resolve()))
        if key not in seen:
            seen.add(key)
            found.append(c.resolve())
    return found


def patch_one_dir(vdir: Path, *, restore: bool, dry_run: bool) -> int:
    bundle_ver = "?"
    bf = vdir / "BUNDLE.json"
    if bf.is_file():
        try:
            bundle_ver = json.loads(bf.read_text(encoding="utf-8-sig")).get("version", "?")
        except Exception:  # noqa: BLE001
            pass
    print(f"Control dir: {vdir} (v{bundle_ver})")

    if restore:
        for rel, _ in TARGETS:
            p = vdir / rel
            orig = p.with_name(p.name + ".orig")
            if orig.is_file():
                shutil.move(str(orig), str(p))
                print(f"  {rel}: restored from .orig")
            else:
                print(f"  {rel}: no .orig backup, skipped")
        return 0

    touched: list[tuple[Path, Path]] = []
    try:
        for rel, fn in TARGETS:
            p = vdir / rel
            if not p.is_file():
                raise RuntimeError(f"Missing target file: {p}")
            src = p.read_text(encoding="utf-8")
            patched, notes = fn(src)
            if not notes:
                print(f"  {rel}: already patched, skipped")
                continue
            if dry_run:
                print(f"  {rel}: WOULD apply ({', '.join(notes)})")
                continue
            orig = p.with_name(p.name + ".orig")
            if not orig.is_file():
                shutil.copy2(str(p), str(orig))
            p.write_text(patched, encoding="utf-8", newline="")
            touched.append((p, orig))
            py_compile.compile(str(p), doraise=True)
            print(f"  {rel}: patched ({', '.join(notes)})")
    except Exception as exc:
        print(f"ERROR ({vdir}): {exc}", file=sys.stderr)
        for p, orig in touched:
            if orig.is_file():
                shutil.copy2(str(orig), str(p))
                print(f"  rolled back {p.name}", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--version", help="Control version folder under components/control/")
    ap.add_argument("--dir", help="Explicit Control directory to patch (e.g. bundled <app>/control)")
    ap.add_argument("--restore", action="store_true", help="Restore .orig backups")
    ap.add_argument("--dry-run", action="store_true", help="Check patterns without writing")
    args = ap.parse_args()

    if args.dir:
        vdirs = [Path(args.dir).resolve()]
        if not is_control_dir(vdirs[0]):
            print(f"ERROR: Not a valid Strata Control directory: {vdirs[0]}", file=sys.stderr)
            return 1
    elif args.version:
        vdirs = [active_version_dir(control_base(), args.version).resolve()]
    else:
        vdirs = discover_control_dirs(control_base())
        if not vdirs:
            print(f"ERROR: No Strata Control directory found (checked {control_base()} and bundled paths)", file=sys.stderr)
            return 1

    rc = 0
    for vdir in vdirs:
        if patch_one_dir(vdir, restore=args.restore, dry_run=args.dry_run) != 0:
            rc = 1

    if rc == 0 and not args.dry_run:
        print("Done. Fully quit Strata (including tray icon) and reopen it.")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
