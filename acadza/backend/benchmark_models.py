#!/usr/bin/env python3
"""Benchmark Ollama models for speed comparison."""

import asyncio
import time
import httpx

MODELS = ["qwen2.5:7b", "qwen2.5:3b", "qwen2.5:1.5b", "llama3.2:3b"]

PROMPT = """Generate a 200-word explanation of what matter is, for Class 9 students.
Keep it simple and educational."""

async def benchmark_model(model: str):
    """Test generation speed for a model."""
    print(f"\nTesting {model}...")

    start = time.time()
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            "http://localhost:11434/api/generate",
            json={
                "model": model,
                "prompt": PROMPT,
                "stream": False,
            }
        )
    elapsed = time.time() - start

    if resp.status_code == 200:
        result = resp.json()
        tokens = result.get("eval_count", 0)
        tps = tokens / elapsed if elapsed > 0 else 0
        print(f"  ✓ {model}: {tokens} tokens in {elapsed:.1f}s = {tps:.1f} tok/sec")
        return {"model": model, "tokens": tokens, "time": elapsed, "tps": tps}
    else:
        print(f"  ✗ {model}: {resp.status_code} - {resp.text[:100]}")
        return None

async def main():
    print("=" * 60)
    print("OLLAMA MODEL BENCHMARK")
    print("=" * 60)

    results = []
    for model in MODELS:
        result = await benchmark_model(model)
        if result:
            results.append(result)

    print("\n" + "=" * 60)
    print("SUMMARY (sorted by speed)")
    print("=" * 60)

    for r in sorted(results, key=lambda x: x["tps"], reverse=True):
        print(f"{r['model']:20} | {r['tps']:5.1f} tok/sec | {r['time']:5.1f}s for ~200 tokens")

    print("\n" + "=" * 60)
    print("RECOMMENDATION:")
    fastest = max(results, key=lambda x: x["tps"]) if results else None
    if fastest:
        print(f"Use '{fastest['model']}' for ~{fastest['tps']:.0f} tokens/sec")
        print(f"Change OLLAMA_MODEL_GENERATION in config.py")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(main())
