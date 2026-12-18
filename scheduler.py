import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

PROJECT_DIR = Path(__file__).resolve().parent
CHECK_SCRIPT = PROJECT_DIR / "run_own_store.py"
LOG_FILE = PROJECT_DIR / "logs" / "check_log.txt"
RUN_HOUR = 9
RUN_MINUTE = 0


def log(message: str) -> None:
    LOG_FILE.parent.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(f"[{stamp}] {message}\n")
    print(f"[{stamp}] {message}")


def run_check() -> None:
    log("Check started")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run(
        [sys.executable, str(CHECK_SCRIPT)],
        cwd=PROJECT_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    output = (result.stdout + result.stderr).strip()
    log(output if output else "(no output)")
    log(f"Check finished, exit code {result.returncode}")


def main() -> None:
    if "--now" in sys.argv:
        run_check()
        return

    from apscheduler.schedulers.blocking import BlockingScheduler as Scheduler

    scheduler = Scheduler()
    scheduler.add_job(
        run_check,
        CronTrigger(hour=RUN_HOUR, minute=RUN_MINUTE),
        misfire_grace_time=3600,
        coalesce=True,
    )
    log(f"Scheduler started. Check runs daily at {RUN_HOUR:02d}:{RUN_MINUTE:02d}. Press Ctrl+C to stop.")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log("Scheduler stopped.")


if __name__ == "__main__":
    main()
