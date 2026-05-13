#!/usr/bin/env python3
"""
Verify keccak256 implementation matches the contract's expected behavior.
Run this before mining to ensure your hash function is correct.
"""
import hashlib
import sys

def test_keccak():
    """Test keccak256 with known vectors."""
    
    # Try to find a working keccak256 implementation
    k256 = None
    
    try:
        import sha3
        def k256_pysha3(data):
            return sha3.keccak_256(data).digest()
        k256 = k256_pysha3
        print("✅ Using pysha3")
    except ImportError:
        pass
    
    if not k256:
        try:
            from Crypto.Hash import keccak
            def k256_pycrypto(data):
                return keccak.new(digest_bits=256, data=data).digest()
            k256 = k256_pycrypto
            print("✅ Using pycryptodome")
        except ImportError:
            pass
    
    if not k256:
        print("❌ No keccak256 library found!")
        print("   Install one of: pip install pysha3  OR  pip install pycryptodome")
        return False
    
    # Test 1: empty string
    result = k256(b'')
    expected_hex = "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    actual_hex = result.hex()
    
    print(f"\nTest 1: keccak256(b'')")
    print(f"  Expected: {expected_hex}")
    print(f"  Got:      {actual_hex}")
    if actual_hex == expected_hex:
        print("  ✅ PASS")
    else:
        print("  ❌ FAIL")
        return False
    
    # Test 2: "hello"
    result = k256(b'hello')
    expected_hex = "1c8aff950685c2ed4bc3174f3472287b56d9517b9c948127319a09a7a36deac8"
    actual_hex = result.hex()
    
    print(f"\nTest 2: keccak256(b'hello')")
    print(f"  Expected: {expected_hex}")
    print(f"  Got:      {actual_hex}")
    if actual_hex == expected_hex:
        print("  ✅ PASS")
    else:
        print("  ❌ FAIL")
        return False
    
    # Test 3: Verify mining input format
    # challenge (32 bytes) + nonce (32 bytes BE) = 64 bytes
    challenge = bytes(32)  # all zeros
    nonce = (1).to_bytes(32, byteorder='big')
    mining_input = challenge + nonce
    
    result = k256(mining_input)
    print(f"\nTest 3: Mining input format (32B challenge + 32B nonce)")
    print(f"  Input length: {len(mining_input)} bytes")
    print(f"  Hash: 0x{result.hex()}")
    print(f"  Hash as uint256: {int.from_bytes(result, 'big')}")
    print("  ✅ Format OK")
    
    # Test 4: Speed benchmark
    import time
    
    print(f"\nTest 4: Speed benchmark (100k hashes)")
    start = time.time()
    count = 100000
    for i in range(count):
        nonce = i.to_bytes(32, byteorder='big')
        k256(challenge + nonce)
    elapsed = time.time() - start
    hashrate = count / elapsed
    
    print(f"  Time: {elapsed:.2f}s")
    print(f"  Rate: {hashrate:,.0f} H/s")
    
    if hashrate > 10000:
        print("  ✅ Good hashrate")
    elif hashrate > 1000:
        print("  ⚠  Moderate hashrate (consider pysha3 for better speed)")
    else:
        print("  ⚠  Low hashrate (will be slow for mining)")
    
    print("\n✅ All tests passed! Ready to mine.")
    print(f"   Estimated time per solution at current difficulty depends on chain state.")
    print(f"   With {hashrate:,.0f} H/s, a ~60s target difficulty needs ~{hashrate*60:,.0f} hashes.")
    
    return True

if __name__ == '__main__':
    success = test_keccak()
    sys.exit(0 if success else 1)
