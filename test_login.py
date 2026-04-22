import asyncio
import aiohttp
import ssl
import json

async def test():
    username = input("Username (KHÔNG phải Riot ID, KHÔNG phải email): ").strip()
    password = input("Password: ").strip()
    
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    
    headers = {
        "User-Agent": "RiotClient/63.0.9.4909983.4789131 rso-auth (Windows;10;;Professional, x64)",
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    
    async with aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(ssl=ctx),
        headers=headers
    ) as session:
        # Step 1
        print("\n[1] Getting cookies...")
        async with session.post(
            "https://auth.riotgames.com/api/v1/authorization",
            json={
                "client_id": "play-valorant-web-prod",
                "nonce": "1",
                "redirect_uri": "https://playvalorant.com/opt_in",
                "response_type": "token id_token",
                "scope": "account openid"
            }
        ) as r:
            print(f"    Status: {r.status}")
        
        # Step 2
        print("\n[2] Logging in...")
        async with session.put(
            "https://auth.riotgames.com/api/v1/authorization",
            json={
                "type": "auth",
                "username": username,
                "password": password,
                "remember": True
            }
        ) as r:
            data = await r.json()
            print(f"    Status: {r.status}")
            print(f"\n    Response:")
            print(json.dumps(data, indent=4))
            
            if 'error' in data:
                print(f"\n❌ FAILED: {data['error']}")
                if data['error'] == 'auth_failure':
                    print("\n💡 NGUYÊN NHÂN:")
                    print("   1. Bạn đang dùng Riot ID (có #) thay vì Username")
                    print("   2. Bạn đang dùng Email thay vì Username")
                    print("   3. Password sai")
                    print("\n✅ CÁCH KIỂM TRA:")
                    print("   Login thử vào https://account.riotgames.com/")
            elif data.get('type') == 'multifactor':
                print("\n⚠️  2FA REQUIRED - Account có 2FA!")
            elif data.get('type') == 'response':
                print("\n✅ LOGIN SUCCESS!")

asyncio.run(test())