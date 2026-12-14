import asyncio
import time

async def job(name, seconds):
    print(f"{name} started")
    await asyncio.sleep(seconds)
    print(f"{name} finished")

async def main():
    start = time.time()
    await asyncio.gather(job("A", 2), job("B", 1))
    print(f"Total: {time.time() - start:.1f} seconds")

asyncio.run(main())