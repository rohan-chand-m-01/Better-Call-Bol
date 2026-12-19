import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    sys.path.insert(0, str(root))
    load_dotenv()
    if "--fixture" in sys.argv:
        os.environ.update(ENGINE_MODE="fixture", VOICE_MODE="off")
    if not os.getenv("PRESENTER_TOKEN"):
        os.environ["PRESENTER_TOKEN"] = secrets.token_urlsafe(20)
        print("Local operator token", os.environ["PRESENTER_TOKEN"], flush=True)
    if "--skip-build" not in sys.argv:
        npm = shutil.which("npm")
        if not Path("frontend/node_modules").is_dir():
            subprocess.check_call([npm, "ci"], cwd="frontend")
        subprocess.check_call([npm, "run", "build"], cwd="frontend")
    uvicorn.run(
        "backend.app.main:app",
        host="127.0.0.1",
        port=int(os.getenv("PORT", "8000")),
        access_log=False,
    )
