"""The record of a public player: the branch ``player`` of a fork, read and written through GitHub's API.

Pushing to it is all it takes to be in the race, and GitHub keeps the time of every push, which the owner of the
fork cannot change. Nothing of it is kept on the computer that answers.
"""

from __future__ import annotations

import http.client
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from futu_algo.i18n import MESSAGES, t
from futu_algo.race.account import opening
from futu_algo.race.brain import Brain, Question
from futu_algo.race.entry import Entry, enter
from futu_algo.race.player import RaceError, _words, clean
from futu_algo.review.table import PriceTables

API = "https://api.github.com"
MAIN = "billpwchan/futu_algo"
BRANCH = "player"
PAGE = "https://billpwchan.github.io/futu_algo/race/"
KIT = f"https://github.com/{MAIN}/blob/master/race"
MOST_BYTES = 50_000_000
LONGEST_FILE = 200_000
README = f"""# A player in the race against Do Nothing

Each folder has what this player ordered for one session in New York, before it opened. A session without a folder changed nothing.

The standing: {PAGE}
How to enter: {KIT}/README.md
"""


class GitHubError(RaceError):
    def __init__(self, status: int, said: str) -> None:
        super().__init__(f"GitHub: {status or ''} {said}".replace("  ", " "))
        self.status = status


class _SameHost(urllib.request.HTTPRedirectHandler):
    """Archives come from another host, which has no use for the token."""

    def redirect_request(self, req: urllib.request.Request, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> urllib.request.Request | None:
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new and urlsplit(newurl)[:2] != urlsplit(req.full_url)[:2]:
            new.remove_header("Authorization")
        return new


class Fork:
    def __init__(self, repo: str, token: str, *, branch: str = BRANCH, api: str = API, sleep: Callable[[float], None] = time.sleep) -> None:
        self.repo = repo
        self.branch = branch
        self._token = token
        self._api = api
        self._sleep = sleep

    def raw(self, method: str, path: str, body: Any = None) -> bytes:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "futu-algo",
                   "Authorization": f"Bearer {self._token}"}
        data = None if body is None else json.dumps(body).encode()
        for wait in (2.0, 6.0, None):
            try:
                req = urllib.request.Request(self._api + path, data=data, headers=headers, method=method)
                with urllib.request.build_opener(_SameHost).open(req, timeout=60) as r:
                    return bytes(r.read(MOST_BYTES))
            except urllib.error.HTTPError as exc:
                try:
                    with exc:
                        said = json.loads(exc.read(LONGEST_FILE))["message"]
                except (OSError, ValueError, LookupError, TypeError):
                    said = exc.reason
                error = GitHubError(exc.code, clean(said, 200))
            except (OSError, http.client.HTTPException) as exc:
                error = GitHubError(0, clean(exc, 200))
            if wait is None or 0 < error.status < 500:
                raise error
            self._sleep(wait)
        raise AssertionError

    def send(self, method: str, path: str, body: Any = None) -> Any:
        return json.loads(self.raw(method, path, body) or b"null")

    def _repo(self, method: str, path: str, body: Any = None) -> Any:
        return self.send(method, f"/repos/{self.repo}/{path}", body)

    def head(self) -> str | None:
        """The commit the branch is at, or None when there is no such branch."""
        try:
            return str(self._repo("GET", f"git/ref/heads/{self.branch}")["object"]["sha"])
        except GitHubError as exc:
            if exc.status == 404:
                return None
            raise

    def read(self, folder: Path) -> str | None:
        """Put the answers so far into ``folder``, and say which commit they are from."""
        head = self.head()
        if head is None:
            return None
        archive = self.raw("GET", f"/repos/{self.repo}/tarball/{head}")
        # Only files of the form we write are taken, under names of our own making.
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
            for member in tar:
                found = re.fullmatch(r"[^/]+/([\w-]+)/(\d{4}-\d\d-\d\d)/orders\.json", member.name, re.ASCII)
                if found and member.isreg() and member.size <= LONGEST_FILE and (f := tar.extractfile(member)):
                    d = _answer(found[2], f.read())
                    if d is not None:
                        path = folder / found[1] / found[2] / "orders.json"
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        return head

    def add(self, head: str | None, files: Mapping[str, str], message: str) -> bool:
        """One commit on top of ``head``, without force. False when the branch has moved on since."""
        tree: dict[str, Any] = {"tree": [{"path": p, "mode": "100644", "type": "blob", "content": text} for p, text in files.items()]}
        if head:
            tree["base_tree"] = self._repo("GET", f"git/commits/{head}")["tree"]["sha"]
        owner = self.repo.split("/")[0]
        # Said outright, because GitHub would otherwise put the address of the account into a public commit.
        author = {"name": owner, "email": f"{owner}@users.noreply.github.com"}
        commit = self._repo("POST", "git/commits", {"message": message, "tree": self._repo("POST", "git/trees", tree)["sha"],
                                                    "parents": [head] if head else [], "author": author})["sha"]
        try:
            if head:
                self._repo("PATCH", f"git/refs/heads/{self.branch}", {"sha": commit, "force": False})
            else:
                self._repo("POST", "git/refs", {"ref": f"refs/heads/{self.branch}", "sha": commit})
        except GitHubError as exc:
            if exc.status in (409, 422) and self.head() != head:
                return False
            raise
        return True


