import aiohttp
import ssl
import json
import base64
import re

class ValorantAuth:
    # Region to shard mapping
    REGION_SHARD = {
        'na': 'na', 'latam': 'na', 'br': 'na',
        'eu': 'eu',
        'ap': 'ap',
        'kr': 'kr'
    }
    
    CLIENT_PLATFORM = base64.b64encode(json.dumps({
        "platformType": "PC",
        "platformOS": "Windows",
        "platformOSVersion": "10.0.19043.1.256.64bit",
        "platformChipset": "Unknown"
    }).encode()).decode()
    
    USER_AGENT = "RiotClient/63.0.9.4909983.4789131 rso-auth (Windows;10;;Professional, x64)"
    
    def __init__(self, username, password, region='ap'):
        self.username = username
        self.password = password
        self.region = region.lower()
        self.shard = self.REGION_SHARD.get(self.region, 'ap')
        self.access_token = None
        self.entitlements_token = None
        self.user_id = None
        self.client_version = None
        self.session = None
    
    async def _get_client_version(self):
        """Lấy client version mới nhất"""
        async with aiohttp.ClientSession() as s:
            async with s.get("https://valorant-api.com/v1/version") as r:
                data = await r.json()
                return data['data']['riotClientVersion']
    
    async def authenticate(self, mfa_code=None):
        """Authenticate with Riot. Returns 'mfa_required' if MFA needed."""
        # SSL config mới
        ctx = ssl.create_default_context()
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        
        headers = {
            "User-Agent": self.USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "application/json, text/plain, */*"
        }
        
        self.session = aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(ssl=ctx),
            headers=headers
        )
        
        # Step 1: Get cookies
        async with self.session.post(
            "https://auth.riotgames.com/api/v1/authorization",
            json={
                "client_id": "play-valorant-web-prod",
                "nonce": "1",
                "redirect_uri": "https://playvalorant.com/opt_in",
                "response_type": "token id_token",
                "scope": "account openid"
            }
        ) as r:
            if r.status != 200:
                raise Exception(f"Step 1 failed: HTTP {r.status}")
        
        # Step 2: Login
        async with self.session.put(
            "https://auth.riotgames.com/api/v1/authorization",
            json={
                "type": "auth",
                "username": self.username,
                "password": self.password,
                "remember": True
            }
        ) as r:
            data = await r.json()
        
        # DEBUG: in ra terminal để xem lỗi
        print(f"\n=== DEBUG Auth Response ===")
        print(json.dumps(data, indent=2))
        print(f"===========================\n")
        
        # Check MFA
        if data.get('type') == 'multifactor':
            if not mfa_code:
                return "mfa_required"
            
            async with self.session.put(
                "https://auth.riotgames.com/api/v1/authorization",
                json={
                    "type": "multifactor",
                    "code": str(mfa_code),
                    "rememberDevice": True
                }
            ) as r:
                data = await r.json()
        
        # Handle errors
        if 'error' in data:
            error = data['error']
            if error == 'auth_failure':
                raise Exception("Sai username hoặc password! Dùng USERNAME (không phải Riot ID#tag)")
            elif error == 'rate_limited':
                raise Exception("Bị rate limit, đợi 5-10 phút rồi thử lại")
            else:
                raise Exception(f"Auth error: {error}")
        
        if 'response' not in data:
            raise Exception(f"Unexpected response: {data}")
        
        # Extract token
        uri = data['response']['parameters']['uri']
        match = re.search(r'access_token=([^&]+)', uri)
        if not match:
            raise Exception("Không extract được access token")
        self.access_token = match.group(1)
        
        # Step 3: Entitlements
        self.session.headers['Authorization'] = f'Bearer {self.access_token}'
        async with self.session.post(
            "https://entitlements.auth.riotgames.com/api/token/v1",
            json={}
        ) as r:
            data = await r.json()
            self.entitlements_token = data['entitlements_token']
        
        # Step 4: User ID
        async with self.session.post(
            "https://auth.riotgames.com/userinfo",
            json={}
        ) as r:
            data = await r.json()
            self.user_id = data['sub']
        
        # Step 5: Client version
        self.client_version = await self._get_client_version()
        
        return True
    
    def _game_headers(self):
        return {
            "Authorization": f"Bearer {self.access_token}",
            "X-Riot-Entitlements-JWT": self.entitlements_token,
            "X-Riot-ClientPlatform": self.CLIENT_PLATFORM,
            "X-Riot-ClientVersion": self.client_version
        }
    
    async def get_store(self):
        url = f"https://pd.{self.shard}.a.pvp.net/store/v2/storefront/{self.user_id}"
        async with self.session.get(url, headers=self._game_headers()) as r:
            return await r.json()
    
    async def get_wallet(self):
        url = f"https://pd.{self.shard}.a.pvp.net/store/v1/wallet/{self.user_id}"
        async with self.session.get(url, headers=self._game_headers()) as r:
            return await r.json()
    
    async def get_skin_info(self, skin_uuid):
        async with self.session.get(
            f"https://valorant-api.com/v1/weapons/skinlevels/{skin_uuid}"
        ) as r:
            return await r.json()
    
    async def close(self):
        if self.session:
            await self.session.close()