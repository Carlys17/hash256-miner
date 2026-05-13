#!/usr/bin/env python3
"""Benchmark hash256 mining performance."""
import hashlib
import time
import sys

def benchmark_hashrate(duration=10):
    count = 0
    start = time.time()
    while time.time() - start < duration:
        data = f"nonce_{count}".encode()
        hashlib.sha256(hashlib.sha256(data).digest()).digest()
        count += 1
    elapsed = time.time() - start
    hashrate = count / elapsed
    print(f"Hashrate: {hashrate:,.0f} H/s")
    print(f"Total hashes: {count:,}")
    print(f"Duration: {elapsed:.1f}s")
    return hashrate

if __name__ == "__main__":
    duration = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    print(f"Benchmarking for {duration} seconds...")
    benchmark_hashrate(duration)
