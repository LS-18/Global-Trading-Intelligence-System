import asyncio
import asyncpg

async def main():
    try:
        conn = await asyncpg.connect("postgresql://trader:traderpass@timescaledb:5432/trading")
        categories = await conn.fetch("SELECT DISTINCT category, market_id FROM participant_flows;")
        print("DISTINCT CATEGORIES:")
        for r in categories:
            print(dict(r))
        
        sample = await conn.fetch("SELECT * FROM participant_flows ORDER BY date DESC LIMIT 10;")
        print("\nSAMPLE ROWS:")
        for r in sample:
            print(dict(r))
            
        await conn.close()
    except Exception as e:
        print("Error:", e)

if __name__ == "__main__":
    asyncio.run(main())
