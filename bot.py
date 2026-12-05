import os
import json
import random
from datetime import timedelta
from threading import Thread
from flask import Flask
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

# --- MINI-SERWER WWW (DO HOSTINGU RENDER / KOYEB) ---
app = Flask("")

@app.route("/")
def home():
    return "Bot działa!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    t = Thread(target=run_web)
    t.daemon = True
    t.start()

# ================= KONFIGURACJA =================
BOT_ID = 1578717711926562916                # ID Twojego bota
WELCOME_CHANNEL_ID = 123456789012345678     # Kanał powitalny
LOGS_CHANNEL_ID = 123456789012345678        # Kanał na logi
AUTO_ROLE_ID = None                         # ID roli dla nowych osób (lub None -> wtedy szuka roli "🎮 Gracz")
STAFF_ROLE_ID = 123456789012345678          # Rola administracji (do ticketów i kanałów tylko dla adminów)
TICKET_CATEGORY_ID = None                   # ID kategorii na tickety (lub None)

# Rangi za poziomy XP: {poziom: ID_ROLI}
RANK_ROLES = {
    5: 123456789012345678,
    10: 123456789012345678,
    20: 123456789012345678,
}

# Role do samodzielnego wyboru pod /role_panel: {"Nazwa na przycisku": ID_ROLI}
SELF_ROLES = {
    "🔔 Ogłoszenia": 123456789012345678,
    "🎮 Gracz": 123456789012345678,
}

# Preset rang do utworzenia komendą /setup_rangi
ROLE_PRESETS = [
    {"name": "👑 CEO", "color": "#e74c3c", "perms": discord.Permissions(administrator=True)},
    {"name": "🛡️ Admin", "color": "#e67e22", "perms": discord.Permissions(administrator=True)},
    {"name": "🔨 Moderator", "color": "#9b59b6", "perms": discord.Permissions(kick_members=True, ban_members=True, manage_messages=True, moderate_members=True)},
    {"name": "🔰 Helper", "color": "#3498db", "perms": discord.Permissions(manage_messages=True, moderate_members=True)},
    {"name": "💎 VIP", "color": "#f1c40f", "perms": discord.Permissions.none()},
    {"name": "🎮 Gracz", "color": "#2ecc71", "perms": discord.Permissions.none()},
]

LEVELS_FILE = "levels.json"
# ================================================

SMALL_CAPS_MAP = str.maketrans(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZąęćłńóśźżĄĘĆŁŃÓŚŹŻ",
    "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢᴀᴇᴄʟɴᴏꜱᴢᴢᴀᴇᴄʟɴᴏꜱᴢᴢ"
)

def to_small_caps(text: str) -> str:
    return text.translate(SMALL_CAPS_MAP)

