#!/usr/bin/env python3
"""`news-pass`: run the job on the server, with retries, and tell the owner how it went.

    news-pass                 the pass for the latest start time (the timer and boot runs)
    news-pass tests           the source tests (the `news-tests` unit)
    news-pass command ARGS    a `news` command, for the owner
    news-pass command --image NAME@sha256:DIGEST run --dry-run
                              a dry run with an image before it is released
    news-pass command --input FOLDER ARGS
                              the same, with FOLDER readable at /input (for `import`)
    news-pass fallback        the image a third attempt would use

It runs with the server's Python and nothing else, as root, and takes its settings from the
environment. It sends every ping itself, so that a job that was killed is still reported,
and the container that reads websites never has the ping addresses.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from collections import deque
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

UTC = timezone.utc  # `datetime.UTC` needs Python 3.11
IRISH = ZoneInfo("Europe/Dublin")
STARTS = (10, 18)  # o'clock, Irish time; as job/schedule.py
UID = 10710  # the image's user; no other service on the server runs as it
ATTEMPTS = 3
MESSAGE_BYTES = 10_000  # healthchecks.io keeps this much of a ping's body
RESULT_BYTES = 1_000_000
TESTS_FOR = timedelta(hours=3)
TESTS_END = (17, 30)  # Irish time
TESTS_GRACE = 900  # for the job to stop by itself and save
# What the job prints is kept by Docker until the container is removed.
LOG_LIMITS = ("--log-driver", "json-file", "--log-opt", "max-size=10m", "--log-opt", "max-file=2")
BY_DIGEST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:-]*@sha256:[0-9a-f]{64}")
DRY_RUN = ["run", "--dry-run"]  # all that an image not yet released may do
# The commands the job advises. Nothing else from its output becomes the next step.
ADVICE = re.compile(r"run: (news (?:accept-loss|state use state/news-\d{8}T\d{6}Z\.db\.gz))")


class SettingsError(Exception):
    """Nothing was started."""


class Interrupted(BaseException):
    """A signal. Not an Exception, so that no handler on the way out swallows it."""

    def __init__(self, number: int):
        super().__init__(number)
        self.number = number


def say(text: str) -> None:
    print(text, flush=True)


def latest_start(now: datetime) -> datetime:
    """The newest start time, 10:00 or 18:00 Irish time, that has arrived, in UTC."""
    today = now.astimezone(IRISH).date()
    starts = (datetime(day.year, day.month, day.day, hour, tzinfo=IRISH).astimezone(UTC)
              for day in (today - timedelta(days=1), today) for hour in STARTS)
    return max(start for start in starts if start <= now)


def iso(at: datetime) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def tests_limit(now: datetime) -> int:
    """Seconds after which source testing is killed: its own limits, and time to save."""
    local = now.astimezone(IRISH)
    end = local.replace(hour=TESTS_END[0], minute=TESTS_END[1], second=0, microsecond=0)
    left = min(TESTS_FOR, end.astimezone(UTC) - now.astimezone(UTC))
    return int(max(left.total_seconds(), 0)) + TESTS_GRACE


@dataclass(frozen=True)
class Settings:
    mode: str
    image: str
    directory: Path
    env_file: Path
    own_addresses: str
    ping_pass: str
    ping_version: str
    mail_to: str
    mail_from: str
    trial_dir: Path | None
    docker: str
    container: str
    network: str
    firewall: str
    msmtp: str
    start_tests: str
    memory: str
    cpus: str
    pids: str
    tmpfs: str
    attempt_seconds: int
    retry_seconds: int
    tests_seconds: int | None
    secrets: tuple[str, ...]

    @classmethod
    def from_env(cls, env) -> Settings:
        mode = env.get("NEWS_MODE")
        if mode not in ("live", "trial"):
            raise SettingsError(f"NEWS_MODE must be live or trial, not {mode!r}")

        def need(name: str) -> str:
            if not env.get(name):
                raise SettingsError(f"missing setting: {name}")
            return env[name]

        # The trial's checks and the real ones are never both known, so neither can be
        # pinged by the other.
        mine, other = ("PIN_", "PIN_TRIAL_") if mode == "live" else ("PIN_TRIAL_", "PIN_")
        for check in ("PING_PASS_URL", "PING_VERSION_URL"):
            if env.get(other + check):
                raise SettingsError(f"{other + check} must not be set in {mode} mode")

        def number(name: str, default):
            try:
                return int(env[name]) if env.get(name) else default
            except ValueError:
                raise SettingsError(f"{name} is not a whole number") from None

        env_file = Path(need("NEWS_ENV_FILE"))
        secrets = [env.get(mine + "PING_PASS_URL", ""), env.get(mine + "PING_VERSION_URL", "")]
        try:
            lines = env_file.read_text("utf-8").splitlines()
        except OSError as e:
            raise SettingsError(f"NEWS_ENV_FILE cannot be read: {type(e).__name__}") from e
        for line in lines:
            name, _, value = line.strip().partition("=")
            if not name or name.startswith("#"):
                continue
            # A name without "=" hands over this process's own value.
            if "PING" in name or "HEALTHCHECKS" in name or name == "BUNNY_API_KEY":
                raise SettingsError(f"the container must not be given {name}; "
                                    "take it out of NEWS_ENV_FILE")
            if name.endswith("_KEY"):
                secrets.append(value)
        return cls(
            mode=mode, image=need("NEWS_IMAGE"),
            directory=Path(env.get("NEWS_DIR") or "/var/lib/news"), env_file=env_file,
            own_addresses=need("PIN_OWN_ADDRESSES"),
            ping_pass=need(mine + "PING_PASS_URL"), ping_version=need(mine + "PING_VERSION_URL"),
            mail_to=need("NEWS_MAIL_TO"), mail_from=env.get("NEWS_MAIL_FROM", ""),
            trial_dir=Path(need("NEWS_TRIAL_DIR")) if mode == "trial" else None,
            docker=env.get("NEWS_DOCKER") or "docker",
            container=env.get("NEWS_CONTAINER") or "news-job",
            network=env.get("NEWS_NETWORK") or "pinews",
            firewall=env.get("NEWS_FIREWALL") or "/usr/local/sbin/news-firewall",
            msmtp=env.get("NEWS_MSMTP") or "msmtp",
            start_tests=env.get("NEWS_START_TESTS")
            or "systemctl start --no-block news-tests.service",
            memory=env.get("NEWS_MEMORY") or "512m", cpus=env.get("NEWS_CPUS") or "1",
            pids=env.get("NEWS_PIDS") or "256", tmpfs=env.get("NEWS_TMPFS") or "128m",
            attempt_seconds=number("NEWS_ATTEMPT_SECONDS", 1800),
            retry_seconds=number("NEWS_RETRY_SECONDS", 600),
            tests_seconds=number("NEWS_TESTS_SECONDS", None),
            secrets=tuple(sorted((s for s in secrets if s), key=len, reverse=True)))


def ping(url: str, suffix: str, message: str) -> None:
    """A ping that fails changes nothing. The address is never printed."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for tried in range(3):
        try:
            opener.open(urllib.request.Request(
                url.rstrip("/") + suffix, data=message.encode("utf-8", "replace")[:MESSAGE_BYTES]),
                timeout=10).close()
            return
        except Exception as e:
            say(f"ping {suffix or 'success'} failed: {type(e).__name__}")
            if tried < 2:
                time.sleep(2 ** tried)


