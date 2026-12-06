"""
Automated Standalone Binary Builder.
Compiles CustomCalculator.exe using PyInstaller and automatically distributes
a copy into release_binaries/v<version>/CustomCalculator.exe and dist/.

Usage:
    python scripts/build_release.py
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from src.version import APP_VERSION


def build_release() -> bool:
    project_root = Path(__file__).resolve().parent.parent
    os.chdir(project_root)

    print(f"=== Building Standalone Executable for v{APP_VERSION} ===")

    cmd = [
        "pyinstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onefile",
        "--name", "CustomCalculator",
        "--icon", "assets/icons/app_icon.ico",
        "--add-data", "assets;assets",
        "main.py"
    ]

    result = subprocess.run(cmd)
    if result.returncode != 0:
        print(f"Build failed with exit code {result.returncode}")
        return False

    built_exe = project_root / "dist" / "CustomCalculator.exe"
    if not built_exe.exists():
        print("dist/CustomCalculator.exe was not created!")
        return False

    # Target folders in release_binaries: release_binaries/v<major>/v<semver>/
    parts = APP_VERSION.lstrip("v").split(".")
    major = parts[0] if parts else "0"
    target_dir = project_root / "release_binaries" / f"v{major}" / f"v{APP_VERSION}"
    target_dir.mkdir(parents=True, exist_ok=True)
    dest_exe = target_dir / "CustomCalculator.exe"
    shutil.copy2(built_exe, dest_exe)
    print(f"Copied release binary to: {dest_exe} ({dest_exe.stat().st_size // (1024 * 1024)} MB)")

    print(f"=== Successfully built and distributed release v{APP_VERSION} ===")
    return True


if __name__ == "__main__":
    success = build_release()
    sys.exit(0 if success else 1)
