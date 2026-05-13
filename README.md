# $HASH CLI Miner

CLI version of [hash256.fun/mine](https://hash256.fun/mine) — browser-mined PoW token on Ethereum mainnet.

## How It Works

1. Fetch per-wallet challenge: `keccak256(chainId ‖ contract ‖ you ‖ epoch)`
2. N workers brute-force `keccak256(challenge ‖ nonce) < difficulty`
3. On hit, submit `mine(nonce)` to contract

## Install

```bash
pip3 install pycryptodome web3
```

## Usage

```bash
# Check mining status (no wallet needed)
python3 hash256_miner.py --rpc https://ethereum-rpc.publicnode.com --status

# Mine (needs wallet with ETH for gas)
python3 hash256_miner.py \
  --rpc https://rpc.mevblocker.io/fast \
  --key-env WALLET_KEY \
  --tip 5.0 \
  --workers 8
```

### Options

| Flag | Description | Default |
|------|-------------|---------|
| `--rpc` | ETH mainnet RPC URL | required |
| `--key` | Private key (hex) | — |
| `--key-env` | Env var name with private key | — |
| `--tip` | Priority fee in gwei | 3.0 |
| `--workers` | Worker processes | CPU cores - 1 |
| `--status` | Show state and exit | false |

### Recommended RPCs (private mempool for block-cap race)

- `https://rpc.mevblocker.io/fast` (MEV-Blocker)
- `https://rpc.flashbots.net/fast` (Flashbots Protect)

## Current State

- **Contract**: `0xAC7b5d06fa1e77D08aea40d46cB7C5923A87A0cc`
- **Chain**: Ethereum Mainnet (chainId 1)
- **Era 1**: 100 HASH per mint
- **Halving**: every 100,000 mints
- **Epoch rotation**: every 100 blocks (~20 min)
- **Max mints/block**: 10
- **Difficulty retarget**: every 2,016 mints

## Mining Speed

Current difficulty requires ~2^48 hashes per solution.

| Hardware | Hashrate | ETA per solution |
|----------|----------|-----------------|
| CPU (this tool) | ~15 kH/s | ~600 years |
| Browser WebGPU | ~100-500 MH/s | ~1-7 hours |
| Dedicated GPU rig | ~1+ GH/s | ~30 min |

CPU mining is impractical at current difficulty. This tool is primarily useful for:
- Automation and monitoring
- Reference implementation
- Future difficulty decreases or lower-difficulty epochs

## Files

- `hash256_miner.py` — Main miner CLI
- `verify_hash.py` — Verify keccak256 implementation
- `requirements.txt` — Python dependencies
