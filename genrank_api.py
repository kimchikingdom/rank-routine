#!/usr/bin/env python3
"""GenRank.com API v2 클라이언트 — 랭크 루틴의 데이터 수집 단일 소스.

이 파일은 저장소 **최상위(root)** 에 있으며, 랭크 루틴이 GenRank.com API v2
(`https://www.genrank.com/api/v2`)를 실제로 호출하는 코드입니다.

  - 인증: 환경변수 `GENRANK_API_KEY` → `Authorization: Bearer $GENRANK_API_KEY`
          키는 코드·저장소·스냅샷·로그 어디에도 적지 않습니다.
  - 응답 캐시: `data/raw/` 에 요청별 JSON 을 저장해 한 주 동안 재사용
  - 분당 제한: 기본 29 요청/분 (GenRank 한도 30/분에 여유)
  - 재시도: 네트워크 오류·타임아웃·429·5xx 에 지수 백오프 (Retry-After 존중)
  - 오류 처리: 401/403 은 `GenRankAuthError`, 빈 응답은 `GenRankEmptyResultError`
  - 스냅샷: `write_snapshot()` / `read_snapshot()` 로 `data/snapshot.json` 원자적 저장·검증

직접 실행 예:
    export GENRANK_API_KEY=...
    python genrank_api.py --check           # GET /models 로 연결 확인
    python genrank_api.py --path /models    # 응답 JSON 출력
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable

import requests

API_BASE = "https://www.genrank.com/api/v2"
USER_AGENT = "rank-routine-builder/1.0 (https://github.com/kimchikingdom/rank-routine)"
DEFAULT_TIMEOUT = 30.0
MAX_PER_MINUTE = 29  # GenRank 한도 30/분 — 여유를 두고 지킨다
MAX_RETRIES = 4
BACKOFF_BASE = 2.0
ROOT = Path(__file__).resolve().parent
DEFAULT_CACHE_DIR = ROOT / "data" / "raw"
DEFAULT_SNAPSHOT_PATH = ROOT / "data" / "snapshot.json"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class GenRankAPIError(RuntimeError):
    """GenRank API 호출이 실패했을 때의 공통 오류."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class GenRankAuthError(GenRankAPIError):
    """API 키가 없거나 401/403 으로 거부된 경우."""


class GenRankRateLimitError(GenRankAPIError):
    """재시도 뒤에도 429/5xx 가 계속된 경우."""


class GenRankEmptyResultError(GenRankAPIError):
    """응답 본문이나 스냅샷이 비어 있을 때."""


def cache_path_for(cache_dir: Path, path: str, params: dict[str, Any] | None = None) -> Path:
    """요청 경로+파라미터를 고정 해시로 바꾼 캐시 파일 경로."""
    sig = path + "?" + "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
    return Path(cache_dir) / (hashlib.sha256(sig.encode("utf-8")).hexdigest()[:16] + ".json")


def _retry_after_seconds(response: Any, attempt: int, backoff_base: float) -> float:
    raw = (getattr(response, "headers", None) or {}).get("Retry-After")
    try:
        wait = float(raw) if raw else backoff_base * (2 ** attempt)
    except (TypeError, ValueError):
        wait = backoff_base * (2 ** attempt)
    return min(max(wait, 1.0), 90.0)