def load_levels():
    if os.path.exists(LEVELS_FILE):
        with open(LEVELS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_levels(data):
    with open(LEVELS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

async def set_role_nick(member: discord.Member, role_name: str = None):
    """Ustawia pseudonim [Rola] Nick (lub przywraca zwykły nick, jeśli role_name=None)."""
    try:
        if role_name:
            new_nick = f"[{role_name}] {member.name}"[:32]
            await member.edit(nick=new_nick)
        else:
            await member.edit(nick=None)
    except discord.Forbidden:
        pass


# --- FORMULARZ TICKETU (MODAL) ---
class TicketModal(discord.ui.Modal, title="📩 Nowy Ticket"):
    temat = discord.ui.TextInput(
        label="Temat / krótki opis",
        placeholder="Np. Odwołanie od kary, zgłoszenie, partnerstwo...",
        max_length=100,
        required=True
    )
    opis = discord.ui.TextInput(
        label="Szczegóły sprawy",
        style=discord.TextStyle.paragraph,
        placeholder="Opisz dokładnie, w czym możemy Ci pomóc...",
        max_length=1000,
        required=True
    )

    def __init__(self, reason: str):
        super().__init__()
        self.reason = reason

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        channel_name = f"ticket-{interaction.user.name.lower()}"

        existing = discord.utils.get(guild.text_channels, name=channel_name)
        if existing:
            await interaction.response.send_message(f"Masz już otwarty ticket: {existing.mention}", ephemeral=True)
            return

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        staff_role = guild.get_role(STAFF_ROLE_ID)
        if staff_role:
            overwrites[staff_role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        category = guild.get_channel(TICKET_CATEGORY_ID) if TICKET_CATEGORY_ID else None
        ticket_channel = await guild.create_text_channel(
            name=channel_name,
            overwrites=overwrites,
            category=category,
            reason=f"Ticket ({self.reason}) utworzony przez {interaction.user}"
        )

        embed = discord.Embed(
            title=f"🎫 Ticket: {self.reason}",
            color=discord.Color.blurple()
        )
        embed.add_field(name="Autor", value=interaction.user.mention, inline=True)
        embed.add_field(name="Kategoria", value=self.reason, inline=True)
        embed.add_field(name="Temat", value=self.temat.value, inline=False)
        embed.add_field(name="Opis sprawy", value=self.opis.value, inline=False)

        staff_ping = staff_role.mention if staff_role else ""
        await ticket_channel.send(content=f"{interaction.user.mention} {staff_ping}", embed=embed, view=TicketCloseView())
        await interaction.response.send_message(f"✅ Utworzono Twój ticket: {ticket_channel.mention}", ephemeral=True)

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        msg = f"❌ Nie udało się utworzyć ticketu: {error}"
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)


# --- LISTA WYBORU KATEGORII TICKETU ---
class TicketReasonSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Partnerstwo", emoji="🤝", description="Współprace, partnerstwa i propozycje"),
            discord.SelectOption(label="Pomoc", emoji="❓", description="Masz pytanie lub potrzebujesz pomocy?"),
            discord.SelectOption(label="Rekrutacja", emoji="🧑‍💼", description="Chcesz dołączyć do ekipy?"),
            discord.SelectOption(label="Odwołanie od bana", emoji="⚖️", description="Odwołaj się od bana lub kary"),
        ]
        super().__init__(
            placeholder="Wybierz kategorię ticketu...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="ticket_reason_select"
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(TicketModal(reason=self.values[0]))


# --- WIDOKI PRZYCISKÓW (TICKETY I ROLE) ---
class TicketCloseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🔒 Zamknij Ticket", style=discord.ButtonStyle.red, custom_id="close_ticket_btn")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("Zamykanie ticketu za 3 sekundy...", ephemeral=True)
        await discord.utils.sleep_until(discord.utils.utcnow() + timedelta(seconds=3))
        await interaction.channel.delete(reason=f"Ticket zamknięty przez {interaction.user}")


class TicketPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketReasonSelect())


def create_ticket_embed():
    description = (
        "Potrzebujesz pomocy, chcesz zgłosić coś lub nawiązać współpracę?\n"
        "Wybierz odpowiednią kategorię z menu poniżej, aby utworzyć ticket.\n\n"
        "🤝 **Partnerstwo** — Współprace, partnerstwa i propozycje.\n"
        "❓ **Pomoc** — Masz pytanie lub potrzebujesz pomocy?\n"
        "🧑‍💼 **Rekrutacja** — Chcesz dołączyć do ekipy?\n"
        "⚖️ **Odwołanie od bana** — Odwołaj się od bana lub kary."
    )
    return discord.Embed(
        title="🎫 Centrum Pomocy",
        description=description,
        color=discord.Color.blurple()
    )


class RoleButton(discord.ui.Button):
    def __init__(self, label: str, role_id: int, index: int):
        super().__init__(label=label, style=discord.ButtonStyle.blurple, custom_id=f"self_role_{index}_{role_id}")
        self.role_id = role_id

    async def callback(self, interaction: discord.Interaction):
        role = interaction.guild.get_role(self.role_id)
        if not role:
            await interaction.response.send_message("❌ Nie znaleziono tej roli na serwerze (sprawdź ID w pliku bot.py).", ephemeral=True)
            return

        if role in interaction.user.roles:
            await interaction.user.remove_roles(role)
            await set_role_nick(interaction.user, None)
            await interaction.response.send_message(f"➖ Zdjęto rolę **{role.name}**.", ephemeral=True)
        else:
            await interaction.user.add_roles(role)
            await set_role_nick(interaction.user, role.name)
            await interaction.response.send_message(f"➕ Nadano rolę **{role.name}** i zaktualizowano pseudonim!", ephemeral=True)


class RolePanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        for index, (label, role_id) in enumerate(SELF_ROLES.items()):
            self.add_item(RoleButton(label=label, role_id=role_id, index=index))


class GiveRoleButton(discord.ui.Button):
    def __init__(self, target: discord.Member, role: discord.Role):
        has_role = role in target.roles
        style = discord.ButtonStyle.green if has_role else discord.ButtonStyle.secondary
        super().__init__(label=role.name[:80], style=style)
        self.target = target
        self.role = role

    async def callback(self, interaction: discord.Interaction):
        if self.role in self.target.roles:
            await self.target.remove_roles(self.role)
            await set_role_nick(self.target, None)
            self.style = discord.ButtonStyle.secondary
            msg = f"➖ Zdjęto rolę **{self.role.name}** użytkownikowi {self.target.mention}."
        else:
            await self.target.add_roles(self.role)
            await set_role_nick(self.target, self.role.name)
            self.style = discord.ButtonStyle.green
            msg = f"➕ Nadano rolę **{self.role.name}** użytkownikowi {self.target.mention} i zaktualizowano pseudonim!"

        await interaction.response.edit_message(view=self.view)
        await interaction.followup.send(msg, ephemeral=True)


class GiveRoleView(discord.ui.View):
    def __init__(self, target: discord.Member, roles: list[discord.Role]):
        super().__init__(timeout=120)
        for role in roles[:25]:
            self.add_item(GiveRoleButton(target=target, role=role))


# --- KLASA BOTA ---
class MyBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        self.add_view(TicketPanelView())
        self.add_view(TicketCloseView())
        self.add_view(RolePanelView())


bot = MyBot()
temp_voice_channels = set()


# --- ZDARZENIA (EVENTS) ---
@bot.event
async def on_ready():
    print(f"Zalogowano jako {bot.user} (ID: {BOT_ID})")
    try:
        synced = await bot.tree.sync()
        print(f"Zsynchronizowano {len(synced)} komend(y) /")
    except Exception as e:
        print(f"Błąd synchronizacji: {e}")

    # Automatyczne wysyłanie nowego panelu ticketów i usuwanie starego
    for guild in bot.guilds:
        for ch in guild.text_channels:
            if "ᴛɪᴄᴋᴇᴛʏ" in ch.name.lower() or "tickety" in ch.name.lower():
                has_new_panel = False
                async for msg in ch.history(limit=10):
                    if msg.author == bot.user and msg.embeds and msg.embeds[0].title == "🎫 Centrum Pomocy":
                        has_select = False
                        for row in msg.components:
                            for comp in row.children:
                                if getattr(comp, "custom_id", None) == "ticket_reason_select":
                                    has_select = True
                                    break
                        if has_select:
                            has_new_panel = True
                            break
                        else:
                            try:
                                await msg.delete()
                            except discord.Forbidden:
                                pass
                if not has_new_panel:
                    await ch.send(embed=create_ticket_embed(), view=TicketPanelView())


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or not message.guild:
        return

    levels = load_levels()
    user_id = str(message.author.id)

    if user_id not in levels:
        levels[user_id] = {"xp": 0, "level": 1}

    levels[user_id]["xp"] += random.randint(10, 20)
    current_xp = levels[user_id]["xp"]
    current_lvl = levels[user_id]["level"]
    needed_xp = current_lvl * 100

    if current_xp >= needed_xp:
        levels[user_id]["level"] += 1
        levels[user_id]["xp"] = 0
        new_lvl = levels[user_id]["level"]

        await message.channel.send(f"🎉 Gratulacje {message.author.mention}! Awansowałeś/aś na **{new_lvl} poziom**!")

        if new_lvl in RANK_ROLES:
            role = message.guild.get_role(RANK_ROLES[new_lvl])
            if role:
                try:
                    await message.author.add_roles(role)
                    await set_role_nick(message.author, role.name)
                    await message.channel.send(f"🏅 {message.author.mention} zdobył(a) nową rangę: **{role.name}**!")
                except discord.Forbidden:
                    print("Brak uprawnień do nadania rangi za poziom.")

    save_levels(levels)
    await bot.process_commands(message)


@bot.event
async def on_member_join(member: discord.Member):
    role = member.guild.get_role(AUTO_ROLE_ID) if AUTO_ROLE_ID else discord.utils.get(member.guild.roles, name="🎮 Gracz")
    if role:
        try:
            await member.add_roles(role)
            await set_role_nick(member, role.name)
        except discord.Forbidden:
            print("Brak uprawnień do nadania roli.")

    channel = bot.get_channel(WELCOME_CHANNEL_ID)
    if channel:
        embed = discord.Embed(
            title="Witamy na serwerze!",
            description=f"Cześć {member.mention}! Rozgość się na serwerze.",
            color=discord.Color.green()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        await channel.send(embed=embed)


@bot.event
async def on_member_remove(member: discord.Member):
    channel = bot.get_channel(LOGS_CHANNEL_ID)
    if channel:
        await channel.send(f"🚪 **{member.name}** opuścił(a) serwer.")


@bot.event
async def on_message_delete(message: discord.Message):
    if message.author.bot:
        return
    channel = bot.get_channel(LOGS_CHANNEL_ID)
    if channel:
        embed = discord.Embed(
            title="🗑️ Usunięto wiadomość",
            description=f"**Autor:** {message.author.mention}\n**Kanał:** {message.channel.mention}\n**Treść:** {message.content or 'Brak tekstu (np. obrazek)'}",
            color=discord.Color.orange()
        )
        await channel.send(embed=embed)


@bot.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
    if after.channel and (to_small_caps("stwórz kanał") in after.channel.name.lower() or "stwórz kanał" in after.channel.name.lower()):
        guild = member.guild
        category = after.channel.category
        channel_name = to_small_caps(f"🔊 │ kanał {member.display_name}")

        new_channel = await guild.create_voice_channel(name=channel_name, category=category)
        temp_voice_channels.add(new_channel.id)
        await member.move_to(new_channel)

    if before.channel and before.channel.id in temp_voice_channels:
        if len(before.channel.members) == 0:
            temp_voice_channels.remove(before.channel.id)
            try:
                await before.channel.delete(reason="Pusty kanał tymczasowy")
            except discord.NotFound:
                pass


# --- KOMENDY RANG I POZIOMÓW ---
@bot.tree.command(name="ranga", description="Sprawdza Twój poziom i XP na serwerze")
async def ranga(interaction: discord.Interaction, uzytkownik: discord.Member = None):
    target = uzytkownik or interaction.user
    levels = load_levels()
    data = levels.get(str(target.id), {"xp": 0, "level": 1})
    needed = data["level"] * 100

    embed = discord.Embed(title=f"🏅 Ranga: {target.display_name}", color=discord.Color.purple())
    embed.add_field(name="Poziom", value=str(data["level"]), inline=True)
    embed.add_field(name="XP", value=f"{data['xp']} / {needed}", inline=True)
    embed.set_thumbnail(url=target.display_avatar.url)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="top", description="Pokazuje TOP 10 najaktywniejszych osób")
async def top(interaction: discord.Interaction):
    levels = load_levels()
    if not levels:
        await interaction.response.send_message("Nikt jeszcze nie zdobył XP!", ephemeral=True)
        return

    sorted_users = sorted(levels.items(), key=lambda x: (x[1]["level"], x[1]["xp"]), reverse=True)[:10]
    desc = ""
    for i, (uid, data) in enumerate(sorted_users, start=1):
        desc += f"**{i}.** <@{uid}> — Poziom **{data['level']}** ({data['xp']} XP)\n"

    embed = discord.Embed(title="🏆 Ranking aktywności (TOP 10)", description=desc, color=discord.Color.gold())
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="role_panel", description="Wysyła panel do samodzielnego odbierania ról")
@app_commands.checks.has_permissions(administrator=True)
async def role_panel(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🎭 Wybierz swoje role",
        description="Kliknij przycisk poniżej, aby otrzymać lub zdjąć wybraną rolę.",
        color=discord.Color.blurple()
    )
    await interaction.channel.send(embed=embed, view=RolePanelView())
    await interaction.response.send_message("Panel ról został wysłany!", ephemeral=True)


