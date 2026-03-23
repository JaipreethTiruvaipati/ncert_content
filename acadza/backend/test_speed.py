#!/usr/bin/env python3
"""Quick test of current Ollama speed."""

import time
import httpx

print("Testing current qwen2.5:7b speed...")
print("Sending a generation request...")

start = time.time()

try:
    with httpx.Client(timeout=120.0) as client:
        resp = client.post(
            "http://localhost:11434/api/generate",
            json={
                "model": "qwen2.5:7b",
                "prompt": "Explain matter in 100 words for Class 9",
                "stream": False,
            }
        )

    elapsed = time.time() - start

    if resp.status_code == 200:
        result = resp.json()
        tokens = result.get("eval_count", 0)
        tps = tokens / elapsed if elapsed > 0 else 0
        print(f"\n✓ Success!")
        print(f"  Time: {elapsed:.1f}s")
        print(f"  Tokens: {tokens}")
        print(f"  Speed: {tps:.1f} tokens/sec")
        print(f"\nAt this speed, generating 10,000 tokens (one chapter) takes: {10000/tps:.0f}s = {10000/tps/60:.1f} min")
    else:
        print(f"Error: {resp.status_code}")
        print(resp.text[:500])

except Exception as e:
    print(f"Error: {e}")
