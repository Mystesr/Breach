import discord
from discord.ext import commands
from discord import app_commands
import os
import aiohttp
from dotenv import load_dotenv
from valorant_auth import ValorantAuth

load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')
HENRIK_API_KEY = os.getenv('HENRIK_API_KEY')

intents = discord.Intents.default()
bot = commands.Bot(command_prefix='!', intents=intents)
# ============ RANK TIER COLORS & EMOJIS ============

RANK_COLORS = {
    "Iron": 0x4A4A4A,
    "Bronze": 0xA97142,
    "Silver": 0xC0C0C0,
    "Gold": 0xFFD700,
    "Platinum": 0x4FC3F7,
    "Diamond": 0xB39DDB,
    "Ascendant": 0x00C896,
    "Immortal": 0xE91E63,
    "Radiant": 0xFFEB3B,
    "Unranked": 0x808080
}

def get_rank_color(tier_name: str) -> int:
    """Lấy màu theo rank"""
    if not tier_name:
        return 0x808080
    for rank_name, color in RANK_COLORS.items():
        if rank_name.lower() in tier_name.lower():
            return color
    return 0xFF4654

def progress_bar(current: int, total: int = 100, length: int = 10) -> str:
    """Tạo progress bar đẹp"""
    filled = int((current / total) * length)
    empty = length - filled
    bar = "█" * filled + "░" * empty
    return f"`{bar}` **{current}/{total}**"

def format_rr_change(rr: int) -> str:
    """Format RR change với emoji"""
    if rr > 0:
        return f"📈 **+{rr}** RR"
    elif rr < 0:
        return f"📉 **{rr}** RR"
    else:
        return f"➖ **{rr}** RR"
# ============ MODAL for Login ============
class LoginModal(discord.ui.Modal, title='Valorant Login'):
    username = discord.ui.TextInput(
        label='Riot Username',
        placeholder='Your Riot username (not Riot ID)',
        required=True
    )
    password = discord.ui.TextInput(
        label='Password',
        placeholder='Your Riot password',
        required=True,
        style=discord.TextStyle.short
    )
    region = discord.ui.TextInput(
        label='Region',
        placeholder='ap, na, eu, kr',
        default='ap',
        required=True,
        max_length=5
    )
    action = discord.ui.TextInput(
        label='Action',
        placeholder='store or nightmarket or wallet',
        default='store',
        required=True
    )
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        client = ValorantAuth(
            str(self.username),
            str(self.password),
            str(self.region)
        )
        
        try:
            result = await client.authenticate()
            
            if result == "mfa_required":
                # Need MFA
                view = MFAView(client, str(self.action))
                await interaction.followup.send(
                    "🔐 **2FA required!** Check your email for the code and click the button below:",
                    view=view,
                    ephemeral=True
                )   
                return
            
            await handle_action(interaction, client, str(self.action))
            
        except Exception as e:
            await interaction.followup.send(f"❌ Error: `{str(e)}`", ephemeral=True)
            await client.close()


# ============ MFA Modal ============
class MFAModal(discord.ui.Modal, title='Enter 2FA Code'):
    code = discord.ui.TextInput(
        label='2FA Code',
        placeholder='Enter the code from your email',
        required=True,
        max_length=6
    )
    
    def __init__(self, client, action):
        super().__init__()
        self.client = client
        self.action = action
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            await self.client.authenticate(mfa_code=str(self.code))
            await handle_action(interaction, self.client, self.action)
        except Exception as e:
            await interaction.followup.send(f"❌ MFA Error: `{str(e)}`", ephemeral=True)
            await self.client.close()


