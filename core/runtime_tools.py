from pathlib import Path
import os


def ensure_runtime_tools_on_path() -> None:
    root_dir = Path(__file__).resolve().parents[1]
    candidate_dirs = (
        root_dir / "tools" / "bin",
        Path.home() / ".local" / "bin",
    )

    current_path = os.environ.get("PATH", "")
    current_parts = [part for part in current_path.split(os.pathsep) if part]
    additions = [str(path) for path in candidate_dirs if path.is_dir() and str(path) not in current_parts]
    if additions:
        os.environ["PATH"] = os.pathsep.join([*additions, current_path] if current_path else additions)
