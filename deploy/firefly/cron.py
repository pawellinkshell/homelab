"""Call the Firefly III cron endpoint once a day at 03:00 local time (HOM-124).

Standard library only. The token comes from CRON_TOKEN and is never logged.
"""
import datetime
import os
import time
import urllib.request

URL = "http://app:8080/api/v1/cron/"
RUN_AT_HOUR = 3
ATTEMPTS = 4
RETRY_SECONDS = 600


def seconds_until_next_run(now: datetime.datetime) -> float:
    nxt = now.replace(hour=RUN_AT_HOUR, minute=0, second=0, microsecond=0)
    if nxt <= now:
        nxt += datetime.timedelta(days=1)
    return (nxt - now).total_seconds()


def run_once(token: str) -> bool:
    """One call. Never raises; the token is kept out of the log."""
    stamp = f"{datetime.datetime.now():%F %T}"
    try:
        with urllib.request.urlopen(URL + token, timeout=120) as resp:
            print(f"{stamp} cron: HTTP {resp.status}", flush=True)
            return True
    except Exception as exc:
        text = f"{type(exc).__name__}: {exc}".replace(token, "***")
        print(f"{stamp} cron: ERROR {text}", flush=True)
        return False


def run_with_retry(token: str, sleep=time.sleep) -> bool:
    """Retry while the app is down (restart, backup window)."""
    for attempt in range(ATTEMPTS):
        if run_once(token):
            return True
        if attempt < ATTEMPTS - 1:
            sleep(RETRY_SECONDS)
    return False


def main() -> None:
    token = os.environ["CRON_TOKEN"]
    while True:
        time.sleep(seconds_until_next_run(datetime.datetime.now()))
        run_with_retry(token)


if __name__ == "__main__":
    main()
