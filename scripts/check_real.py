import os
from pathlib import Path
import subprocess
import sys
from dotenv import load_dotenv

os.chdir(Path(__file__).resolve().parents[1])
load_dotenv()
if os.getenv("ENGINE_MODE", "real") != "real":
    raise SystemExit(
        "ENGINE_MODE=real required. Fixture results cannot verify integration."
    )
if not Path("backend/app/domain/engine.py").is_file():
    raise SystemExit("Missing BOL/1.0 domain/engine.py")
raise SystemExit(
    subprocess.call([sys.executable, "-m", "pytest", "-q", "tests/integration"])
)
