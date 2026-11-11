"""Call the Firefly III cron endpoint once a day at 03:00 local time (HOM-124).

Standard library only. The token comes from CRON_TOKEN and is never logged.
"""
import datetime
import os
import time
import urllib.request

URL = "http://app:8080/api/v1/cron/"
RUN_AT_HOUR = 3


def seconds_until_next_run(now: datetime.datetime) -> float:
    nxt = now.replace(hour=RUN_AT_HOUR, minute=0, second=0, microsecond=0)
    if nxt <= now:
        nxt += datetime.timedelta(days=1)
    return (nxt - now).total_seconds()


def run_once(token: str) -> None:
    try:
        with urllib.request.urlopen(URL + token, timeout=120) as resp:
            print(f"{datetime.datetime.now():%F %T} cron: HTTP {resp.status}", flush=True)
    except Exception as exc:  # keep the loop alive; next try tomorrow
        # str(exc) of urllib errors does not contain the URL, so the token stays out of the log.
        print(f"{datetime.datetime.now():%F %T} cron: BŁĄD {type(exc).__name__}: {exc}", flush=True)


def main() -> None:
    token = os.environ["CRON_TOKEN"]
    while True:
        time.sleep(seconds_until_next_run(datetime.datetime.now()))
        run_once(token)


if __name__ == "__main__":
    main()
