# hash256-miner

Real, working keccak256 miner for [hash256.fun](https://hash256.fun).

- `hash256_miner.py` — multiprocess miner that reads the on-chain challenge, finds a valid nonce, and submits.
- `verify_hash.py`  — pre-flight check that the local keccak matches the contract.
- `benchmark.py`    — quick hashrate benchmark.
- `tests.py`        — **new** unit + smoke tests.
- `requirements.txt`, `.gitignore`.

## Quick start

```bash
pip install -r requirements.txt
python3 verify_hash.py    # run first; should print "All tests passed"
python3 benchmark.py      # optional; checks your hashrate
python3 hash256_miner.py --rpc <RPC_URL> --key-env WALLET_KEY
```

## Tests

```bash
python3 tests.py
```

## License

MIT