def _answer(day: str, blob: bytes) -> dict[str, Any] | None:
    """An answer as it was written, or None: its owner may have changed the file by hand."""
    try:
        date.fromisoformat(day)
        d = json.loads(blob)
        orders = [{"side": o["side"], "symbol": clean(o["symbol"], 12), "shares": int(o["shares"]), "why": _words(o.get("why"))} for o in d["orders"]]
        refused = [{"side": clean(o["side"], 8), "symbol": clean(o["symbol"], 12), "shares": int(o["shares"]), "rule": o["rule"]}
                   for o in d.get("refused") or [] if f"race.rule.{o['rule']}" in MESSAGES]
    except (ValueError, LookupError, TypeError, AttributeError, OverflowError, RecursionError):
        return None
    if any(o["side"] not in ("buy", "sell") or o["shares"] <= 0 for o in orders):
        return None
    return {"orders": orders, "note": _words(d.get("note")), "refused": refused}


# --------------------------------------------------------------------------- whose fork


def find(env: Mapping[str, str] | None = None, *, api: str = API, token: Callable[[], str] | None = None,
         sleep: Callable[[float], None] = time.sleep) -> Fork:
    """The player's fork: the repository a workflow runs in, or the one of whoever is signed in to ``gh``, made if there is none."""
    env = os.environ if env is None else env
    if env.get("GITHUB_ACTIONS") == "true":
        fork = Fork(env.get("GITHUB_REPOSITORY", ""), env.get("GITHUB_TOKEN", ""), api=api, sleep=sleep)
        if not fork.repo or not fork._token:
            raise RaceError(t("race.no_token"))
    else:
        fork = Fork("", (token or _gh)(), api=api, sleep=sleep)
        fork.repo = f"{fork.send('GET', '/user')['login']}/{MAIN.split('/')[1]}"
    if fork.repo.lower() == MAIN:
        raise RaceError(t("race.main", repo=MAIN))
    try:
        d = fork.send("GET", f"/repos/{fork.repo}")
    except GitHubError as exc:
        if exc.status != 404 or env.get("GITHUB_ACTIONS") == "true":
            raise
        d = _made(fork)
    if ((d.get("parent") or {}).get("full_name") or "").lower() != MAIN:
        raise RaceError(t("race.not_fork", repo=fork.repo, main=MAIN))
    fork.repo = d["full_name"]
    return fork


def _gh() -> str:
    try:
        done = subprocess.run(["gh", "auth", "token", "--hostname", "github.com"], capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        done = None
    if done is None or done.returncode or not done.stdout.strip():
        raise RaceError(t("race.no_gh"))
    return done.stdout.strip()


def _made(fork: Fork) -> dict[str, Any]:
    print(t("race.forking", repo=fork.repo), file=sys.stderr)
    d: dict[str, Any] = fork.send("POST", f"/repos/{MAIN}/forks", {"default_branch_only": True})
    # GitHub copies it in the background, and until then it takes no commit.
    for _ in range(20):
        try:
            fork.send("GET", f"/repos/{d['full_name']}/git/ref/heads/{d['default_branch']}")
            return dict(fork.send("GET", f"/repos/{d['full_name']}"))
        except GitHubError as exc:
            if exc.status not in (404, 409):
                raise
            fork._sleep(3)
    raise RaceError(t("race.fork_slow", repo=d["full_name"]))


# --------------------------------------------------------------------------- a session


def enter_public(fork: Fork, brain: Brain, *, again: bool = False, tables: PriceTables | None = None,
                 fetch: Callable[[str], bytes] | None = None, clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> Entry:
    """Answer for the next session on the player's branch, unless it is there already or New York has opened."""
    said: list[tuple[str, str]] = []

    def once(q: Question) -> tuple[str, str]:
        # When somebody else moved the branch the same answer goes on top; the model is not asked twice.
        if not said:
            said.append(brain.answer(q))
        return said[0]

    for _ in range(2):
        with tempfile.TemporaryDirectory(prefix="race-") as tmp:
            head = fork.read(Path(tmp))
            entry = replace(enter(replace(brain, answer=once), name=fork.repo.split("/")[0], file="orders", folder=Path(tmp), tables=tables,
                                  fetch=fetch, now=clock(), again=again, until=opening), repo=fork.repo)
            if not entry.new:
                return entry
            assert entry.folder and entry.session
            path = Path(entry.folder.name) / entry.session.isoformat() / "orders.json"
            files = {path.as_posix(): (Path(tmp) / path).read_text(encoding="utf-8")}
            if head is None:
                files["README.md"] = README
            if clock() >= opening(entry.session):
                raise RaceError(t("race.too_late"))
            if fork.add(head, files, f"Orders for {entry.session.isoformat()}"):
                return entry
    raise RaceError(t("race.moved", repo=fork.repo, branch=fork.branch))
