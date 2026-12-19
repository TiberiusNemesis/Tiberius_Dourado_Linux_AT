"""Estima π com os mesmos pontos aleatórios nas execuções serial e paralela."""

import argparse
import asyncio
import multiprocessing as mp
import os
import random
import resource
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

MONITORS = 20


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def configuration():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["serial", "parallel", "both"], default="both")
    parser.add_argument("--samples", type=positive, help="total number of points")
    parser.add_argument("--workers", type=positive, default=4)
    parser.add_argument("--n-tasks", "--n_tasks", type=positive, help="number of blocks")
    parser.add_argument("--chunk-size", "--chunk_size", type=positive, help="points per block")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--log-file", type=Path, default=Path("logs/progress.log"))
    args = parser.parse_args()

    if args.seed < 0:
        parser.error("--seed must be nonnegative")
    if args.samples is None:
        args.samples = (args.n_tasks or 40) * (args.chunk_size or 500_000)
    if args.chunk_size:
        required = (args.samples + args.chunk_size - 1) // args.chunk_size
        if args.n_tasks is not None and args.n_tasks != required:
            parser.error(f"these samples and chunk size require --n-tasks {required}")
        args.n_tasks = required
    else:
        args.n_tasks = args.n_tasks or min(40, args.samples)
    if args.n_tasks > args.samples:
        parser.error("each block needs at least one point")
    return args


def blocks(args):
    """Usa uma semente por bloco para reproduzir os pontos em qualquer ordem de execução."""
    base, extra = divmod(args.samples, args.n_tasks)
    for index in range(args.n_tasks):
        if args.chunk_size:
            size = min(args.chunk_size, args.samples - index * args.chunk_size)
        else:
            size = base + (index < extra)
        yield size, args.seed + index


def coordinate(rng):
    # random() já exclui 1. Descartar o zero impede que a coordenada seja -1.
    value = rng.random()
    while value == 0:
        value = rng.random()
    return 2 * value - 1


def count_hits(samples_partial, seed):
    rng = random.Random(seed)
    hits = 0
    for _ in range(samples_partial):
        x, y = coordinate(rng), coordinate(rng)
        if x**2 + y**2 <= 1:
            hits += 1
    return hits


def worker(block):
    start = time.monotonic()
    cpu = time.process_time()
    hits = count_hits(*block)
    cpu = time.process_time() - cpu
    end = time.monotonic()
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        peak //= 1024  # O macOS informa o pico de memória em bytes e o Linux em KiB.
    return os.getpid(), block[0], hits, start, end, cpu, peak


async def monitor(index, checks, done):
    """Simula verificações periódicas de E/S até o fim do processamento paralelo."""
    while not done.is_set():
        checks[index] += 1
        try:
            await asyncio.wait_for(done.wait(), timeout=0.20 + index * 0.005)
        except asyncio.TimeoutError:
            pass


async def parallel(args):
    hits = completed = finished = 0
    checks = [0] * MONITORS
    done = asyncio.Event()
    args.log_file.parent.mkdir(parents=True, exist_ok=True)
    with args.log_file.open("a", encoding="utf-8", buffering=1) as log:
        def record(event):
            now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
            print(f"{now} pid={os.getpid()} points={completed}/{args.samples} "
                  f"blocks={finished}/{args.n_tasks} checks={sum(checks)} {event}", file=log)

        async def heartbeat():
            while True:
                await asyncio.sleep(0.5)
                record("running")

        workers = min(args.workers, args.n_tasks)
        record(f"start workers={workers} monitors={MONITORS} seed={args.seed}")
        with mp.get_context("spawn").Pool(workers) as pool:
            tasks = [asyncio.create_task(monitor(i, checks, done)) for i in range(MONITORS)]
            ticker = asyncio.create_task(heartbeat())
            try:
                # Cada tarefa já representa um bloco inteiro de pontos.
                results = pool.imap_unordered(worker, blocks(args), chunksize=1)
                for _ in range(args.n_tasks):
                    # Uma thread aguarda o próximo resultado sem bloquear o laço do asyncio.
                    pid, size, count, start, end, cpu, peak = await asyncio.to_thread(next, results)
                    completed += size
                    finished += 1
                    hits += count
                    record(f"worker={pid} start_s={start:.6f} end_s={end:.6f} "
                           f"cpu_s={cpu:.6f} peak_rss_kib={peak}")
            finally:
                done.set()
                ticker.cancel()
                await asyncio.gather(*tasks)
                await asyncio.gather(ticker, return_exceptions=True)
        active = sum(value > 0 for value in checks)
        record(f"done monitors={active} hits={hits}")
    return hits, active, sum(checks)


def main():
    args = configuration()
    print(f"samples={args.samples} blocks={args.n_tasks} seed={args.seed} pid={os.getpid()}",
          flush=True)
    if args.mode in ("serial", "both"):
        start = time.perf_counter()
        total = sum(count_hits(*block) for block in blocks(args))
        serial_time = time.perf_counter() - start
        print(f"serial   hits={total} pi={4 * total / args.samples:.10f} "
              f"wall_s={serial_time:.6f}", flush=True)

    if args.mode in ("parallel", "both"):
        print(f"workers={min(args.workers, args.n_tasks)} log={args.log_file}", flush=True)
        start = time.perf_counter()
        hits, active, checks = asyncio.run(parallel(args))
        parallel_time = time.perf_counter() - start
        print(f"parallel hits={hits} pi={4 * hits / args.samples:.10f} "
              f"wall_s={parallel_time:.6f} monitors={active} checks={checks}")
        if args.mode == "both":
            print(f"speedup={serial_time / parallel_time:.3f}x")


if __name__ == "__main__":
    main()