@bot.tree.command(name="setup_rangi", description="Tworzy gotowy zestaw rang (CEO, Admin, Mod, Helper, VIP, Gracz)")
@app_commands.checks.has_permissions(administrator=True)
async def setup_rangi(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    created = []

    for preset in ROLE_PRESETS:
        existing = discord.utils.get(guild.roles, name=preset["name"])
        if not existing:
            role = await guild.create_role(
                name=preset["name"],
                color=discord.Color.from_str(preset["color"]),
                permissions=preset["perms"],
                hoist=True,
                reason=f"Preset rang utworzony przez {interaction.user}"
            )
            created.append(role.mention)

    if created:
        await interaction.followup.send(f"✅ Utworzono rangi: {', '.join(created)}", ephemeral=True)
    else:
        await interaction.followup.send("ℹ️ Wszystkie rangi z presetu już istnieją na serwerze.", ephemeral=True)


@bot.tree.command(name="stworz_range", description="Tworzy nową rolę z wybranym kolorem (np. #ff0000)")
@app_commands.checks.has_permissions(manage_roles=True)
async def stworz_range(interaction: discord.Interaction, nazwa: str, kolor_hex: str = "#3498db"):
    try:
        color = discord.Color.from_str(kolor_hex)
    except ValueError:
        await interaction.response.send_message("❌ Niepoprawny kolor! Użyj formatu HEX, np. `#ff0000`.", ephemeral=True)
        return

    role = await interaction.guild.create_role(name=nazwa, color=color, hoist=True, reason=f"Utworzono przez {interaction.user}")
    await interaction.response.send_message(f"✅ Utworzono rolę {role.mention} (ID: `{role.id}`).", ephemeral=True)


@bot.tree.command(name="nadaj_range", description="Wyświetla wszystkie rangi do kliknięcia dla wybranego użytkownika")
@app_commands.checks.has_permissions(manage_roles=True)
async def nadaj_range(interaction: discord.Interaction, uzytkownik: discord.Member):
    bot_top_role = interaction.guild.me.top_role
    assignable_roles = [
        r for r in reversed(interaction.guild.roles)
        if not r.is_default() and not r.managed and r < bot_top_role
    ]

    if not assignable_roles:
        await interaction.response.send_message("❌ Brak dostępnych ról do nadania (przesuń rolę bota wyżej w ustawieniach).", ephemeral=True)
        return

    embed = discord.Embed(
        title=f"🎭 Zarządzanie rangami: {uzytkownik.display_name}",
        description="Kliknij rolę poniżej, aby ją nadać lub zdjąć (zielony = użytkownik ma już tę rolę).",
        color=discord.Color.blurple()
    )
    await interaction.response.send_message(embed=embed, view=GiveRoleView(uzytkownik, assignable_roles), ephemeral=True)


# --- STATYSTYKI SERWERA ---
@bot.tree.command(name="serwer", description="Pokazuje statystyki serwera")
async def serwer(interaction: discord.Interaction):
    guild = interaction.guild
    embed = discord.Embed(title=f"📊 Informacje o {guild.name}", color=discord.Color.blurple())
    embed.add_field(name="Członkowie", value=guild.member_count, inline=True)
    embed.add_field(name="Właściciel", value=guild.owner.mention if guild.owner else "Nieznany", inline=True)
    embed.add_field(name="Kanały", value=len(guild.channels), inline=True)
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    await interaction.response.send_message(embed=embed)


# --- KOMENDY ADMINISTRACYJNE I SETUP ---
@bot.tree.command(name="setup_serwer", description="Tworzy wszystkie kategorie i kanały w stylu Small Caps")
@app_commands.checks.has_permissions(administrator=True)
async def setup_serwer(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild

    staff_role = guild.get_role(STAFF_ROLE_ID)
    read_only = {
        guild.default_role: discord.PermissionOverwrite(
            send_messages=False,
            send_messages_in_threads=False,
            create_public_threads=False,
            create_private_threads=False,
            view_channel=True
        ),
        guild.me: discord.PermissionOverwrite(send_messages=True, view_channel=True)
    }
    if staff_role:
        read_only[staff_role] = discord.PermissionOverwrite(send_messages=True, view_channel=True)

    locked_voice = {
        guild.default_role: discord.PermissionOverwrite(connect=False, view_channel=True),
        guild.me: discord.PermissionOverwrite(connect=True, view_channel=True)
    }

    cat_zasady = await guild.create_category(to_small_caps("zasady"))
    await guild.create_text_channel(to_small_caps("📘 │ regulamin"), category=cat_zasady, overwrites=read_only)
    await guild.create_text_channel(to_small_caps("⚖️ │ kary"), category=cat_zasady, overwrites=read_only)

    cat_info = await guild.create_category(to_small_caps("informacje"))
    await guild.create_text_channel(to_small_caps("❄️💡 │ ogloszenia"), category=cat_info, overwrites=read_only)
    await guild.create_text_channel(to_small_caps("❄️👀 │ leaki"), category=cat_info, overwrites=read_only)
    await guild.create_text_channel(to_small_caps("❄️📊 │ ankiety"), category=cat_info, overwrites=read_only)
    await guild.create_text_channel(to_small_caps("❄️📕 │ info"), category=cat_info, overwrites=read_only)
    await guild.create_text_channel(to_small_caps("❄️🔧 │ changelog"), category=cat_info, overwrites=read_only)

    cat_ogolne = await guild.create_category(to_small_caps("ogólne"))
    await guild.create_text_channel(to_small_caps("❄️💬 │ chat"), category=cat_ogolne)
    await guild.create_text_channel(to_small_caps("❄️💡 │ propozycje"), category=cat_ogolne)
    await guild.create_text_channel(to_small_caps("❄️🤣 │ memy"), category=cat_ogolne)
    await guild.create_text_channel(to_small_caps("❄️💻 │ komendy"), category=cat_ogolne)

    cat_pomoc = await guild.create_category(to_small_caps("pomoc"))
    ticket_ch = await guild.create_text_channel(to_small_caps("🎫 │ tickety"), category=cat_pomoc, overwrites=read_only)
    await ticket_ch.send(embed=create_ticket_embed(), view=TicketPanelView())

    await guild.create_voice_channel(to_small_caps("🪑 │ poczekalnia"), category=cat_pomoc)
    for i in range(1, 5):
        await guild.create_voice_channel(to_small_caps(f"⛔ │ pomoc {i}"), category=cat_pomoc, overwrites=locked_voice)

    cat_glosowe = await guild.create_category(to_small_caps("głosowe"))
    await guild.create_voice_channel(to_small_caps("🔊 │ publiczny 1"), category=cat_glosowe)
    await guild.create_voice_channel(to_small_caps("🔊 │ publiczny 2"), category=cat_glosowe)
    await guild.create_voice_channel(to_small_caps("➕ │ stwórz kanał"), category=cat_glosowe)
    await guild.create_voice_channel(to_small_caps("🎶 │ muzyka"), category=cat_glosowe)

    for i in range(1, 11):
        await guild.create_voice_channel(to_small_caps(f"🔊 │ max {i}"), category=cat_glosowe, user_limit=i)

    await interaction.followup.send("✅ Utworzono wszystkie kategorie i kanały w stylu Small Caps!", ephemeral=True)


@bot.tree.command(name="ogloszenie", description="Wysyła oficjalne ogłoszenie na wybrany kanał")
@app_commands.checks.has_permissions(manage_messages=True)
async def ogloszenie(interaction: discord.Interaction, tytul: str, tresc: str, kanal: discord.TextChannel = None):
    target = kanal or interaction.channel
    embed = discord.Embed(title=f"📢 {tytul}", description=tresc, color=discord.Color.gold())
    embed.set_footer(text=f"Ogłoszenie od: {interaction.user.display_name}")
    await target.send(embed=embed)
    await interaction.response.send_message(f"Wysłano ogłoszenie na {target.mention}.", ephemeral=True)


@bot.tree.command(name="clear", description="Usuwa określoną liczbę wiadomości")
@app_commands.checks.has_permissions(manage_messages=True)
async def clear(interaction: discord.Interaction, ilosc: int):
    await interaction.response.defer(ephemeral=True)
    deleted = await interaction.channel.purge(limit=ilosc)
    await interaction.followup.send(f"🧹 Usunięto {len(deleted)} wiadomości.", ephemeral=True)


@bot.tree.command(name="timeout", description="Wycisza użytkownika na określoną liczbę minut")
@app_commands.checks.has_permissions(moderate_members=True)
async def timeout(interaction: discord.Interaction, uzytkownik: discord.Member, minuty: int, powod: str = "Brak powodu"):
    await uzytkownik.timeout(timedelta(minutes=minuty), reason=powod)
    await interaction.response.send_message(f"🔇 Wyciszono {uzytkownik.mention} na {minuty} min. Powód: {powod}")


@bot.tree.command(name="kick", description="Wyrzuca użytkownika z serwera")
@app_commands.checks.has_permissions(kick_members=True)
async def kick(interaction: discord.Interaction, uzytkownik: discord.Member, powod: str = "Brak powodu"):
    await uzytkownik.kick(reason=powod)
    await interaction.response.send_message(f"👢 Wyrzucono {uzytkownik.mention}. Powód: {powod}")


@bot.tree.command(name="ban", description="Banuje użytkownika na serwerze")
@app_commands.checks.has_permissions(ban_members=True)
async def ban(interaction: discord.Interaction, uzytkownik: discord.Member, powod: str = "Brak powodu"):
    await uzytkownik.ban(reason=powod)
    await interaction.response.send_message(f"🔨 Zbanowano {uzytkownik.mention}. Powód: {powod}")


# --- OBSŁUGA BŁĘDÓW KOMEND ---
@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CommandInvokeError) and isinstance(error.original, discord.Forbidden):
        msg = "❌ Nie mogę tego zrobić – moja rola na serwerze jest za nisko lub ta osoba ma wyższe uprawnienia (np. jest właścicielem)."
    elif isinstance(error, app_commands.MissingPermissions):
        msg = "❌ Nie masz uprawnień do użycia tej komendy."
    else:
        msg = f"❌ Wystąpił błąd: {error}"

    if interaction.response.is_done():
        await interaction.followup.send(msg, ephemeral=True)
    else:
        await interaction.response.send_message(msg, ephemeral=True)


keep_alive()
bot.run(TOKEN)