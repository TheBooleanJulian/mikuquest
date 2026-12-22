"""Runs the web app and, when BOT_ENABLED=1, the Telegram bot in one container.

If either stops, both stop and the container exits; the Worker's one-minute cron starts it again.
"""
import os
import signal
import subprocess
import sys
import time

commands = [[sys.executable, "-m", "uvicorn", "web.app:app", "--host", "0.0.0.0", "--port", os.environ.get("PORT", "8080"),
             "--proxy-headers", "--no-access-log"]]
# Only the Worker can reach the container, and it sets X-Forwarded-Proto itself.
os.environ.setdefault("FORWARDED_ALLOW_IPS", "*")
if os.environ.get("BOT_ENABLED") == "1":
    commands.append([sys.executable, "bot.py"])
else:
    print("BOT_ENABLED is not 1: web app only", flush=True)

stopping = False


def stop(*_):
    global stopping
    stopping = True


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
processes = [subprocess.Popen(c) for c in commands]
while not stopping and all(p.poll() is None for p in processes):
    time.sleep(0.5)
for p in processes:
    if p.poll() is None:
        p.terminate()
for p in processes:
    try:
        p.wait(timeout=8)
    except subprocess.TimeoutExpired:
        p.kill()
sys.exit(0 if stopping else 1)
