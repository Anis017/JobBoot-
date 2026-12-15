"""
Mini load-test local (sans k6) : utilisateurs concurrents sur /api/jobs + /api/auth/me.

Usage (serveur lancé sur :8000) :
    python loadtest/quick_load.py [--workers 10] [--requests 10]

Crée/s connecte l'utilisateur loadtest@example.com sur la base locale.
Total de requêtes volontairement < rate-limit par défaut (120/min/IP) :
10 workers x 10 requêtes = 100. Pour charger davantage, relever
RATE_LIMIT_REQUESTS_PER_MINUTE sur l'instance testée.
"""

import argparse
import asyncio
import statistics
import time

import httpx

BASE_URL = "http://localhost:8000"
EMAIL = "loadtest@example.com"
PASSWORD = "LoadTest123!"


async def get_token(client: httpx.AsyncClient) -> str:
    r = await client.post(
        "/api/auth/register",
        json={"email": EMAIL, "password": PASSWORD, "full_name": "Load Test", "preferred_lang": "fr"},
    )
    if r.status_code == 201:
        return r.json()["access_token"]
    r = await client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    r.raise_for_status()
    return r.json()["access_token"]


async def worker(client: httpx.AsyncClient, headers: dict, n: int, latencies: list[float], errors: list[str]) -> None:
    for i in range(n):
        path = "/api/jobs?limit=100&offset=0" if i % 2 == 0 else "/api/auth/me"
        start = time.perf_counter()
        try:
            resp = await client.get(path, headers=headers)
            latencies.append((time.perf_counter() - start) * 1000)
            if resp.status_code != 200:
                errors.append(f"{path} -> {resp.status_code}")
        except Exception as exc:  # réseau fermé, timeout…
            errors.append(f"{path} -> {exc!r}")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--requests", type=int, default=10, help="requêtes par worker")
    args = parser.parse_args()

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        token = await get_token(client)
        headers = {"Authorization": f"Bearer {token}"}
        latencies: list[float] = []
        errors: list[str] = []
        start = time.perf_counter()
        await asyncio.gather(
            *[worker(client, headers, args.requests, latencies, errors) for _ in range(args.workers)]
        )
        elapsed = time.perf_counter() - start

    if not latencies:
        print("Aucune requête réussie. Erreurs:", errors[:5])
        return
    latencies.sort()
    total = args.workers * args.requests
    print(f"Workers: {args.workers} | Requêtes: {total} | Durée: {elapsed:.2f}s | RPS: {total / elapsed:.1f}")
    print(f"Erreurs: {len(errors)}")
    for label, pct in [("p50", 50), ("p95", 95), ("p99", 99)]:
        idx = min(len(latencies) - 1, int(len(latencies) * pct / 100))
        print(f"{label}: {latencies[idx]:.1f} ms")
    print(f"max: {latencies[-1]:.1f} ms | moyenne: {statistics.mean(latencies):.1f} ms")
    if errors:
        print("Premières erreurs:", errors[:5])


if __name__ == "__main__":
    asyncio.run(main())
