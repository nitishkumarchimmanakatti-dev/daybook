"""VTU Portal Availability Watcher.

Monitors https://vtuapi.internyet.in/api/v1/auth/login directly via lightweight HTTP.
The instant the migration concludes (HTTP 200), sends an alert to Telegram and
initiates the diary entry submissions.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time
import urllib.request
import urllib.error

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).parent))

from config import get_daybook_dir
from dotenv import load_dotenv

env_file = Path(__file__).parent / ".env"
if env_file.exists():
    load_dotenv(env_file)

from telegram_notifier import send_telegram_message


def check_vtu_portal_status() -> tuple[bool, str]:
    """Check if VTU login is operational without opening a browser."""
    email = os.environ.get("VTU_EMAIL")
    password = os.environ.get("VTU_PASSWORD")
    if not email or not password:
        return False, "VTU credentials not found in .env"

    url = "https://vtuapi.internyet.in/api/v1/auth/login"
    payload = json.dumps({"email": email, "password": password}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                return True, "STABLE_AND_ONLINE"
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        if "ACCOUNT_MIGRATION_IN_PROGRESS" in body:
            return False, "ACCOUNT_MIGRATION_IN_PROGRESS"
        elif e.code == 503:
            return False, "MAINTENANCE_503"
        return False, f"HTTP_{e.code}: {body[:100]}"
    except Exception as err:
        return False, f"CONNECTION_ERROR: {err}"

    return False, "UNKNOWN"


def watch_and_notify_when_stable(interval_seconds: int = 180, max_checks: int = 120) -> None:
    """Poll every few minutes; notify Telegram the exact moment the portal is stable."""
    print("👀 Starting VTU Portal Watcher...")
    for i in range(max_checks):
        is_online, status = check_vtu_portal_status()
        print(f"[{time.strftime('%H:%M:%S')}] Check #{i+1}: {status}")

        if is_online:
            # 1. Alert user on Telegram
            alert_msg = (
                "🟢 <b>VTU Portal is Now STABLE & ONLINE!</b>\n\n"
                "The VTU database account migration has completed successfully.\n"
                "The system is now proceeding to submit your final internship diary entries (Days 117–120)."
            )
            send_telegram_message(alert_msg)
            print("🚀 Portal is online! Alert sent to Telegram.")

            # 2. Trigger diary entry submission
            try:
                from vtu_automation import enter_vtu_diary
                enter_vtu_diary(headless=True, dry_run=False)
            except Exception as e:
                print(f"Error submitting diary: {e}")
            return

        time.sleep(interval_seconds)


if __name__ == "__main__":
    is_online, status = check_vtu_portal_status()
    print(f"Immediate status: {status}")
