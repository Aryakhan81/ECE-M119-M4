import asyncio
from bleak import BleakScanner

async def run():
    print("Scanning for devices... (wait 5 seconds)")
    devices = await BleakScanner.discover()
    for d in devices:
        print(f"Name: {d.name} | ID/Address: {d.address}")

if __name__ == "__main__":
    asyncio.run(run())
