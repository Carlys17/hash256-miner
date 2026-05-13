#!/usr/bin/env python3
"""
$HASH CLI Miner — hash256.fun
Brute-force keccak256 mining from terminal.

Protocol:
  1. challenge = getChallenge(miner_address)  [bytes32 from contract]
  2. Find nonce where keccak256(challenge || nonce_as_bytes32) < difficulty
  3. Submit mine(nonce) to contract

Usage:
  # Status only
  python3 hash256_miner.py --rpc https://ethereum-rpc.publicnode.com --status

  # Mine (needs private key with ETH for gas)
  python3 hash256_miner.py --rpc <RPC_URL> --key <PRIVATE_KEY>
  python3 hash256_miner.py --rpc <RPC_URL> --key-env WALLET_KEY --tip 5.0

Requirements:
  pip3 install pycryptodome web3
"""

import argparse
import json
import os
import secrets
import signal
import sys
import time
from multiprocessing import Pool, cpu_count, Value
from ctypes import c_char, c_int

try:
    from web3 import Web3
except ImportError:
    print("ERROR: web3 not installed. Run: pip3 install web3")
    sys.exit(1)

try:
    from Crypto.Hash import keccak
    def keccak256(data: bytes) -> bytes:
        return keccak.new(digest_bits=256, data=data).digest()
except ImportError:
    print("ERROR: pycryptodome not installed. Run: pip3 install pycryptodome")
    sys.exit(1)


# ═══════════════════════════════════════════════════════════════════
# Constants
# ═══════════════════════════════════════════════════════════════════

CONTRACT_ADDRESS = "0xAC7b5d06fa1e77D08aea40d46cB7C5923A87A0cc"
CHAIN_ID = 1

# Minimal ABI
ABI = json.loads('''[
    {"type":"function","stateMutability":"view","name":"getChallenge",
     "inputs":[{"name":"miner","type":"address"}],"outputs":[{"type":"bytes32"}]},
    {"type":"function","stateMutability":"view","name":"miningState","inputs":[],
     "outputs":[{"name":"era","type":"uint256"},{"name":"reward","type":"uint256"},
     {"name":"difficulty","type":"uint256"},{"name":"minted","type":"uint256"},
     {"name":"remaining","type":"uint256"},{"name":"epoch","type":"uint256"},
     {"name":"epochBlocksLeft","type":"uint256"}]},
    {"type":"function","stateMutability":"view","name":"currentDifficulty",
     "inputs":[],"outputs":[{"type":"uint256"}]},
    {"type":"function","stateMutability":"view","name":"totalMints",
     "inputs":[],"outputs":[{"type":"uint256"}]},
    {"type":"function","stateMutability":"view","name":"lastAdjustmentMint",
     "inputs":[],"outputs":[{"type":"uint256"}]},
    {"type":"function","stateMutability":"view","name":"balanceOf",
     "inputs":[{"name":"account","type":"address"}],"outputs":[{"type":"uint256"}]},
    {"type":"function","stateMutability":"view","name":"usedProofs",
     "inputs":[{"name":"","type":"bytes32"}],"outputs":[{"type":"bool"}]},
    {"type":"function","stateMutability":"nonpayable","name":"mine",
     "inputs":[{"name":"nonce","type":"uint256"}],"outputs":[]},
    {"type":"function","stateMutability":"view","name":"ERA_MINTS",
     "inputs":[],"outputs":[{"type":"uint256"}]},
    {"type":"function","stateMutability":"view","name":"BASE_REWARD",
     "inputs":[],"outputs":[{"type":"uint256"}]},
    {"type":"function","stateMutability":"view","name":"EPOCH_BLOCKS",
     "inputs":[],"outputs":[{"type":"uint256"}]},
    {"type":"function","stateMutability":"view","name":"MAX_MINTS_PER_BLOCK",
     "inputs":[],"outputs":[{"type":"uint256"}]}
]''')


# ═══════════════════════════════════════════════════════════════════
# Mining worker (runs in subprocess)
# ═══════════════════════════════════════════════════════════════════

