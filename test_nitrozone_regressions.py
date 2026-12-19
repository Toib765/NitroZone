"""Run the original 12 regression checks from the project root."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).parent / "tests" / "test_nitrozone_regressions.py"), run_name="__main__")
