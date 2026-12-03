"""Cache de 1h para consultas idênticas à Ignav, compartilhado entre usuários (seção 13, item 7).

Guarda o JSON bruto da Ignav no Redis, com chave derivada do corpo da consulta.
Se o Redis estiver fora do ar, a consulta segue sem cache.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any, Mapping

from ..integrations.ignav.client import IgnavClient
from ..integrations.ignav.service import IgnavService

log = logging.getLogger(__name__)


class MemoryCache:
    """Cache em memória (testes e ambiente sem Redis)."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[float, str]] = {}

    def get(self, key: str) -> str | None:
        item = self._data.get(key)
        if not item or item[0] < time.time():
            return None
        return item[1]

    def set(self, key: str, value: str, ttl: int) -> None:
        self._data[key] = (time.time() + ttl, value)


class RedisCache:
    def __init__(self, url: str) -> None:
        import redis  # dependência do celery[redis]

        self._redis = redis.Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2)

    def get(self, key: str) -> str | None:
        try:
            value = self._redis.get(key)
        except Exception:  # noqa: BLE001 - cache nunca derruba a consulta
            log.warning("fare cache indisponível (get)")
            return None
        return value.decode() if value else None

    def set(self, key: str, value: str, ttl: int) -> None:
        try:
            self._redis.setex(key, ttl, value)
        except Exception:  # noqa: BLE001
            log.warning("fare cache indisponível (set)")


class CachingIgnavClient(IgnavClient):
    """IgnavClient que reaproveita respostas de tarifas idênticas e conta o que foi cobrado."""

    def __init__(self, *args: Any, cache: Any = None, ttl: int = 3600, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.cache = cache
        self.ttl = ttl
        self.billed_queries = 0
        self.cached_queries = 0

    def one_way(self, payload: dict) -> dict:
        return self._cached("one_way", payload, super().one_way)

    def round_trip(self, payload: dict) -> dict:
        return self._cached("round_trip", payload, super().round_trip)

    def booking_links(self, payload: dict) -> dict:
        data = super().booking_links(payload)
        self.billed_queries += 1
        return data

    def _cached(self, kind: str, payload: dict, fetch) -> dict:
        key = "fare:" + hashlib.sha256(f"{kind}:{json.dumps(payload, sort_keys=True)}".encode()).hexdigest()
        if self.cache is not None and self.ttl > 0:
            hit = self.cache.get(key)
            if hit:
                self.cached_queries += 1
                data = json.loads(hit)
                data["_from_cache"] = True
                return data
        data = fetch(payload)
        self.billed_queries += 1
        if self.cache is not None and self.ttl > 0 and isinstance(data, dict):
            self.cache.set(key, json.dumps(data), self.ttl)
        return data


_memory_cache = MemoryCache()


def build_monitoring_ignav(config: Mapping[str, Any]) -> tuple[IgnavService, CachingIgnavClient]:
    """Serviço Ignav para uma execução de radar (contadores zerados a cada execução)."""
    ttl = int(config.get("FARE_CACHE_SECONDS") or 0)
    if config.get("TESTING"):
        cache: Any = _memory_cache
    else:
        cache = RedisCache(config.get("REDIS_URL") or "redis://redis:6379/0")
    client = CachingIgnavClient(
        config.get("IGNAV_API_KEY"),
        base_url=config.get("IGNAV_API_BASE_URL") or "https://ignav.com/api",
        timeout=float(config.get("IGNAV_TIMEOUT_SECONDS") or 20),
        cache=cache,
        ttl=ttl,
    )
    return IgnavService(client, market=config.get("IGNAV_MARKET") or "BR"), client
