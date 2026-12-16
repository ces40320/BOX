"""Locate a jamovi-bundled (or user-specified) Rscript and run R scripts (LMM_Q2_PLAN D15).

Env overrides:
  BOX_RSCRIPT  full path to Rscript(.exe)
  BOX_R_LIBS   extra library dirs (os.pathsep-separated); replaces jamovi lib discovery
Usage: python r_env.py --check
"""
from __future__ import annotations

import glob
import os
import subprocess
import sys
from pathlib import Path


def _jamovi_roots() -> list[Path]:
    bases = [os.environ.get(k) for k in ("ProgramFiles", "ProgramW6432", "LOCALAPPDATA")]
    roots: list[Path] = []
    for b in filter(None, dict.fromkeys(bases)):
        roots += [Path(p) for p in sorted(glob.glob(os.path.join(b, "jamovi*")), reverse=True)]
        roots += [Path(p) for p in sorted(glob.glob(os.path.join(b, "Programs", "jamovi*")), reverse=True)]
    return [r for r in roots if r.is_dir()]


def find_rscript() -> Path:
    env = os.environ.get("BOX_RSCRIPT")
    if env:
        p = Path(env)
        if not p.is_file():
            raise FileNotFoundError(f"BOX_RSCRIPT is set but not a file: {p}")
        return p
    for root in _jamovi_roots():
        for rel in ("Frameworks/R/bin/x64/Rscript.exe", "Frameworks/R/bin/Rscript.exe", "Frameworks/R/bin/Rscript"):
            if (root / rel).is_file():
                return root / rel
    raise FileNotFoundError(
        "Rscript not found. Set BOX_RSCRIPT to the Rscript executable "
        "(searched jamovi* under ProgramFiles/LOCALAPPDATA)."
    )


def find_r_libs(rscript: Path | None = None) -> list[Path]:
    env = os.environ.get("BOX_R_LIBS")
    if env:
        libs = [Path(p) for p in env.split(os.pathsep) if p]
        missing = [str(p) for p in libs if not p.is_dir()]
        if missing:
            raise FileNotFoundError(f"BOX_R_LIBS dirs not found: {missing}")
        return libs
    rscript = rscript or find_rscript()
    # jamovi layout: <root>/Frameworks/R/bin[/x64]/Rscript.exe ; packages in <root>/Resources/modules/*/R
    root = next((p for p in rscript.parents if (p / "Resources" / "modules").is_dir()), None)
    if root is None:
        return []  # non-jamovi R: rely on its own .libPaths()
    mods = root / "Resources" / "modules"
    libs = [mods / "jmv" / "R"] if (mods / "jmv" / "R").is_dir() else []
    libs += [p / "R" for p in sorted(mods.iterdir()) if p.name != "jmv" and (p / "R").is_dir()]
    if (root / "Frameworks" / "R" / "library").is_dir():
        libs.append(root / "Frameworks" / "R" / "library")
    return libs


def r_env() -> dict[str, str]:
    env = dict(os.environ)
    libs = find_r_libs()
    if libs:
        env["R_LIBS"] = os.pathsep.join(str(p) for p in libs)
        env["R_LIBS_USER"] = os.pathsep.join(str(p) for p in libs)
    return env


def run_r(script: str | Path, args: list[str] | None = None, *, check: bool = True,
          expr: bool = False) -> subprocess.CompletedProcess:
    """Run an R script file (or an expression if expr=True). Raises RuntimeError with stderr on failure."""
    cmd = [str(find_rscript()), "--vanilla"]
    cmd += ["-e", str(script)] if expr else [str(script)]
    cmd += [str(a) for a in (args or [])]
    cp = subprocess.run(cmd, env=r_env(), capture_output=True, text=True)
    if check and cp.returncode != 0:
        raise RuntimeError(f"R failed (exit {cp.returncode}): {' '.join(cmd)}\n--- stderr ---\n{cp.stderr}\n--- stdout ---\n{cp.stdout}")
    return cp


def _check() -> int:
    rs = find_rscript()
    print(f"Rscript: {rs}")
    print("libs:", *[f"  {p}" for p in find_r_libs(rs)], sep="\n")
    code = (
        "cat(R.version.string, '\\n');"
        "for (p in c('lme4','lmerTest','emmeans','pbkrtest')) {"
        " ok <- suppressWarnings(suppressMessages(requireNamespace(p, quietly=TRUE)));"
        " cat(sprintf('%-9s %s %s\\n', p, if (ok) 'OK' else 'MISSING', if (ok) as.character(packageVersion(p)) else ''))}"
    )
    cp = run_r(code, expr=True, check=False)
    print(cp.stdout, cp.stderr, sep="")
    return 0 if (cp.returncode == 0 and "MISSING" not in cp.stdout) else 1


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(_check())
    print(__doc__)