class MFAView(discord.ui.View):
    def __init__(self, client, action):
        super().__init__(timeout=300)
        self.client = client
        self.action = action
    
    @discord.ui.button(label="Enter 2FA Code", style=discord.ButtonStyle.primary, emoji="🔐")
    async def enter_code(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(MFAModal(self.client, self.action))


# ============ Action Handler ============
async def handle_action(interaction, client, action):
    try:
        action = action.lower()
        
        if action == "store":
            await send_store(interaction, client)
        elif action == "nightmarket":
            await send_nightmarket(interaction, client)
        elif action == "wallet":
            await send_wallet(interaction, client)
        else:
            await interaction.followup.send("❌ Invalid action!", ephemeral=True)
    finally:
        await client.close()


async def send_store(interaction, client):
    store_data = await client.get_store()
    panel = store_data['SkinsPanelLayout']
    offers = panel['SingleItemStoreOffers']
    remaining = panel['SingleItemOffersRemainingDurationInSeconds']
    
    hours = remaining // 3600
    minutes = (remaining % 3600) // 60
    
    embed = discord.Embed(
        title="🛒 Valorant Daily Store",
        description=f"⏰ Refreshes in: **{hours}h {minutes}m**",
        color=0xFF4654
    )
    
    for offer in offers:
        skin_uuid = offer['Rewards'][0]['ItemID']
        cost = list(offer['Cost'].values())[0]
        
        skin_info = await client.get_skin_info(skin_uuid)
        name = skin_info['data']['displayName']
        icon = skin_info['data'].get('displayIcon', '')
        
        embed.add_field(name=f"🔫 {name}", value=f"💰 **{cost}** VP", inline=False)
        
        if icon and not embed.thumbnail.url:
            embed.set_thumbnail(url=icon)
    
    await interaction.followup.send(embed=embed, ephemeral=True)


async def send_nightmarket(interaction, client):
    store_data = await client.get_store()
    
    if 'BonusStore' not in store_data:
        await interaction.followup.send("❌ Night Market is not active!", ephemeral=True)
        return
    
    offers = store_data['BonusStore']['BonusStoreOffers']
    remaining = store_data['BonusStore']['BonusStoreRemainingDurationInSeconds']
    
    days = remaining // 86400
    hours = (remaining % 86400) // 3600
    
    embed = discord.Embed(
        title="🌙 Night Market",
        description=f"⏰ Ends in: **{days}d {hours}h**",
        color=0x8B00FF
    )
    
    for offer in offers:
        skin_uuid = offer['Offer']['Rewards'][0]['ItemID']
        original = list(offer['Offer']['Cost'].values())[0]
        discounted = list(offer['DiscountCosts'].values())[0]
        percent = offer['DiscountPercent']
        
        skin_info = await client.get_skin_info(skin_uuid)
        name = skin_info['data']['displayName']
        
        embed.add_field(
            name=f"🔫 {name}",
            value=f"~~{original} VP~~ → **{discounted} VP** `-{percent}%`",
            inline=False
        )
    
    await interaction.followup.send(embed=embed, ephemeral=True)


async def send_wallet(interaction, client):
    wallet = await client.get_wallet()
    balances = wallet['Balances']
    
    # Currency UUIDs
    VP = "85ad13f7-3d1b-5128-9eb2-7cd8ee0b5741"
    RP = "e59aa87c-4cbf-517a-5983-6e81b70456fa"
    KC = "85ca954a-41f2-ce94-9b45-8ca3dd39a00d"
    
    embed = discord.Embed(title="💰 Your Wallet", color=0xFF4654)
    embed.add_field(name="Valorant Points", value=f"💎 {balances.get(VP, 0)}", inline=True)
    embed.add_field(name="Radianite", value=f"⚡ {balances.get(RP, 0)}", inline=True)
    embed.add_field(name="Kingdom Credits", value=f"👑 {balances.get(KC, 0)}", inline=True)
    
    await interaction.followup.send(embed=embed, ephemeral=True)


# ============ COMMANDS ============

@bot.event
async def on_ready():
    print(f'✅ {bot.user} is online!')
    try:
        synced = await bot.tree.sync()
        print(f'Synced {len(synced)} commands')
    except Exception as e:
        print(f'Sync error: {e}')


@bot.tree.command(name="valorant", description="Check Valorant store/nightmarket/wallet")
async def valorant(interaction: discord.Interaction):
    """Uses modal to hide password input"""
    await interaction.response.send_modal(LoginModal())


# ============ STATS COMMANDS (HenrikDev API) ============

@bot.tree.command(name="rank", description="Check Valorant rank với thông tin chi tiết")
@app_commands.describe(
    name="Tên Riot (trước #)",
    tag="Tag (sau #)",
    region="Khu vực: ap, na, eu, kr"
)
async def rank(interaction: discord.Interaction, name: str, tag: str, region: str = "ap"):
    await interaction.response.defer()
    
    headers = {"Authorization": HENRIK_API_KEY} if HENRIK_API_KEY else {}
    
    async with aiohttp.ClientSession() as session:
        # Lấy MMR data
        mmr_url = f"https://api.henrikdev.xyz/valorant/v2/mmr/{region}/{name}/{tag}"
        async with session.get(mmr_url, headers=headers) as r:
            if r.status != 200:
                await interaction.followup.send(
                    f"❌ Không tìm thấy **{name}#{tag}** ở region **{region.upper()}**!"
                )
                return
            mmr_data = (await r.json())['data']
        
        # Lấy account info
        acc_url = f"https://api.henrikdev.xyz/valorant/v1/account/{name}/{tag}"
        async with session.get(acc_url, headers=headers) as r:
            acc_data = (await r.json())['data'] if r.status == 200 else None
        
        # Lấy MMR history (5 trận gần nhất)
        history_url = f"https://api.henrikdev.xyz/valorant/v1/mmr-history/{region}/{name}/{tag}"
        async with session.get(history_url, headers=headers) as r:
            history_data = (await r.json()).get('data', []) if r.status == 200 else []
    
    current = mmr_data['current_data']
    rank_name = current.get('currenttierpatched') or "Unranked"
    rr = current.get('ranking_in_tier', 0)
    last_change = current.get('mmr_change_to_last_game', 0)
    elo = current.get('elo', 0)
    
    # Build embed
    embed = discord.Embed(
        title=f"🎯 Rank Profile",
        description=f"### **{name}#{tag}**\n*{region.upper()} Region*",
        color=get_rank_color(rank_name)
    )
    
    # Rank icon làm thumbnail
    if current.get('images', {}).get('large'):
        embed.set_thumbnail(url=current['images']['large'])
    
    # Current Rank - nổi bật
    embed.add_field(
        name="🏅 Rank Hiện Tại",
        value=f"## {rank_name}\n{progress_bar(rr, 100)}",
        inline=False
    )
    
    # ELO và Last Match
    embed.add_field(
        name="⚡ ELO",
        value=f"**{elo:,}**",
        inline=True
    )
    embed.add_field(
        name="🎮 Trận cuối",
        value=format_rr_change(last_change),
        inline=True
    )
    
    # Empty field để xuống dòng
    embed.add_field(name="\u200b", value="\u200b", inline=True)
    
    # Peak Rank
    if mmr_data.get('highest_rank'):
        peak = mmr_data['highest_rank']
        embed.add_field(
            name="🏆 Peak Rank",
            value=f"**{peak['patched_tier']}**\n*Episode {peak.get('season', '?')}*",
            inline=True
        )
    
    # Recent performance (5 trận)
    if history_data:
        wins = sum(1 for m in history_data[:5] if m.get('mmr_change_to_last_game', 0) > 0)
        losses = 5 - wins
        total_rr = sum(m.get('mmr_change_to_last_game', 0) for m in history_data[:5])
        
        wl_bar = "🟢" * wins + "🔴" * losses
        embed.add_field(
            name="📊 5 Trận Gần Nhất",
            value=f"{wl_bar}\n**{wins}W - {losses}L** ({total_rr:+d} RR)",
            inline=True
        )
        
        # Empty field
        embed.add_field(name="\u200b", value="\u200b", inline=True)
    
    # Account info
    if acc_data:
        embed.add_field(
            name="👤 Account",
            value=f"Level **{acc_data.get('account_level', '?')}**",
            inline=True
        )
        
        if acc_data.get('last_update'):
            embed.add_field(
                name="🔄 Cập nhật",
                value=acc_data.get('last_update', 'N/A'),
                inline=True
            )
            embed.add_field(name="\u200b", value="\u200b", inline=True)
    
    # Player card làm image
    if acc_data and acc_data.get('card'):
        embed.set_image(url=acc_data['card']['wide'])
    
    embed.set_footer(
        text=f"Valorant Stats • Tracked via HenrikDev API",
        icon_url="https://media.valorant-api.com/playercards/9fb348bc-41a0-91ad-8a3e-818035c4e561/smallart.png"
    )
    
    await interaction.followup.send(embed=embed)


@bot.tree.command(name="profile", description="Xem profile Valorant đầy đủ")
@app_commands.describe(
    name="Tên Riot (trước #)",
    tag="Tag (sau #)",
    region="Khu vực: ap, na, eu, kr"
)
async def profile(interaction: discord.Interaction, name: str, tag: str, region: str = "ap"):
    await interaction.response.defer()
    
    headers = {"Authorization": HENRIK_API_KEY} if HENRIK_API_KEY else {}
    
    async with aiohttp.ClientSession() as session:
        # Account info
        acc_url = f"https://api.henrikdev.xyz/valorant/v1/account/{name}/{tag}"
        async with session.get(acc_url, headers=headers) as r:
            if r.status != 200:
                await interaction.followup.send(f"❌ Không tìm thấy **{name}#{tag}**!")
                return
            acc_data = (await r.json())['data']
        
        # MMR
        mmr_url = f"https://api.henrikdev.xyz/valorant/v2/mmr/{region}/{name}/{tag}"
        async with session.get(mmr_url, headers=headers) as r:
            mmr_data = (await r.json()).get('data') if r.status == 200 else None
        
        # Lifetime stats - matches
        matches_url = f"https://api.henrikdev.xyz/valorant/v3/matches/{region}/{name}/{tag}?size=10"
        async with session.get(matches_url, headers=headers) as r:
            matches_data = (await r.json()).get('data', []) if r.status == 200 else []
    
    # Get rank color
    rank_name = "Unranked"
    if mmr_data and mmr_data.get('current_data'):
        rank_name = mmr_data['current_data'].get('currenttierpatched') or "Unranked"
    
    embed = discord.Embed(
        title=f"👤 {acc_data['name']}#{acc_data['tag']}",
        color=get_rank_color(rank_name)
    )
    
    # Card image - đẹp nhất
    if acc_data.get('card'):
        embed.set_image(url=acc_data['card']['wide'])
        embed.set_thumbnail(url=acc_data['card']['small'])
    
    # Account Info Section
    account_info = (
        f"🌍 **Region:** {acc_data.get('region', 'N/A').upper()}\n"
        f"📊 **Level:** {acc_data.get('account_level', '?')}\n"
        f"🆔 **PUUID:** `{acc_data.get('puuid', 'N/A')[:8]}...`"
    )
    embed.add_field(name="📋 Account Info", value=account_info, inline=False)
    
    # Rank Info Section
    if mmr_data and mmr_data.get('current_data'):
        current = mmr_data['current_data']
        rank_info = (
            f"🏅 **Rank:** {current.get('currenttierpatched', 'Unranked')}\n"
            f"📈 **RR:** {current.get('ranking_in_tier', 0)}/100\n"
            f"⚡ **ELO:** {current.get('elo', 0):,}\n"
            f"🎮 **Last:** {format_rr_change(current.get('mmr_change_to_last_game', 0))}"
        )
        embed.add_field(name="🏆 Competitive", value=rank_info, inline=True)
        
        if mmr_data.get('highest_rank'):
            peak = mmr_data['highest_rank']
            peak_info = (
                f"🥇 **Rank:** {peak.get('patched_tier', 'N/A')}\n"
                f"📅 **Episode:** {peak.get('season', '?')}"
            )
            embed.add_field(name="👑 Peak", value=peak_info, inline=True)
    
    # Stats từ matches gần nhất
    if matches_data:
        total_kills = 0
        total_deaths = 0
        total_assists = 0
        wins = 0
        total_score = 0
        total_headshots = 0
        total_bodyshots = 0
        total_legshots = 0
        agents_played = {}
        
        for match in matches_data:
            player = next(
                (p for p in match['players']['all_players']
                 if p['name'].lower() == name.lower() and p['tag'].lower() == tag.lower()),
                None
            )
            if not player:
                continue
            
            stats = player['stats']
            total_kills += stats['kills']
            total_deaths += stats['deaths']
            total_assists += stats['assists']
            total_score += stats['score']
            total_headshots += stats.get('headshots', 0)
            total_bodyshots += stats.get('bodyshots', 0)
            total_legshots += stats.get('legshots', 0)
            
            team = player['team'].lower()
            if match['teams'][team]['has_won']:
                wins += 1
            
            agent = player['character']
            agents_played[agent] = agents_played.get(agent, 0) + 1
        
        total_matches = len(matches_data)
        total_shots = total_headshots + total_bodyshots + total_legshots
        
        kda = f"{total_kills/max(total_deaths,1):.2f}"
        hs_percent = (total_headshots / max(total_shots, 1)) * 100
        winrate = (wins / total_matches) * 100
        
        # Stats section
        stats_info = (
            f"⚔️ **K/D/A:** {total_kills}/{total_deaths}/{total_assists}\n"
            f"📊 **KDA Ratio:** {kda}\n"
            f"🎯 **Headshot %:** {hs_percent:.1f}%\n"
            f"💯 **Avg Score:** {total_score//total_matches}"
        )
        embed.add_field(
            name=f"⚡ Stats ({total_matches} trận gần nhất)",
            value=stats_info,
            inline=True
        )
        
        # Winrate
        wl_bar = "🟢" * wins + "🔴" * (total_matches - wins)
        wr_info = (
            f"{wl_bar}\n"
            f"**{wins}W - {total_matches-wins}L**\n"
            f"📊 **WR:** {winrate:.1f}%"
        )
        embed.add_field(name="📈 Winrate", value=wr_info, inline=True)
        
        # Top agents
        top_agents = sorted(agents_played.items(), key=lambda x: x[1], reverse=True)[:3]
        agents_text = "\n".join([f"• **{agent}** ({count})" for agent, count in top_agents])
        embed.add_field(name="🎭 Top Agents", value=agents_text or "N/A", inline=False)
    
    embed.set_footer(
        text=f"Valorant Profile • {region.upper()}",
        icon_url="https://media.valorant-api.com/playercards/9fb348bc-41a0-91ad-8a3e-818035c4e561/smallart.png"
    )
    
    await interaction.followup.send(embed=embed)


@bot.tree.command(name="matches", description="Recent matches")
@app_commands.describe(name="Riot ID", tag="Tag", region="Region")
async def matches(interaction: discord.Interaction, name: str, tag: str, region: str = "ap"):
    await interaction.response.defer()
    
    headers = {"Authorization": HENRIK_API_KEY} if HENRIK_API_KEY else {}
    url = f"https://api.henrikdev.xyz/valorant/v3/matches/{region}/{name}/{tag}?size=5"
    
    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers) as r:
            if r.status != 200:
                await interaction.followup.send("❌ Not found!")
                return
            
            data = (await r.json())['data']
            
            embed = discord.Embed(
                title=f"📊 Recent Matches - {name}#{tag}",
                color=0xFF4654
            )
            
            for match in data[:5]:
                meta = match['metadata']
                # Find player
                player = next((p for p in match['players']['all_players'] 
                              if p['name'].lower() == name.lower()), None)
                if not player:
                    continue
                
                stats = player['stats']
                kda = f"{stats['kills']}/{stats['deaths']}/{stats['assists']}"
                
                # Team result
                team = player['team'].lower()
                won = match['teams'][team]['has_won']
                result = "🟢 WIN" if won else "🔴 LOSS"
                
                embed.add_field(
                    name=f"{result} - {meta['map']} ({meta['mode']})",
                    value=f"**{player['character']}** | KDA: `{kda}` | Score: `{stats['score']}`",
                    inline=False
                )
            
            await interaction.followup.send(embed=embed)


bot.run(TOKEN)