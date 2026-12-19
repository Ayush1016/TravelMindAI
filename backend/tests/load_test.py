"""Basic async load test measuring P50/P95 latency, throughput, and error rate."""
import asyncio
import statistics
import time
import httpx


BASE_URL = "http://127.0.0.1:8000"
TOTAL_REQUESTS = 100
CONCURRENCY = 10


async def worker(client: httpx.AsyncClient, token: str, queue: asyncio.Queue, latencies: list[float], errors: list[str]):
    headers = {"Authorization": f"Bearer {token}"}
    while not queue.empty():
        idx = await queue.get()
        t0 = time.perf_counter()
        try:
            path = "/health" if idx % 2 == 0 else "/api/trips"
            resp = await client.get(f"{BASE_URL}{path}", headers=headers)
            if resp.status_code >= 400:
                errors.append(f"{path}:{resp.status_code}")
        except Exception as exc:
            errors.append(str(exc))
        finally:
            latencies.append((time.perf_counter() - t0) * 1000.0)
            queue.task_done()


async def main():
    async with httpx.AsyncClient(timeout=15.0) as client:
        email = f"loadtest_{int(time.time())}@example.com"
        reg = await client.post(
            f"{BASE_URL}/api/auth/register",
            json={"email": email, "full_name": "Load Tester", "password": "Password123!"},
        )
        token = reg.json()["access_token"]

        queue: asyncio.Queue = asyncio.Queue()
        for i in range(TOTAL_REQUESTS):
            await queue.put(i)

        latencies: list[float] = []
        errors: list[str] = []

        t_start = time.perf_counter()
        tasks = [
            asyncio.create_task(worker(client, token, queue, latencies, errors))
            for _ in range(CONCURRENCY)
        ]
        await asyncio.gather(*tasks)
        elapsed = time.perf_counter() - t_start

        sorted_lat = sorted(latencies)
        p50 = statistics.median(sorted_lat)
        p95 = sorted_lat[int(len(sorted_lat) * 0.95) - 1]
        rps = TOTAL_REQUESTS / elapsed
        err_rate = (len(errors) / TOTAL_REQUESTS) * 100.0

        print(f"Total Requests: {TOTAL_REQUESTS}")
        print(f"Concurrency: {CONCURRENCY}")
        print(f"Elapsed: {elapsed:.3f}s")
        print(f"Throughput: {rps:.2f} req/s")
        print(f"P50 Latency: {p50:.2f} ms")
        print(f"P95 Latency: {p95:.2f} ms")
        print(f"Error Rate: {err_rate:.2f}% ({len(errors)} errors)")


if __name__ == "__main__":
    asyncio.run(main())