def _worker_mine(args):
    """
    Each worker searches a disjoint nonce-space partition.
    Input: challenge (32 bytes), difficulty (uint256), worker_id, num_workers
    """
    challenge_hex, difficulty_str, worker_id, num_workers = args

    challenge = bytes.fromhex(challenge_hex)
    difficulty = int(difficulty_str)

    # Partition nonce space: worker_id gets nonces starting at (worker_id << 248)
    nonce = secrets.randbits(256)
    nonce = (nonce & ((1 << 248) - 1)) | (worker_id << 248)

    hashes = 0
    start = time.time()
    last_print = start

    while True:
        # Build input: challenge (32B) || nonce (32B big-endian)
        nonce_bytes = nonce.to_bytes(32, byteorder='big')
        h = keccak256(challenge + nonce_bytes)
        h_int = int.from_bytes(h, byteorder='big')
        hashes += 1

        if h_int < difficulty:
            elapsed = time.time() - start
            hps = hashes / elapsed if elapsed > 0 else 0
            return {
                'nonce': '0x' + nonce_bytes.hex(),
                'hash': '0x' + h.hex(),
                'worker': worker_id,
                'hashes': hashes,
                'elapsed': elapsed,
                'hashrate': hps,
            }

        nonce = (nonce + 1) & ((1 << 256) - 1)

        now = time.time()
        if now - last_print >= 5.0:
            elapsed = now - start
            hps = hashes / elapsed if elapsed > 0 else 0
            print(f"  [w{worker_id}] {hashes:>10,} hashes | {hps:>10,.0f} H/s | {elapsed:>6.0f}s", flush=True)
            last_print = now


# ═══════════════════════════════════════════════════════════════════
# Main miner class
# ═══════════════════════════════════════════════════════════════════

