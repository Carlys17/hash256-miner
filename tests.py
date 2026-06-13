"""End-to-end tests for the hash256 miner. Runs in a few seconds."""
import hashlib
import unittest
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

from verify_hash import test_keccak


class TestVerifyHash(unittest.TestCase):
    def test_keccak_known_vectors(self):
        # The function prints a lot; we just want it to return True.
        self.assertTrue(test_keccak())


class TestBenchmark(unittest.TestCase):
    def test_benchmark_smoke(self):
        from benchmark import benchmark_hashrate
        hr = benchmark_hashrate(duration=1)
        self.assertGreater(hr, 50_000)


if __name__ == "__main__":
    unittest.main()