class GenRankClient:
    """GenRank.com API v2 호출기 (캐시·제한·재시도·오류 처리를 한 곳에 모음)."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str = API_BASE,
        timeout: float = DEFAULT_TIMEOUT,
        max_per_minute: int = MAX_PER_MINUTE,
        max_retries: int = MAX_RETRIES,
        backoff_base: float = BACKOFF_BASE,
        cache_dir: Path | str | None = DEFAULT_CACHE_DIR,
        refresh: bool = False,
        session: Any = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.time,
        user_agent: str = USER_AGENT,
    ) -> None:
        key = (api_key if api_key is not None else os.environ.get("GENRANK_API_KEY", "")).strip()
        if not key:
            raise GenRankAuthError(
                "GENRANK_API_KEY 환경변수가 비어 있습니다. "
                "키는 환경변수로만 넘기고 코드·저장소에는 적지 않습니다."
            )
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_per_minute = max_per_minute
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.refresh = refresh
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self._sleep = sleep
        self._clock = clock
        self.session = session if session is not None else requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {key}",
                "User-Agent": user_agent,
                "Accept": "application/json",
            }
        )
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.calls = 0
        self.cached = 0
        self.recent: list[float] = []

    # ── 내부 ──────────────────────────────────────────────────────────
    def _throttle(self) -> None:
        """분당 한도(max_per_minute)를 넘지 않도록 창을 비운다."""
        now = self._clock()
        self.recent = [t for t in self.recent if now - t < 60.0]
        if len(self.recent) >= self.max_per_minute:
            wait = 60.0 - (now - self.recent[0]) + 0.5
            if wait > 0:
                self._sleep(wait)
            now = self._clock()
            self.recent = [t for t in self.recent if now - t < 60.0]

    def _read_cache(self, path: str, params: dict[str, Any] | None) -> dict[str, Any] | None:
        if self.cache_dir is None or self.refresh:
            return None
        fp = cache_path_for(self.cache_dir, path, params)
        if not fp.exists():
            return None
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and data else None

    def _write_cache(self, path: str, params: dict[str, Any] | None, data: dict[str, Any]) -> None:
        if self.cache_dir is None:
            return
        fp = cache_path_for(self.cache_dir, path, params)
        fp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    # ── 공개 호출 ──────────────────────────────────────────────────────
    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """`GET {base_url}{path}` — 캐시 → 호출 → 재시도 → 오류 변환."""
        if not path.startswith("/"):
            raise ValueError(f"API 경로는 '/' 로 시작해야 합니다: {path!r}")

        cached = self._read_cache(path, params)
        if cached is not None:
            self.cached += 1
            return cached

        url = f"{self.base_url}{path}"
        last_error: GenRankAPIError | None = None
        for attempt in range(self.max_retries):
            self._throttle()
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
            except requests.Timeout as exc:
                last_error = GenRankAPIError(f"GenRank API 시간 초과({self.timeout:.0f}s): {path}")
                if attempt < self.max_retries - 1:
                    wait = self.backoff_base * (2 ** attempt)
                    print(f"  · 시간 초과 — {wait:.0f}s 뒤 재시도 ({path})", flush=True)
                    self._sleep(wait)
                    continue
                raise last_error from exc
            except requests.RequestException as exc:
                last_error = GenRankAPIError(f"GenRank API 네트워크 오류({exc.__class__.__name__}): {path}")
                if attempt < self.max_retries - 1:
                    wait = self.backoff_base * (2 ** attempt)
                    print(f"  · 네트워크 오류({exc.__class__.__name__}) — {wait:.0f}s 뒤 재시도", flush=True)
                    self._sleep(wait)
                    continue
                raise last_error from exc

            self.calls += 1
            self.recent.append(self._clock())
            status = response.status_code

            if status == 200:
                try:
                    data = response.json()
                except ValueError as exc:
                    raise GenRankAPIError(f"GenRank API 응답을 JSON 으로 읽지 못했습니다 ({path})", status=200) from exc
                if not isinstance(data, dict) or not data:
                    raise GenRankEmptyResultError(f"GenRank API가 빈 응답을 보냈습니다 ({path})", status=200)
                self._write_cache(path, params, data)
                return data

            if status in (401, 403):
                raise GenRankAuthError(
                    f"GenRank API 인증 오류(HTTP {status}) — GENRANK_API_KEY 값과 권한을 확인하세요 ({path}).",
                    status=status,
                )

            if status in RETRYABLE_STATUS:
                last_error = GenRankRateLimitError(
                    f"GenRank API가 잠시 쉬라고 답했습니다(HTTP {status}): {path}", status=status
                )
                if attempt < self.max_retries - 1:
                    wait = _retry_after_seconds(response, attempt, self.backoff_base)
                    print(f"  · HTTP {status} — {wait:.0f}s 뒤 재시도 ({path})", flush=True)
                    self._sleep(wait)
                    continue
                raise last_error

            body = (getattr(response, "text", "") or "")[:200]
            if status == 404:
                raise GenRankAPIError(f"GenRank API에 없는 경로입니다(HTTP 404): {path} {params or ''}", status=404)
            raise GenRankAPIError(f"GenRank API 오류 HTTP {status}: {path} {body}", status=status)

        raise last_error or GenRankAPIError(f"GenRank API 요청에 실패했습니다: {path}")


# ── 스냅샷 저장·읽기 ────────────────────────────────────────────────────
def write_snapshot(snapshot: dict[str, Any], path: Path | str = DEFAULT_SNAPSHOT_PATH) -> Path:
    """스냅샷을 검사한 뒤 임시 파일에 쓰고 원자적으로 바꿔 끼운다."""
    if not isinstance(snapshot, dict) or not snapshot.get("categories"):
        raise GenRankEmptyResultError("저장할 스냅샷이 비어 있습니다 (categories 없음).")
    if not snapshot.get("week_start"):
        raise GenRankEmptyResultError("저장할 스냅샷에 week_start 가 없습니다.")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(target)
    return target


def read_snapshot(path: Path | str = DEFAULT_SNAPSHOT_PATH) -> dict[str, Any]:
    """저장해 둔 스냅샷을 읽는다. 없거나 비어 있으면 GenRankEmptyResultError."""
    target = Path(path)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise GenRankEmptyResultError(f"스냅샷 파일이 없습니다: {target}") from exc
    except (OSError, ValueError) as exc:
        raise GenRankEmptyResultError(f"스냅샷을 읽지 못했습니다({exc.__class__.__name__}): {target}") from exc
    if not isinstance(data, dict) or not data.get("categories"):
        raise GenRankEmptyResultError(f"스냅샷이 비어 있습니다: {target}")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GenRank.com API v2 호출 확인")
    parser.add_argument("--path", default="/models", help="호출할 API 경로 (예: /categories/products-food-coffee/rankings)")
    parser.add_argument("--params", default=None, help='JSON 파라미터 (예: \'{"language":"ko","limit":10}\')')
    parser.add_argument("--refresh", action="store_true", help="캐시를 무시하고 새로 읽는다")
    parser.add_argument("--check", action="store_true", help="GET /models 로 연결·인증만 확인")
    args = parser.parse_args(argv)
    params = json.loads(args.params) if args.params else {"language": "ko"}
    try:
        client = GenRankClient(refresh=args.refresh)
        data = client.get("/models" if args.check else args.path, params)
    except GenRankAPIError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1
    if args.check:
        names = [m.get("name") for m in data.get("models", []) if m.get("name")]
        print(f"연결 성공 — AI 패널 {len(names)}곳: {', '.join(names)}")
    else:
        print(json.dumps(data, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