class Hash256Miner:
    def __init__(self, rpc_url, private_key=None, tip_gwei=3.0, workers=None):
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        if not self.w3.is_connected():
            print(f"ERROR: Cannot connect to {rpc_url}")
            sys.exit(1)

        self.private_key = private_key
        self.tip_gwei = tip_gwei
        self.num_workers = workers or max(1, cpu_count() - 1)
        self.running = True

        if private_key:
            self.account = self.w3.eth.account.from_key(private_key)
            self.address = self.account.address
        else:
            self.account = None
            self.address = None

        self.contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(CONTRACT_ADDRESS),
            abi=ABI,
        )

        signal.signal(signal.SIGINT, self._sigint)

    def _sigint(self, *_):
        print("\n\nStopping...")
        self.running = False

    # ── State ──────────────────────────────────────────────────────

    def fetch_state(self):
        """Read on-chain mining state + per-wallet info."""
        ms = self.contract.functions.miningState().call()
        era, reward, diff, minted, remaining, epoch, ebl = ms
        total = self.contract.functions.totalMints().call()
        last_adj = self.contract.functions.lastAdjustmentMint().call()

        challenge = None
        balance = None
        if self.address:
            challenge = self.contract.functions.getChallenge(
                Web3.to_checksum_address(self.address)
            ).call()          # returns bytes (32)
            balance = self.contract.functions.balanceOf(
                Web3.to_checksum_address(self.address)
            ).call()

        return dict(
            era=era, reward=reward, difficulty=diff,
            minted=minted, remaining=remaining,
            epoch=epoch, epoch_blocks_left=ebl,
            total_mints=total, last_adjustment=last_adj,
            challenge=challenge, balance=balance,
        )

    def print_state(self, s):
        ch = s['challenge']
        ch_hex = ch.hex() if isinstance(ch, (bytes, bytearray)) else hex(ch) if ch else '—'
        bal = (s['balance'] or 0) / 1e18
        diff_bits = s['difficulty'].bit_length() if s['difficulty'] else 0
        expected_2pow = 256 - diff_bits   # leading zero bits needed

        era_mints = s['total_mints'] % 100_000
        retarget_left = 2016 - (s['total_mints'] - s['last_adjustment'])

        print()
        print("┌──────────────────────────────────────────────────────┐")
        print("│              $HASH MINING STATE                     │")
        print("├──────────────────────────────────────────────────────┤")
        print(f"│  Era               {s['era']+1:<10}                        │")
        print(f"│  Reward            {s['reward']/1e18:>6.0f} HASH / mint             │")
        print(f"│  Difficulty         {diff_bits}-bit target  (need {expected_2pow} zero bits)│")
        print(f"│  Epoch             {s['epoch']:<10}  (rotates in ~{s['epoch_blocks_left']} blk)│")
        print(f"│  Total Mints       {s['total_mints']:<10,}                        │")
        print(f"│  This Era          {era_mints:<10,} / 100,000              │")
        print(f"│  Retarget in       {retarget_left:<10,} mints                  │")
        print(f"│  Minted            {s['minted']/1e18:>10,.0f} HASH                │")
        print(f"│  Remaining         {s['remaining']/1e18:>10,.0f} HASH                │")
        if self.address:
            print(f"│  Your Balance      {bal:>10.2f} HASH                │")
            print(f"│  Challenge         0x{ch_hex[:12]}...{ch_hex[-6:]}       │")
            print(f"│  Wallet            {self.address[:10]}...{self.address[-6:]}  │")
        print("└──────────────────────────────────────────────────────┘")

        # Mining time estimate
        prob = s['difficulty'] / (1 << 256)
        if prob > 0:
            for label, hps in [("CPU (15 kH/s)", 15_000), ("GPU (100 MH/s)", 100_000_000)]:
                eta = 1 / (hps * prob)
                if eta < 60:
                    eta_s = f"{eta:.0f}s"
                elif eta < 3600:
                    eta_s = f"{eta/60:.1f}m"
                elif eta < 86400:
                    eta_s = f"{eta/3600:.1f}h"
                else:
                    eta_s = f"{eta/86400:.0f}d"
                print(f"  ETA @ {label}: ~{eta_s}")
        print()

    # ── Mining ─────────────────────────────────────────────────────

    def mine_once(self, challenge_bytes, difficulty_int):
        """Run parallel workers until a solution is found or SIGINT."""
        ch_hex = challenge_bytes.hex()
        diff_str = str(difficulty_int)

        args = [(ch_hex, diff_str, i, self.num_workers) for i in range(self.num_workers)]

        print(f"  Mining with {self.num_workers} workers... (Ctrl+C to stop)\n")

        with Pool(self.num_workers) as pool:
            results = pool.map(_worker_mine, args)

        for r in results:
            if r:
                return r
        return None

    def submit(self, nonce_hex):
        """Submit mine(nonce) tx. Returns True on success."""
        if not self.account:
            print("  ERROR: No private key set, cannot submit.")
            return False

        nonce_int = int(nonce_hex, 16)
        print(f"\n  Submitting mine(nonce={nonce_hex[:18]}...)...")

        try:
            # Estimate gas
            try:
                gas_est = self.contract.functions.mine(nonce_int).estimate_gas({
                    'from': self.address,
                })
                gas = max(200_000, min(int(gas_est * 1.5), 400_000))
            except Exception as e:
                print(f"  Gas estimate failed ({e}), using 300k")
                gas = 300_000

            # Fee calc
            try:
                base_fee = self.w3.eth.get_block('latest').get('baseFeePerGas')
            except:
                base_fee = None

            tip = self.w3.to_wei(self.tip_gwei, 'gwei')
            max_fee = (3 * base_fee + tip) if (base_fee and base_fee > 0) else (tip + self.w3.to_wei(5, 'gwei'))

            tx = self.contract.functions.mine(nonce_int).build_transaction({
                'from': self.address,
                'gas': gas,
                'maxPriorityFeePerGas': tip,
                'maxFeePerGas': max_fee,
                'nonce': self.w3.eth.get_transaction_count(self.address),
                'type': 2,
                'chainId': CHAIN_ID,
            })

            signed = self.w3.eth.account.sign_transaction(tx, self.account.key)
            tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
            tx_hex = tx_hash.hex() if isinstance(tx_hash, bytes) else tx_hash

            print(f"  TX: https://etherscan.io/tx/0x{tx_hex}")
            print(f"  Waiting for confirmation...")

            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
            ok = receipt['status'] == 1

            if ok:
                print(f"  CONFIRMED in block {receipt['blockNumber']} | gas {receipt['gasUsed']:,}")
            else:
                print(f"  REVERTED! epoch rotated / block-cap full / outbid")

            return ok

        except Exception as e:
            print(f"  Submit error: {e}")
            return False

    # ── Main loop ──────────────────────────────────────────────────

    def run(self):
        if not self.address:
            print("ERROR: --key or --key-env required for mining")
            sys.exit(1)

        print(f"\n  $HASH CLI Miner")
        print(f"  Wallet:  {self.address}")
        print(f"  Workers: {self.num_workers}")
        print(f"  Tip:     {self.tip_gwei} gwei")
        print(f"  RPC:     {self.w3.provider.endpoint_uri[:50]}...")

        while self.running:
            state = self.fetch_state()
            self.print_state(state)

            challenge = state['challenge']
            difficulty = state['difficulty']
            epoch = state['epoch']

            if isinstance(challenge, (bytes, bytearray)):
                challenge_bytes = bytes(challenge)
            else:
                challenge_bytes = challenge.to_bytes(32, 'big')

            result = self.mine_once(challenge_bytes, difficulty)

            if not result:
                if not self.running:
                    break
                print("  Refreshing state...")
                time.sleep(2)
                continue

            print(f"\n  FOUND!")
            print(f"  Nonce:   {result['nonce']}")
            print(f"  Hash:    {result['hash']}")
            print(f"  Hashes:  {result['hashes']:,} in {result['elapsed']:.1f}s ({result['hashrate']:,.0f} H/s)")

            # Check epoch hasn't rotated
            current = self.fetch_state()
            if current['epoch'] != epoch:
                print("  Epoch rotated! Challenge stale. Restarting search...")
                continue

            # Submit
            ok = self.submit(result['nonce'])
            if ok:
                print(f"\n  +{state['reward']/1e18:.0f} HASH mined!")
                try:
                    bal = self.contract.functions.balanceOf(
                        Web3.to_checksum_address(self.address)).call()
                    print(f"  Balance: {bal/1e18:.2f} HASH")
                except:
                    pass
            else:
                print("  Tip: increase --tip to win block-cap race")

            print("\n  " + "─" * 50)
            time.sleep(2)

    def status(self):
        """Just print status and exit."""
        state = self.fetch_state()
        self.print_state(state)


