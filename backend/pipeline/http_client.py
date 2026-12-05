"""Polite HTTP client with retries, robots.txt checking, per-host pacing, and disk cache."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests

USER_AGENT = "FounderReachBot/0.1 (Educational Assignment; +https://github.com/founderreach-local)"
DEFAULT_CACHE_DIR = Path("data/cache")


@dataclass
class FetchResult:
    url: str
    final_url: str
    status_code: int
    text: str
    retrieved_at: str
    from_cache: bool = False
    error: str | None = None
    blocked_by_robots: bool = False

    @property
    def ok(self) -> bool:
        return self.error is None and not self.blocked_by_robots and 200 <= self.status_code < 300


class PoliteHttpClient:
    """Rate-limited, robots.txt-respecting HTTP client with retry and caching."""

    def __init__(
        self,
        *,
        timeout: float = 15.0,
        max_retries: int = 3,
        min_delay_per_host: float = 0.25,
        use_cache: bool = True,
        cache_dir: Path | str = DEFAULT_CACHE_DIR,
        respect_robots: bool = True,
    ) -> None:
        self.timeout = timeout
        self.max_retries = max_retries
        self.min_delay_per_host = min_delay_per_host
        self.use_cache = use_cache
        self.cache_dir = Path(cache_dir)
        self.respect_robots = respect_robots
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
        )
        self._last_host_request: dict[str, float] = {}
        self._robots_cache: dict[str, RobotFileParser | None] = {}

    def _cache_path(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def _read_cache(self, url: str) -> FetchResult | None:
        if not self.use_cache:
            return None
        path = self._cache_path(url)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            return FetchResult(
                url=payload["url"],
                final_url=payload["final_url"],
                status_code=payload["status_code"],
                text=payload["text"],
                retrieved_at=payload["retrieved_at"],
                from_cache=True,
                error=payload.get("error"),
                blocked_by_robots=payload.get("blocked_by_robots", False),
            )
        except (OSError, KeyError, json.JSONDecodeError):
            return None

    def _write_cache(self, result: FetchResult) -> None:
        if not self.use_cache:
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path = self._cache_path(result.url)
        payload = {
            "url": result.url,
            "final_url": result.final_url,
            "status_code": result.status_code,
            "text": result.text,
            "retrieved_at": result.retrieved_at,
            "error": result.error,
            "blocked_by_robots": result.blocked_by_robots,
        }
        try:
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def _throttle(self, host: str) -> None:
        last = self._last_host_request.get(host)
        if last is not None:
            elapsed = time.monotonic() - last
            if elapsed < self.min_delay_per_host:
                time.sleep(self.min_delay_per_host - elapsed)
        self._last_host_request[host] = time.monotonic()

    def _can_fetch(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return False
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots_cache:
            rp = RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            try:
                self._throttle(parsed.netloc)
                resp = self.session.get(robots_url, timeout=min(self.timeout, 6.0))
                if resp.status_code == 200 and resp.text:
                    rp.parse(resp.text.splitlines())
                    self._robots_cache[origin] = rp
                else:
                    self._robots_cache[origin] = None
            except requests.RequestException:
                self._robots_cache[origin] = None

        rp = self._robots_cache[origin]
        if rp is None:
            return True
        try:
            return rp.can_fetch(USER_AGENT, url)
        except Exception:
            return True

    def get(
        self,
        url: str,
        *,
        retrieved_at_fn,
        check_robots: bool = True,
        timeout: float | None = None,
    ) -> FetchResult:
        """Fetch a URL politely with optional caching, robots.txt check, and retries."""
        cached = self._read_cache(url)
        if cached is not None:
            return cached

        if check_robots and not self._can_fetch(url):
            res = FetchResult(
                url=url,
                final_url=url,
                status_code=0,
                text="",
                retrieved_at=retrieved_at_fn(),
                blocked_by_robots=True,
                error="Disallowed by robots.txt",
            )
            self._write_cache(res)
            return res

        parsed = urlparse(url)
        host = parsed.netloc
        req_timeout = timeout or self.timeout
        last_error: str | None = None
        last_status = 0

        for attempt in range(self.max_retries):
            try:
                self._throttle(host)
                resp = self.session.get(url, timeout=req_timeout, allow_redirects=True)
                last_status = resp.status_code
                if resp.status_code in (429, 500, 502, 503, 504) and attempt + 1 < self.max_retries:
                    backoff = min(2.0 ** attempt, 6.0)
                    time.sleep(backoff)
                    continue
                res = FetchResult(
                    url=url,
                    final_url=resp.url,
                    status_code=resp.status_code,
                    text=resp.text if resp.status_code < 400 else "",
                    retrieved_at=retrieved_at_fn(),
                    error=None if 200 <= resp.status_code < 300 else f"HTTP {resp.status_code}",
                )
                # Cache successful responses and deterministic 4xx failures (not 429/5xx)
                if resp.status_code < 500 and resp.status_code != 429:
                    self._write_cache(res)
                return res
            except requests.RequestException as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt + 1 < self.max_retries:
                    time.sleep(min(1.5 * (attempt + 1), 4.0))

        return FetchResult(
            url=url,
            final_url=url,
            status_code=last_status,
            text="",
            retrieved_at=retrieved_at_fn(),
            error=last_error or "Request failed",
        )
