
"""Diagnostic launcher for JARVIS."""

import os
import sys
import runpy
import traceback

folder = os.path.dirname(os.path.abspath(__file__))
log_path = os.path.join(folder, "jarvis_startup.log")

os.chdir(folder)

log = open(log_path, "a", encoding="utf-8", buffering=1)

sys.stdout = log
sys.stderr = log

print("\n========== JARVIS STARTING ==========")

try:
    runpy.run_path(
        os.path.join(folder, "jarvis_voice.py"),
        run_name="__main__"
    )

except BaseException:
    traceback.print_exc()

finally:
    print("========== JARVIS EXITED ==========")
    log.close()