# -- small files --------------------------------------------------------------------------------


def read_json(path: Path) -> dict:
    """A file of news-pass's own. Missing or damaged is empty, and said."""
    try:
        data = json.loads(path.read_text("utf-8"))
        if isinstance(data, dict):
            return data
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        pass
    say(f"warning: {path} is damaged and is taken as empty")
    return {}


def write_json(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read_result(path: Path, attempt_id: str) -> dict | None:
    """This attempt's result, or None. The job writes the folder, so nothing in it is
    trusted: no link is followed, and only a plain file of a modest size is read."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                return None
            raw = f.read(RESULT_BYTES + 1)
        data = json.loads(raw) if len(raw) <= RESULT_BYTES else None
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or data.get("attempt_id") != attempt_id:
        return None
    return data


def fallback_image(directory: Path, current: str) -> str:
    """The newest recorded good image that is not the current one, or ""."""
    images = read_json(directory / "images.json").get("images", [])
    return next((i for i in images if isinstance(i, str) and i and i != current), "")


@contextlib.contextmanager
def work_lock(directory: Path, holder: str):
    """One container at a time: passes, source tests and owner commands. Waits."""
    directory.mkdir(parents=True, exist_ok=True)
    with open(directory / "work.lock", "a+", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.seek(0)
            say(f"waiting for the lock, held by {lock.read().strip() or 'another command'}")
            fcntl.flock(lock, fcntl.LOCK_EX)
        lock.seek(0)
        lock.truncate()
        lock.write(f"{holder}, process {os.getpid()}")
        lock.flush()
        yield


# -- the run --------------------------------------------------------------------------------


@dataclass
class Attempt:
    good: bool
    already: bool = False  # the start time had its good pass before this attempt
    result: dict | None = None
    error: str = "none"
    log: str = ""


class NewsPass:
    def __init__(self, settings: Settings, clock, sleep):
        self.s, self.clock, self.sleep = settings, clock, sleep
        self.output = settings.directory / "output"

    def clean(self, text: str) -> str:
        for secret in self.s.secrets:
            text = text.replace(secret, "[removed]")
        return text

    # -- messages and mail ------------------------------------------------------------------

    def message(self, start: str, image: str, n: int, done: Attempt) -> str:
        result = done.result or {}
        commit = result.get("image")
        version = f"{image} (commit {commit})" if commit else image
        text = done.error if done.error != "none" else ""
        advised = ADVICE.search(f"{text}\n{done.log}")
        if done.good:
            step = "nothing to do"
        elif advised:
            step = advised[1]
        elif "firewall" in done.error:
            step = f"on the server: {self.s.firewall} check"
        else:
            step = "news report; on the server: journalctl -u news-pass"
        head = self.clean(
            f"start time: {start}\nversion: {version}\nstage: {result.get('stage') or 'none'}\n"
            f"error: {done.error}\nnext: {step}\nattempt {n} of {ATTEMPTS}\n")
        head = head.encode("utf-8", "replace")[:MESSAGE_BYTES]
        room = MESSAGE_BYTES - len(head) - 1
        tail = self.clean(done.log).encode("utf-8", "replace")[-room:] if room > 0 else b""
        return (head + b"\n" + tail).decode("utf-8", "ignore") if tail else head.decode("utf-8", "ignore")

    def send_list(self) -> None:
        """Email the action list when it has changed, at most once a day."""
        path = self.s.directory / "actions.json"
        kept = read_json(path)
        items = kept.get("latest")
        if items is None:
            return
        keys = sorted(item["key"] for item in items)
        today = self.clock().astimezone(IRISH).date().isoformat()
        if keys == kept.get("sent", []) or kept.get("sent_on") == today:
            return
        mail = EmailMessage()
        mail["To"] = self.s.mail_to
        if self.s.mail_from:
            mail["From"] = self.s.mail_from
        trial = "[trial] " if self.s.mode == "trial" else ""
        subject = f"{len(items)} to act on" if items else "nothing needs you"
        mail["Subject"] = f"{trial}News: {subject}"
        lines = [f"needs your action: {len(items) or 'nothing'}"]
        for item in items:
            lines.extend("  " + line for line in item["text"].split("\n"))
        mail.set_content(self.clean("\n".join(lines)) + "\n")
        try:
            sent = subprocess.run([self.s.msmtp, "-t"], input=bytes(mail), timeout=120,
                                  check=False).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            sent = False
        if not sent:
            say("the action list could not be sent; it is tried again after the next run")
            return
        write_json(path, {**kept, "sent": keys, "sent_on": today})

    def keep_list(self, result: dict | None) -> None:
        items = (result or {}).get("actions")
        if not isinstance(items, list):
            return  # this attempt did not get far enough to work one out
        path = self.s.directory / "actions.json"
        items = [{"key": i["key"], "text": i["text"]} for i in items
                 if isinstance(i, dict) and isinstance(i.get("key"), str)
                 and isinstance(i.get("text"), str)]
        write_json(path, {**read_json(path), "latest": items})

    # -- the container -------------------------------------------------------------------------

    def docker(self, *args: str) -> subprocess.CompletedProcess | None:
        try:
            return subprocess.run([self.s.docker, *args], capture_output=True, text=True,
                                  timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None

    def gone(self) -> bool:
        found = self.docker("ps", "-aq", "--filter", f"name=^/{self.s.container}$")
        return found is not None and found.returncode == 0 and not found.stdout.strip()

    def remove(self) -> bool:
        """Kill and remove the job's container. True once Docker says that there is none."""
        for tried in range(10):
            if self.gone():
                return True
            self.docker("kill", self.s.container)
            self.docker("rm", "-f", self.s.container)
            if tried:
                self.sleep(1)  # `--rm` may still be removing it
        return self.gone()

    def firewall_problem(self) -> str | None:
        try:
            if subprocess.run([self.s.firewall, "check"], timeout=60, check=False).returncode == 0:
                return None
        except (OSError, subprocess.TimeoutExpired):
            pass
        return "the firewall rules are not in place, so the job was not started"

    def folder_for_job(self, path: Path) -> None:
        # An earlier job could write the folder that holds this one. A link it left
        # there must not get a folder of the server's changed as root.
        if path.is_symlink():
            raise OSError(f"{path} is a link; remove it")
        path.mkdir(parents=True, exist_ok=True)
        if os.geteuid() == 0:
            os.chown(path, UID, UID, follow_symlinks=False)
        else:
            path.chmod(0o777)

    def docker_run(self, job: list[str], env: dict[str, str], mounts: list[str]) -> list[str]:
        s = self.s
        env = {"PIN_MODE": s.mode, "PIN_OWN_ADDRESSES": s.own_addresses,
               "PIN_WORK_DIR": "/tmp/work",
               "PIN_FALLBACK_IMAGE": fallback_image(s.directory, s.image), **env}
        if s.trial_dir:
            for name in ("state", "publish"):
                self.folder_for_job(s.trial_dir / name)
            env |= {"PIN_STATE_DIR": "/trial/state", "PIN_PUBLISH_DIR": "/trial/publish"}
            mounts = [*mounts, f"{s.trial_dir}:/trial"]
        args = [s.docker, "run", "--rm", "--name", s.container, "--init", "--pull=never",
                *LOG_LIMITS, "--network", s.network, "--memory", s.memory, "--memory-swap", s.memory,
                "--cpus", s.cpus, "--pids-limit", s.pids, "--oom-score-adj", "500",
                "--user", f"{UID}:{UID}", "--read-only", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges",
                "--tmpfs", f"/tmp:rw,noexec,nosuid,nodev,size={s.tmpfs}",
                "--env-file", str(s.env_file)]
        for name, value in env.items():
            args += ["-e", f"{name}={value}"]
        for mount in mounts:
            args += ["-v", mount]
        return args + job

    def container(self, args: list[str], limit: int | None) -> tuple[int | None, str]:
        """Run one container to its end or to `limit` seconds. None: it was stopped.

        `timeout` alone would stop only the Docker client, so the container is killed.
        Its output is passed on, and the end of it returned.
        """
        lines: deque[str] = deque(maxlen=200)
        proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, start_new_session=True)

        def read() -> None:
            while raw := proc.stdout.readline(4096):
                line = raw.decode("utf-8", "replace")
                lines.append(line)
                sys.stdout.write(self.clean(line))
                sys.stdout.flush()

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        code: int | None = None
        try:
            code = proc.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            say(f"not finished after {limit} seconds; killing {self.s.container}")
        finally:
            if proc.poll() is None:  # the limit, or a signal
                self.docker("kill", self.s.container)
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                self.remove()
            reader.join(timeout=5)
        return code, "".join(list(lines))

    # -- an attempt ------------------------------------------------------------------------------

    def attempt(self, start: str, n: int, image: str) -> Attempt:
        if not self.remove():
            return Attempt(False, error=f"the container {self.s.container} cannot be removed")
        if problem := self.firewall_problem():
            return Attempt(False, error=problem)
        # A new folder, so that no earlier result can be taken for this attempt's.
        shutil.rmtree(self.output, ignore_errors=True)
        self.folder_for_job(self.output)
        attempt_id = uuid.uuid4().hex
        args = self.docker_run(
            [image, "run", "--start", start, "--attempt", str(n), "--attempt-id", attempt_id],
            {"PIN_OUTPUT_DIR": "/output"}, [f"{self.output}:/output"])
        say(f"attempt {n} of {ATTEMPTS} for {start} with {image}")
        code, log = self.container(args, self.s.attempt_seconds)
        if not self.remove():
            say(f"warning: the container {self.s.container} is still there")
        result = read_result(self.output / "result.json", attempt_id)
        if result and result.get("finished") is True and result.get("result") in ("good", "already done"):
            return Attempt(True, result["result"] == "already done", result, log=log)
        ended = (f"stopped after {self.s.attempt_seconds} seconds" if code is None
                 else f"the container ended with exit code {code}")
        if result is None:
            error = f"no result; {ended}"
        elif isinstance(failure := result.get("error"), dict):
            error = f"{failure.get('type')}: {failure.get('message')}"
        elif result.get("finished") is not True:
            error = f"the job stopped without finishing; {ended}"
        else:
            error = str(result.get("failed_condition") or "the pass was not good")
            if result.get("detail"):
                error += f" ({result['detail']})"
        return Attempt(False, result=result, error=error, log=log)

    # -- a start time ---------------------------------------------------------------------------

    def record_good(self, start: str, image: str) -> None:
        path = self.s.directory / "images.json"
        images = read_json(path).get("images", [])
        images = [image, *(i for i in images if i != image)][:2]
        write_json(path, {"images": images, "last": {"start": start, "image": image}})

    def attempts(self, start: datetime) -> str:
        """Try `start` up to three times: "good", "failed" or "superseded"."""
        s, start_id = self.s, iso(start)

        def superseded() -> bool:
            return latest_start(self.clock()) != start

        # A catch-up or boot run can fail, storage being down, after the pass of this
        # start time was good. That is logged, and raises no alert.
        last = read_json(s.directory / "images.json").get("last")
        had_good = isinstance(last, dict) and last.get("start") == start_id
        alert = "/log" if had_good else "/fail"

        for n in range(1, ATTEMPTS + 1):
            if n > 1:
                if not superseded():
                    self.sleep(s.retry_seconds)
                if superseded():
                    say(f"a newer start time has arrived; no more attempts for {start_id}")
                    return "superseded"
            previous = fallback_image(s.directory, s.image) if n == ATTEMPTS else ""
            image = previous or s.image
            done = self.attempt(start_id, n, image)
            self.keep_list(done.result)
            text = self.message(start_id, image, n, done)
            if previous:
                ping(s.ping_version, alert, text)
            if not done.good:
                say(f"attempt {n} failed: {self.clean(done.error)}")
                ping(s.ping_pass, alert if n == ATTEMPTS else "/log", text)
                continue
            if not done.already:
                self.record_good(start_id, image)
            if superseded():  # success is only ever for the latest start time
                ping(s.ping_pass, "/log", text)
                return "good"
            ping(s.ping_pass, "", text)
            last = read_json(s.directory / "images.json").get("last")
            if image == s.image and last == {"start": start_id, "image": image}:
                ping(s.ping_version, "", text)
            return "good"
        return "failed"

    def start_source_tests(self, start: datetime) -> None:
        """After the good morning pass, once for each start time."""
        path = self.s.directory / "tests.json"
        if start.astimezone(IRISH).hour != STARTS[0] or read_json(path).get("start") == iso(start):
            return
        try:
            started = subprocess.run(shlex.split(self.s.start_tests), timeout=60,
                                     check=False).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            started = False
        if started:
            write_json(path, {"start": iso(start)})
        else:
            say("the source tests could not be started")

    def run(self) -> int:
        self.s.directory.mkdir(parents=True, exist_ok=True)
        with open(self.s.directory / "pass.lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                say("another news-pass is running; nothing to do")
                return 0
            with work_lock(self.s.directory, "news-pass"):
                while True:
                    start = latest_start(self.clock())
                    outcome = self.attempts(start)
                    if latest_start(self.clock()) == start:
                        break
                self.send_list()
                if outcome == "good":
                    self.start_source_tests(start)
        return 0 if outcome == "good" else 1

    # -- source tests and owner commands -----------------------------------------------------------

    def other(self, job: list[str], holder: str, limit, mounts: tuple[str, ...] = ()) -> int:
        """`limit` gives the seconds, or None, once the wait for the lock is over."""
        with work_lock(self.s.directory, holder):
            if not self.remove():
                say(f"the container {self.s.container} cannot be removed")
                return 1
            if problem := self.firewall_problem():
                say(problem)
                return 1
            code, _ = self.container(self.docker_run([self.s.image, *job], {}, list(mounts)),
                                     limit())
            self.remove()
        return 124 if code is None else code


def _interrupt(number, frame) -> None:
    for caught in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(caught, signal.SIG_IGN)  # let the clean-up finish
    raise Interrupted(number)


def main(argv: list[str] | None = None, env=None, *, clock=lambda: datetime.now(UTC),
         sleep=time.sleep) -> int:
    env = os.environ if env is None else env
    parser = argparse.ArgumentParser(prog="news-pass", description="Run the news job.")
    sub = parser.add_subparsers(dest="what")
    sub.add_parser("tests", help="run the source tests")
    sub.add_parser("fallback", help="print the image a third attempt would use")
    command = sub.add_parser("command", help="run a `news` command")
    command.add_argument("--input", help="a folder of input files, mounted read-only at /input")
    command.add_argument("--image", help="another image, by digest; only for `run --dry-run`")
    command.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        settings = Settings.from_env(env)
    except SettingsError as e:
        say(f"error: {e}")
        url = {"live": env.get("PIN_PING_PASS_URL"),
               "trial": env.get("PIN_TRIAL_PING_PASS_URL")}.get(env.get("NEWS_MODE"))
        if args.what is None and url:
            ping(url, "/fail", f"start time: {iso(latest_start(clock()))}\n"
                          f"news-pass could not start: {e}\nnext: correct its settings")
        return 2
    news = NewsPass(settings, clock, sleep)
    if args.what == "fallback":
        say(fallback_image(settings.directory, settings.image))
        return 0
    if args.what == "command":
        if args.image is not None:
            if args.args != DRY_RUN or args.input or not BY_DIGEST.fullmatch(args.image):
                say("error: --image takes NAME@sha256:DIGEST and only: run --dry-run")
                return 2
            # `other` records nothing, so the record of good images stays as it is.
            news = NewsPass(replace(settings, image=args.image), clock, sleep)
        mounts = ()
        if folder := args.input:
            # Docker would create a missing folder, and ":" would change the mount.
            if not os.path.isabs(folder) or ":" in folder or not os.path.isdir(folder):
                say("error: --input must be the absolute path of a folder, without ':'")
                return 2
            mounts = (f"{folder}:/input:ro",)
        return news.other(args.args, "an owner command: " + " ".join(args.args), lambda: None,
                          mounts)
    if args.what == "tests":
        return news.other(["test-sources", "--due"], "news-pass tests",
                          lambda: settings.tests_seconds or tests_limit(clock()))
    try:
        return news.run()
    except Exception as e:  # a fault here must be heard of at once, like any other
        ping(settings.ping_pass, "/fail", news.clean(
            f"start time: {iso(latest_start(clock()))}\nversion: {settings.image}\n"
            f"stage: news-pass\nerror: {type(e).__name__}: {e}\n"
            "next: on the server: journalctl -u news-pass"))
        raise


if __name__ == "__main__":
    for caught in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(caught, _interrupt)
    try:
        sys.exit(main())
    except Interrupted as e:
        say(f"stopped by signal {e.number}")
        sys.exit(128 + e.number)