# ═══════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════

def main():
    p = argparse.ArgumentParser(
        description='$HASH CLI Miner — hash256.fun',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --rpc https://ethereum-rpc.publicnode.com --status
  %(prog)s --rpc https://rpc.mevblocker.io/fast --key-env KEY --tip 5
  %(prog)s --rpc $RPC --key 0x... --workers 8 --tip 3
        """,
    )
    p.add_argument('--rpc', required=True, help='ETH mainnet RPC URL')
    p.add_argument('--key', help='Private key (hex, 0x-prefixed)')
    p.add_argument('--key-env', help='Env var containing private key')
    p.add_argument('--tip', type=float, default=3.0, help='Priority tip in gwei (default: 3)')
    p.add_argument('--workers', type=int, default=None, help='Worker count (default: CPUs - 1)')
    p.add_argument('--status', action='store_true', help='Show state and exit')

    args = p.parse_args()

    pk = args.key or (os.environ.get(args.key_env) if args.key_env else None)

    miner = Hash256Miner(
        rpc_url=args.rpc,
        private_key=pk,
        tip_gwei=args.tip,
        workers=args.workers,
    )

    if args.status:
        miner.status()
    else:
        if not pk:
            print("ERROR: need --key or --key-env to mine")
            sys.exit(1)
        miner.run()


if __name__ == '__main__':
    main()
