"""Compatibility wrapper for the packaged Git GPS hook."""
import os
from pathlib import Path
import shutil
import subprocess
import sys


def _load_hook():
    try:
        import repo_router.hook as packaged
    except ImportError:
        source = Path(__file__).resolve().parents[2] / "src"
        if source.is_dir():
            sys.path.insert(0, str(source))
        import repo_router.hook as packaged
    return packaged


def __getattr__(name):
    return getattr(_load_hook(), name)


def main(argv=None):
    if os.environ.get("GIT_GPS_FIXER") == "1":
        return 0
    args = list([] if argv is None else argv)
    try:
        hook_module = _load_hook()
    except ImportError:
            executable = os.environ.get("GIT_GPS_EXECUTABLE") or shutil.which("git-gps")
            if not executable:
                print("Git GPS hook: package and executable unavailable; continuing.", file=sys.stderr)
                return 0
            try:
                result = subprocess.run([executable, "hook", *args], input=sys.stdin.read(),
                                        capture_output=True, text=True, timeout=30)
                if result.stdout:
                    sys.stdout.write(result.stdout)
            except Exception:
                pass
            return 0
    hook_main = hook_module.main
    try:
        return hook_main(args)
    except Exception:
        # A hook must never block the agent turn or expose exception details.
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
