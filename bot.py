"""
BumpBoard - a Discord server listing / bump bot.

How it works:
  1. A server admin runs /setup, picks a channel and writes a description + invite link.
  2. Anyone with Manage Server can run /bump or !bump (2 hour cooldown per server).
  3. A bump posts the server's ad embed into every other opted-in server's ad channel
     and moves the server to the top of the /browse list.
  4. /browse lets members page through listed servers.
  5. Prefix commands work too (default "!"), and admins can change the prefix with !setprefix.
  6. Mentioning the bot on its own shows an info embed with the current prefix.

Requires: discord.py 2.6+, python-dotenv, aiosqlite

By Shivam / Alter Devs.
Needs the MESSAGE CONTENT intent enabled in the Developer Portal for prefix commands.
"""

import asyncio
import os
import re
import time
from contextlib import asynccontextmanager
from typing import Dict, List, Optional, Tuple

import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands, tasks
from dotenv import load_dotenv

load_dotenv()

from emoji_manager import EMOJIS  # noqa: E402  (after load_dotenv so env vars are set)
from help_panel import HelpView  # noqa: E402
from about_panel import AboutView, banner_file  # noqa: E402
from branding import (  # noqa: E402
    BEmbed, BRAND_NAME, CREDIT, GOLD, TAGLINE, VERSION, console_banner,
)

TOKEN = os.getenv("DISCORD_TOKEN")
DEFAULT_PREFIX = os.getenv("DEFAULT_PREFIX", "!")
MAX_PREFIX_LEN = 5
DB_PATH = os.getenv("DB_PATH", "bumpboard.db")
START_TIME = time.time()


def _int_env(name: str) -> int:
    try:
        return int(os.getenv(name, "0") or 0)
    except ValueError:
        return 0


OWNER_ID = _int_env("OWNER_ID")                    # your Discord user ID (for ban/unban/sync)
REPORT_CHANNEL_ID = _int_env("REPORT_CHANNEL_ID")  # channel where reports are sent
MIN_MEMBERS = _int_env("MIN_MEMBERS")              # optional minimum member count to list

BUMP_COOLDOWN = 2 * 60 * 60        # 2 hours
MAX_DESC = 500
INVITE_RE = re.compile(r"^(https?://)?(www\.)?(discord\.gg|discord(app)?\.com/invite)/[A-Za-z0-9-]+/?$")

# guild_id -> custom prefix (loaded from the DB at startup)
PREFIX_CACHE: Dict[int, str] = {}


async def get_prefix(_bot: commands.Bot, message: discord.Message):
    prefix = DEFAULT_PREFIX
    if message.guild:
        prefix = PREFIX_CACHE.get(message.guild.id, DEFAULT_PREFIX)
    return commands.when_mentioned_or(prefix)(_bot, message)


intents = discord.Intents.default()
intents.message_content = True   # required for prefix commands (enable it in the Developer Portal too)
bot = commands.Bot(command_prefix=get_prefix, intents=intents, help_command=None)


# ----------------------------------------------------------------- database
SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    guild_id     INTEGER PRIMARY KEY,
    channel_id   INTEGER NOT NULL,
    description  TEXT NOT NULL,
    invite       TEXT NOT NULL,
    category     TEXT NOT NULL DEFAULT 'General',
    last_bump    INTEGER NOT NULL DEFAULT 0,
    bump_count   INTEGER NOT NULL DEFAULT 0,
    reminder     INTEGER NOT NULL DEFAULT 1,
    reminded     INTEGER NOT NULL DEFAULT 1,
    bump_channel INTEGER
);
CREATE TABLE IF NOT EXISTS bans (
    guild_id INTEGER PRIMARY KEY,
    reason   TEXT
);
CREATE TABLE IF NOT EXISTS prefixes (
    guild_id INTEGER PRIMARY KEY,
    prefix   TEXT NOT NULL
);
"""


@asynccontextmanager
async def get_db():
    """Open a SQLite connection (rows behave like dicts) and close it afterwards."""
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        yield conn


@bot.event
async def setup_hook():
    async with get_db() as conn:
        await conn.executescript(SCHEMA)
        await conn.commit()
        cur = await conn.execute("SELECT guild_id, prefix FROM prefixes")
        for r in await cur.fetchall():
            PREFIX_CACHE[r["guild_id"]] = r["prefix"]
    await EMOJIS.load(bot)  # uploads the gold/black emoji on first run
    await bot.tree.sync()
    bump_reminder.start()
    rotate_presence.start()
    print(console_banner())


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} ({bot.user.id}) • {len(bot.guilds)} servers • {CREDIT}")


# ------------------------------------------------------------------ helpers
CATEGORIES = [
    "General", "Gaming", "Anime", "Art", "Music", "Programming",
    "Study", "Roleplay", "Community", "Memes", "Other",
]


def normalize_invite(link: str) -> str:
    link = link.strip()
    return link if link.startswith("http") else f"https://{link}"


def ad_embed(guild: Optional[discord.Guild], row, join_field: bool = True) -> BEmbed:
    name = guild.name if guild else f"Server {row['guild_id']}"
    embed = BEmbed(
        title=name[:256],
        description=row["description"],
        url=normalize_invite(row["invite"]),
        color=GOLD,
    )
    if guild:
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        if guild.member_count:
            embed.add_field(name="Members", value=f"{guild.member_count:,}")
    embed.add_field(name="Category", value=row["category"])
    embed.add_field(name="Bumps", value=f"{row['bump_count']:,}")
    if join_field:
        embed.add_field(name="Join", value=f"[Click here]({normalize_invite(row['invite'])})")
    embed.set_footer(text=f"Listed with {BRAND_NAME} • {CREDIT}")
    return embed


def ad_view(row) -> discord.ui.View:
    """A 'Join server' link button shown under delivered ads."""
    view = discord.ui.View(timeout=None)
    view.add_item(discord.ui.Button(
        label="Join server", url=normalize_invite(row["invite"]), emoji=EMOJIS.partial("crown"),
    ))
    return view


def fmt_remaining(seconds: int) -> str:
    h, rem = divmod(max(seconds, 0), 3600)
    m, s = divmod(rem, 60)
    parts = []
    if h:
        parts.append(f"{h}h")
    if m:
        parts.append(f"{m}m")
    if not h and s:
        parts.append(f"{s}s")
    return " ".join(parts) or "0s"


async def is_banned(conn, guild_id: int) -> bool:
    cur = await conn.execute("SELECT 1 FROM bans WHERE guild_id = ?", (guild_id,))
    return await cur.fetchone() is not None


async def is_owner(user: discord.abc.User) -> bool:
    return (OWNER_ID and user.id == OWNER_ID) or await bot.is_owner(user)


def prefix_for(guild: Optional[discord.Guild]) -> str:
    return PREFIX_CACHE.get(guild.id, DEFAULT_PREFIX) if guild else DEFAULT_PREFIX


def info_embed(guild: Optional[discord.Guild]) -> discord.Embed:
    """The embed shown when someone mentions the bot."""
    e = EMOJIS.get
    p = prefix_for(guild)
    embed = BEmbed(
        title=f"{e('crown')} BumpBoard",
        description=(
            f"Hey! I help communities grow: **list** your server, **bump** it every 2 hours "
            f"and get discovered.\n\n"
            f"{e('shield')} **Prefix here:** `{p}`  •  slash commands work everywhere"
        ),
        color=GOLD,
    )
    embed.add_field(
        name=f"{e('star')} Quick start",
        value=(
            f"{e('setup')} `/setup` - list your server\n"
            f"{e('bump')} `/bump` or `{p}bump` - post your ad (every 2h)\n"
            f"{e('browse')} `/browse` - discover servers\n"
            f"{e('stats')} `{p}stats` - your bump stats"
        ),
        inline=False,
    )
    embed.add_field(
        name=f"{e('info')} Need more?",
        value=f"`/help` or `{p}help` opens the full guide.\nAdmins can change the prefix with `{p}setprefix <new>`.",
        inline=False,
    )
    if bot.user:
        embed.set_thumbnail(url=bot.user.display_avatar.url)
    return embed


# --------------------------------------------------------- bump core logic
async def claim_bump(guild: discord.Guild, channel_id: int) -> Tuple[str, object]:
    """
    Atomically start a bump. Returns (status, data):
      ("banned", None) | ("unlisted", None) | ("cooldown", seconds_left) | ("ok", (row, targets))
    """
    async with get_db() as conn:
        if await is_banned(conn, guild.id):
            return "banned", None

        now = int(time.time())
        # Atomic claim: only succeeds if the cooldown has passed, so two quick bumps can't both win.
        cur = await conn.execute(
            """UPDATE listings SET last_bump = ?, bump_count = bump_count + 1,
               reminded = 0, bump_channel = ?
               WHERE guild_id = ? AND last_bump + ? <= ?""",
            (now, channel_id, guild.id, BUMP_COOLDOWN, now),
        )
        await conn.commit()

        cur2 = await conn.execute("SELECT * FROM listings WHERE guild_id = ?", (guild.id,))
        row = await cur2.fetchone()
        if row is None:
            return "unlisted", None
        if cur.rowcount == 0:
            return "cooldown", row["last_bump"] + BUMP_COOLDOWN - now

        cur3 = await conn.execute(
            "SELECT * FROM listings WHERE guild_id != ? AND guild_id NOT IN (SELECT guild_id FROM bans)",
            (guild.id,),
        )
        targets = await cur3.fetchall()
        return "ok", (dict(row), [dict(t) for t in targets])


async def deliver_ad(guild: discord.Guild, row: dict, targets: List[dict]) -> Tuple[int, int]:
    """Post the ad to every target. Returns (sent, failed)."""
    embed = ad_embed(guild, row, join_field=False)
    sent = failed = 0
    dead: List[int] = []
    for t in targets:
        ch = bot.get_channel(t["channel_id"])
        if ch is None:
            failed += 1
            continue
        try:
            await ch.send(embed=embed, view=ad_view(row), allowed_mentions=discord.AllowedMentions.none())
            sent += 1
        except discord.NotFound:          # channel was deleted
            failed += 1
            dead.append(t["guild_id"])
        except discord.Forbidden:         # lost permissions
            failed += 1
        except discord.HTTPException:
            failed += 1
        await asyncio.sleep(0.6)  # stay well under rate limits

    if dead:  # clean up listings whose ad channel no longer exists
        async with get_db() as conn:
            await conn.executemany("DELETE FROM listings WHERE guild_id = ?", [(g,) for g in dead])
            await conn.commit()
    return sent, failed


def result_embed(sent: int, failed: int) -> discord.Embed:
    done = BEmbed(
        title=f"{EMOJIS.get('bump')} Bump successful!",
        description=f"Your ad was delivered to **{sent}** servers.\nYou can bump again in 2 hours.",
        color=GOLD,
    )
    if failed:
        done.set_footer(text=f"{failed} servers couldn't receive the ad • {CREDIT}")
    return done


BUMP_MESSAGES = {
    "banned": "This server is banned from the listing.",
    "unlisted": "Run `/setup` first to list your server.",
}


# ------------------------------------------------- shared command logic
def match_category(text: str) -> Optional[str]:
    for c in CATEGORIES:
        if c.lower() == text.strip().lower():
            return c
    return None


async def save_listing(guild: discord.Guild, channel: discord.TextChannel, description: str,
                       invite: str, category: str) -> Tuple[Optional[str], Optional[dict]]:
    """Validate and save a listing. Returns (error_message, row)."""
    invite, description = invite.strip(), description.strip()
    if not INVITE_RE.match(invite):
        return "That doesn't look like a valid Discord invite link (e.g. `https://discord.gg/abc123`).", None
    if not (20 <= len(description) <= MAX_DESC):
        return f"The description must be 20-{MAX_DESC} characters (yours is {len(description)}).", None
    if "@everyone" in description or "@here" in description:
        return "Mass mentions aren't allowed in ads.", None
    if MIN_MEMBERS and (guild.member_count or 0) < MIN_MEMBERS:
        return f"Your server needs at least {MIN_MEMBERS} members to be listed.", None

    perms = channel.permissions_for(guild.me)
    if not (perms.view_channel and perms.send_messages and perms.embed_links):
        return f"I need **View Channel**, **Send Messages** and **Embed Links** in {channel.mention}.", None

    async with get_db() as conn:
        if await is_banned(conn, guild.id):
            return "This server is banned from the listing.", None
        await conn.execute(
            """INSERT INTO listings (guild_id, channel_id, description, invite, category)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(guild_id) DO UPDATE SET
                 channel_id=excluded.channel_id, description=excluded.description,
                 invite=excluded.invite, category=excluded.category""",
            (guild.id, channel.id, description, invite, category),
        )
        await conn.commit()
        cur = await conn.execute("SELECT * FROM listings WHERE guild_id = ?", (guild.id,))
        return None, dict(await cur.fetchone())


async def fetch_listings(category: Optional[str]) -> List[dict]:
    q = "SELECT * FROM listings WHERE guild_id NOT IN (SELECT guild_id FROM bans)"
    args: list = []
    if category:
        q += " AND category = ?"
        args.append(category)
    q += " ORDER BY last_bump DESC"
    async with get_db() as conn:
        cur = await conn.execute(q, args)
        return [dict(r) for r in await cur.fetchall()]


async def set_reminder(guild_id: int, enabled: bool) -> bool:
    async with get_db() as conn:
        cur = await conn.execute("UPDATE listings SET reminder = ? WHERE guild_id = ?", (int(enabled), guild_id))
        await conn.commit()
        return cur.rowcount > 0


async def remove_listing(guild_id: int) -> None:
    async with get_db() as conn:
        await conn.execute("DELETE FROM listings WHERE guild_id = ?", (guild_id,))
        await conn.commit()


async def post_report(reporter: discord.abc.User, server_id: str, reason: str) -> Optional[str]:
    """Send a report to the moderators. Returns an error message, or None on success."""
    sid = server_id.strip()
    if not sid.isdigit():
        return "The server ID should be a number."
    if not (10 <= len(reason) <= 500):
        return "The reason must be 10-500 characters."
    ch = bot.get_channel(REPORT_CHANNEL_ID) if REPORT_CHANNEL_ID else None
    if ch is None:
        return "Reporting isn't configured on this bot."
    e = BEmbed(title=f"{EMOJIS.get('report')} New report", color=discord.Color.red())
    e.add_field(name="Reported server ID", value=sid)
    e.add_field(name="Reporter", value=f"{reporter} ({reporter.id})")
    e.add_field(name="Reason", value=reason, inline=False)
    await ch.send(embed=e, allowed_mentions=discord.AllowedMentions.none())
    return None


async def ban_guild(server_id: str, reason: str) -> Optional[str]:
    if not server_id.strip().isdigit():
        return "The server ID should be a number."
    gid = int(server_id)
    async with get_db() as conn:
        await conn.execute("INSERT OR REPLACE INTO bans (guild_id, reason) VALUES (?, ?)", (gid, reason))
        await conn.execute("DELETE FROM listings WHERE guild_id = ?", (gid,))
        await conn.commit()
    return None


async def unban_guild(server_id: str) -> Optional[str]:
    if not server_id.strip().isdigit():
        return "The server ID should be a number."
    async with get_db() as conn:
        await conn.execute("DELETE FROM bans WHERE guild_id = ?", (int(server_id),))
        await conn.commit()
    return None


async def get_listing(guild_id: int) -> Optional[dict]:
    async with get_db() as conn:
        cur = await conn.execute("SELECT * FROM listings WHERE guild_id = ?", (guild_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def global_stats() -> dict:
    async with get_db() as conn:
        cur = await conn.execute("SELECT COUNT(*) AS n, COALESCE(SUM(bump_count), 0) AS b FROM listings")
        r = await cur.fetchone()
    lat = bot.latency
    return {
        "servers": len(bot.guilds),
        "listed": r["n"],
        "bumps": r["b"],
        "latency": 0 if lat != lat else round(lat * 1000),   # NaN before the first heartbeat
        "uptime": int(time.time() - START_TIME),
    }


async def build_about():
    """(view, file) for the /about panel."""
    file = banner_file()
    avatar = bot.user.display_avatar.url if bot.user else None
    return AboutView(await global_stats(), avatar_url=avatar, with_banner=file is not None), file


async def leaderboard_embed() -> BEmbed:
    async with get_db() as conn:
        cur = await conn.execute(
            """SELECT * FROM listings WHERE guild_id NOT IN (SELECT guild_id FROM bans)
               ORDER BY bump_count DESC, last_bump DESC LIMIT 10"""
        )
        rows = await cur.fetchall()
    e = BEmbed(title=f"{EMOJIS.get('crown')} Top Servers")
    if not rows:
        e.description = "Nobody has bumped yet. Be the first with `/bump`!"
        return e
    medals = {1: EMOJIS.get("crown"), 2: "🥈", 3: "🥉"}
    lines = []
    for i, r in enumerate(rows, 1):
        g = bot.get_guild(r["guild_id"])
        name = (g.name if g else f"Server {r['guild_id']}")[:40]
        name = discord.utils.escape_markdown(name).replace("[", "(").replace("]", ")")
        mark = medals.get(i, f"`{i:>2}.`")
        lines.append(f"{mark} **[{name}]({normalize_invite(r['invite'])})**\n"
                     f"-# {r['category']} • {r['bump_count']:,} bumps")
    e.description = "\n".join(lines)
    return e


def ping_embed() -> BEmbed:
    lat = bot.latency
    ms = 0 if lat != lat else round(lat * 1000)
    return BEmbed(title=f"{EMOJIS.get('bump')} Pong!", description=f"Gateway latency: **{ms} ms**")


# ----------------------------------------------------------- slash commands
category_choices = [app_commands.Choice(name=c, value=c) for c in CATEGORIES]


@bot.tree.command(name="setup", description="List your server and choose where other servers' ads appear.")
@app_commands.describe(
    channel="Channel where ads from other servers will be posted",
    description=f"Your server ad (max {MAX_DESC} characters)",
    invite="A permanent Discord invite link to your server",
    category="What your server is about",
)
@app_commands.choices(category=category_choices)
@app_commands.checks.has_permissions(manage_guild=True)
@app_commands.guild_only()
async def setup_cmd(
    interaction: discord.Interaction,
    channel: discord.TextChannel,
    description: app_commands.Range[str, 20, MAX_DESC],
    invite: str,
    category: app_commands.Choice[str],
):
    err, row = await save_listing(interaction.guild, channel, description, invite, category.value)
    if err:
        return await interaction.response.send_message(err, ephemeral=True)
    await interaction.response.send_message(
        "Your server is listed! Here's your ad preview. Use `/bump` to push it out.",
        embed=ad_embed(interaction.guild, row),
        ephemeral=True,
    )

@bot.tree.command(name="bump", description="Post your server's ad to all listed servers (every 2 hours).")
@app_commands.checks.has_permissions(manage_guild=True)
@app_commands.guild_only()
async def bump(interaction: discord.Interaction):
    guild = interaction.guild
    status, data = await claim_bump(guild, interaction.channel_id)
    if status in BUMP_MESSAGES:
        return await interaction.response.send_message(BUMP_MESSAGES[status], ephemeral=True)
    if status == "cooldown":
        return await interaction.response.send_message(
            f"Too soon! You can bump again in **{fmt_remaining(data)}**.", ephemeral=True
        )

    row, targets = data
    await interaction.response.send_message(f"Bumping to {len(targets)} servers...")
    sent, failed = await deliver_ad(guild, row, targets)
    embed = result_embed(sent, failed)
    try:
        await interaction.edit_original_response(content=None, embed=embed)
    except discord.HTTPException:
        # the interaction token expires after 15 minutes on very large bumps
        try:
            await interaction.channel.send(embed=embed)
        except discord.HTTPException:
            pass


@bot.tree.command(name="browse", description="Browse listed servers, most recently bumped first.")
@app_commands.choices(category=category_choices)
@app_commands.guild_only()
async def browse(interaction: discord.Interaction, category: Optional[app_commands.Choice[str]] = None):
    rows = await fetch_listings(category.value if category else None)
    if not rows:
        return await interaction.response.send_message("No servers listed yet.", ephemeral=True)

    view = BrowseView(rows, interaction.user.id)
    await interaction.response.send_message(embed=view.current_embed(), view=view)
    view.message = await interaction.original_response()


class BrowseView(discord.ui.View):
    def __init__(self, rows, user_id: int):
        super().__init__(timeout=180)
        self.rows = rows
        self.user_id = user_id
        self.i = 0
        self.message: Optional[discord.Message] = None

    def current_embed(self) -> discord.Embed:
        row = self.rows[self.i]
        e = ad_embed(bot.get_guild(row["guild_id"]), row)
        e.set_footer(text=f"{self.i + 1}/{len(self.rows)} • {BRAND_NAME} • {CREDIT}")
        return e

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("Run `/browse` yourself to page through.", ephemeral=True)
            return False
        return True

    async def on_timeout(self) -> None:
        for child in self.children:
            child.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass

    @discord.ui.button(label="Prev", style=discord.ButtonStyle.secondary)
    async def prev(self, interaction: discord.Interaction, _):
        self.i = (self.i - 1) % len(self.rows)
        await interaction.response.edit_message(embed=self.current_embed(), view=self)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary)
    async def next(self, interaction: discord.Interaction, _):
        self.i = (self.i + 1) % len(self.rows)
        await interaction.response.edit_message(embed=self.current_embed(), view=self)


async def stats_embed(guild_id: int) -> Optional[discord.Embed]:
    async with get_db() as conn:
        cur = await conn.execute("SELECT * FROM listings WHERE guild_id = ?", (guild_id,))
        row = await cur.fetchone()
        cur = await conn.execute("SELECT COUNT(*) AS n FROM listings")
        total = (await cur.fetchone())["n"]
    if row is None:
        return None
    remaining = row["last_bump"] + BUMP_COOLDOWN - int(time.time())
    status = "Ready to bump!" if remaining <= 0 else f"Next bump in {fmt_remaining(remaining)}"
    e = BEmbed(title=f"{EMOJIS.get('stats')} Listing stats", color=GOLD)
    e.add_field(name="Total bumps", value=str(row["bump_count"]))
    e.add_field(name="Status", value=status)
    e.add_field(name="Servers listed", value=str(total))
    return e


@bot.tree.command(name="stats", description="Show your server's listing stats.")
@app_commands.guild_only()
async def stats(interaction: discord.Interaction):
    e = await stats_embed(interaction.guild_id)
    if e is None:
        return await interaction.response.send_message("This server isn't listed. Use `/setup`.", ephemeral=True)
    await interaction.response.send_message(embed=e, ephemeral=True)


@bot.tree.command(name="reminder", description="Toggle the 'you can bump again' reminder.")
@app_commands.checks.has_permissions(manage_guild=True)
@app_commands.guild_only()
async def reminder(interaction: discord.Interaction, enabled: bool):
    if not await set_reminder(interaction.guild_id, enabled):
        return await interaction.response.send_message("Run `/setup` first.", ephemeral=True)
    await interaction.response.send_message(f"Bump reminders {'enabled' if enabled else 'disabled'}.", ephemeral=True)


@bot.tree.command(name="unlist", description="Remove your server from the listing and stop receiving ads.")
@app_commands.checks.has_permissions(manage_guild=True)
@app_commands.guild_only()
async def unlist(interaction: discord.Interaction):
    await remove_listing(interaction.guild_id)
    await interaction.response.send_message("Your server has been removed from the listing.", ephemeral=True)


@bot.tree.command(name="report", description="Report a listed server (spam, scams, NSFW in ads, etc).")
@app_commands.describe(server_id="ID of the server you're reporting", reason="What's wrong with it?")
@app_commands.checks.cooldown(1, 60.0, key=lambda i: i.user.id)
async def report(interaction: discord.Interaction, server_id: str, reason: app_commands.Range[str, 10, 500]):
    err = await post_report(interaction.user, server_id, reason)
    if err:
        return await interaction.response.send_message(err, ephemeral=True)
    await interaction.response.send_message("Thanks, your report was sent to the moderators.", ephemeral=True)


@bot.tree.command(name="help", description="How to use BumpBoard.")
async def help_cmd(interaction: discord.Interaction):
    avatar = bot.user.display_avatar.url if bot.user else None
    view = HelpView(interaction.user.id, avatar_url=avatar)
    await interaction.response.send_message(view=view)
    view.message = await interaction.original_response()


@bot.tree.command(name="about", description="About BumpBoard, live stats and credits.")
async def about_cmd(interaction: discord.Interaction):
    view, file = await build_about()
    if file:
        await interaction.response.send_message(view=view, file=file)
    else:
        await interaction.response.send_message(view=view)


@bot.tree.command(name="ping", description="Check the bot's latency.")
async def ping_cmd(interaction: discord.Interaction):
    await interaction.response.send_message(embed=ping_embed())


@bot.tree.command(name="leaderboard", description="The 10 most-bumped servers.")
async def leaderboard_cmd(interaction: discord.Interaction):
    await interaction.response.send_message(embed=await leaderboard_embed())


@bot.tree.command(name="preview", description="See exactly how your server's ad looks.")
@app_commands.guild_only()
async def preview_cmd(interaction: discord.Interaction):
    row = await get_listing(interaction.guild_id)
    if row is None:
        return await interaction.response.send_message("Run `/setup` first to list your server.", ephemeral=True)
    await interaction.response.send_message(
        embed=ad_embed(interaction.guild, row, join_field=False), view=ad_view(row), ephemeral=True
    )


# ---------------------------------------------------- owner slash moderation
def owner_only():
    async def predicate(interaction: discord.Interaction) -> bool:
        return await is_owner(interaction.user)
    return app_commands.check(predicate)


@bot.tree.command(name="ban_server", description="(Owner) Ban a server from the listing.")
@owner_only()
async def ban_server(interaction: discord.Interaction, server_id: str, reason: str = "No reason given"):
    err = await ban_guild(server_id, reason)
    if err:
        return await interaction.response.send_message(err, ephemeral=True)
    await interaction.response.send_message(f"Banned server `{server_id.strip()}`.", ephemeral=True)


@bot.tree.command(name="unban_server", description="(Owner) Unban a server.")
@owner_only()
async def unban_server(interaction: discord.Interaction, server_id: str):
    err = await unban_guild(server_id)
    if err:
        return await interaction.response.send_message(err, ephemeral=True)
    await interaction.response.send_message("Unbanned.", ephemeral=True)


# ------------------------------------------------------------ prefix commands
@bot.command(name="help")
async def help_prefix(ctx: commands.Context):
    view = HelpView(ctx.author.id, avatar_url=bot.user.display_avatar.url if bot.user else None)
    view.message = await ctx.send(view=view)


@bot.command(name="prefix")
@commands.guild_only()
async def prefix_show(ctx: commands.Context):
    p = prefix_for(ctx.guild)
    e = EMOJIS.get
    embed = BEmbed(
        title=f"{e('shield')} Server prefix",
        description=f"My prefix here is `{p}`\nChange it with `{p}setprefix <new prefix>`.",
        color=GOLD,
    )
    await ctx.send(embed=embed)


@bot.command(name="setprefix", aliases=["changeprefix"])
@commands.guild_only()
@commands.has_guild_permissions(manage_guild=True)
async def setprefix(ctx: commands.Context, new_prefix: Optional[str] = None):
    e = EMOJIS.get
    if new_prefix is None:
        return await ctx.send(embed=BEmbed(
            description=f"{e('info')} Usage: `{prefix_for(ctx.guild)}setprefix <new prefix>` "
                        f"(1-{MAX_PREFIX_LEN} characters, no spaces).",
            color=GOLD,
        ))
    if len(new_prefix) > MAX_PREFIX_LEN or "`" in new_prefix or "\\" in new_prefix:
        return await ctx.send(embed=BEmbed(
            description=f"{e('unlist')} The prefix must be at most {MAX_PREFIX_LEN} characters "
                        f"and can't contain backticks or backslashes.",
            color=discord.Color.red(),
        ))

    async with get_db() as conn:
        if new_prefix == DEFAULT_PREFIX:
            await conn.execute("DELETE FROM prefixes WHERE guild_id = ?", (ctx.guild.id,))
            PREFIX_CACHE.pop(ctx.guild.id, None)
        else:
            await conn.execute(
                "INSERT INTO prefixes (guild_id, prefix) VALUES (?, ?) "
                "ON CONFLICT(guild_id) DO UPDATE SET prefix = excluded.prefix",
                (ctx.guild.id, new_prefix),
            )
            PREFIX_CACHE[ctx.guild.id] = new_prefix
        await conn.commit()

    await ctx.send(embed=BEmbed(
        title=f"{e('crown')} Prefix updated",
        description=f"New prefix: `{new_prefix}`\nTry `{new_prefix}help`.",
        color=GOLD,
    ))


@bot.command(name="bump")
@commands.guild_only()
@commands.has_guild_permissions(manage_guild=True)
async def bump_prefix(ctx: commands.Context):
    status, data = await claim_bump(ctx.guild, ctx.channel.id)
    if status in BUMP_MESSAGES:
        return await ctx.send(BUMP_MESSAGES[status])
    if status == "cooldown":
        return await ctx.send(f"Too soon! You can bump again in **{fmt_remaining(data)}**.")

    row, targets = data
    msg = await ctx.send(f"Bumping to {len(targets)} servers...")
    sent, failed = await deliver_ad(ctx.guild, row, targets)
    try:
        await msg.edit(content=None, embed=result_embed(sent, failed))
    except discord.HTTPException:
        await ctx.send(embed=result_embed(sent, failed))


@bot.command(name="stats")
@commands.guild_only()
async def stats_prefix(ctx: commands.Context):
    e = await stats_embed(ctx.guild.id)
    if e is None:
        return await ctx.send("This server isn't listed. Use `/setup`.")
    await ctx.send(embed=e)


def owner_check():
    async def predicate(ctx: commands.Context) -> bool:
        if await is_owner(ctx.author):
            return True
        raise commands.NotOwner()
    return commands.check(predicate)


@bot.command(name="setup", usage="<#channel> <category> <invite> <description>")
@commands.guild_only()
@commands.has_guild_permissions(manage_guild=True)
async def setup_prefix(ctx: commands.Context, channel: discord.TextChannel, category: str,
                       invite: str, *, description: str):
    cat = match_category(category)
    if cat is None:
        return await ctx.send(f"Unknown category `{category}`. Choose one of: {', '.join(CATEGORIES)}")
    err, row = await save_listing(ctx.guild, channel, description, invite, cat)
    if err:
        return await ctx.send(err)
    await ctx.send(
        f"Your server is listed! Here's your ad preview. Use `{prefix_for(ctx.guild)}bump` to push it out.",
        embed=ad_embed(ctx.guild, row),
    )


@bot.command(name="browse", usage="[category]")
@commands.guild_only()
async def browse_prefix(ctx: commands.Context, category: Optional[str] = None):
    cat = None
    if category:
        cat = match_category(category)
        if cat is None:
            return await ctx.send(f"Unknown category `{category}`. Choose one of: {', '.join(CATEGORIES)}")
    rows = await fetch_listings(cat)
    if not rows:
        return await ctx.send("No servers listed yet.")
    view = BrowseView(rows, ctx.author.id)
    view.message = await ctx.send(embed=view.current_embed(), view=view)


@bot.command(name="reminder", usage="<on|off>")
@commands.guild_only()
@commands.has_guild_permissions(manage_guild=True)
async def reminder_prefix(ctx: commands.Context, enabled: bool):
    if not await set_reminder(ctx.guild.id, enabled):
        return await ctx.send("Run `/setup` first.")
    await ctx.send(f"Bump reminders {'enabled' if enabled else 'disabled'}.")


@bot.command(name="unlist")
@commands.guild_only()
@commands.has_guild_permissions(manage_guild=True)
async def unlist_prefix(ctx: commands.Context):
    await remove_listing(ctx.guild.id)
    await ctx.send("Your server has been removed from the listing.")


@bot.command(name="report", usage="<server id> <reason>")
@commands.cooldown(1, 60.0, commands.BucketType.user)
async def report_prefix(ctx: commands.Context, server_id: str, *, reason: str):
    err = await post_report(ctx.author, server_id, reason)
    await ctx.send(err or "Thanks, your report was sent to the moderators.")


@bot.command(name="ban_server", usage="<server id> [reason]")
@owner_check()
async def ban_server_prefix(ctx: commands.Context, server_id: str, *, reason: str = "No reason given"):
    err = await ban_guild(server_id, reason)
    await ctx.send(err or f"Banned server `{server_id.strip()}`.")


@bot.command(name="unban_server", usage="<server id>")
@owner_check()
async def unban_server_prefix(ctx: commands.Context, server_id: str):
    err = await unban_guild(server_id)
    await ctx.send(err or "Unbanned.")


@bot.command(name="about")
async def about_prefix(ctx: commands.Context):
    view, file = await build_about()
    if file:
        await ctx.send(view=view, file=file)
    else:
        await ctx.send(view=view)


@bot.command(name="ping")
async def ping_prefix(ctx: commands.Context):
    await ctx.send(embed=ping_embed())


@bot.command(name="leaderboard", aliases=["lb", "top"])
async def leaderboard_prefix(ctx: commands.Context):
    await ctx.send(embed=await leaderboard_embed())


@bot.command(name="preview")
@commands.guild_only()
async def preview_prefix(ctx: commands.Context):
    row = await get_listing(ctx.guild.id)
    if row is None:
        return await ctx.send("Run `/setup` first to list your server.")
    await ctx.send(embed=ad_embed(ctx.guild, row, join_field=False), view=ad_view(row))


@bot.command(name="sync")
async def sync_prefix(ctx: commands.Context):
    """Owner only: re-sync slash commands."""
    if not await is_owner(ctx.author):
        return
    synced = await bot.tree.sync()
    await ctx.send(f"Synced {len(synced)} slash commands.")


# ----------------------------------------------------- mention -> info embed
@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    if bot.user and message.content.strip() in (f"<@{bot.user.id}>", f"<@!{bot.user.id}>"):
        can_embed = True
        if message.guild:
            perms = message.channel.permissions_for(message.guild.me)
            if not perms.send_messages:
                return
            can_embed = perms.embed_links
        if can_embed:
            await message.channel.send(embed=info_embed(message.guild), reference=message,
                                       mention_author=False)
        else:
            await message.channel.send(f"My prefix here is `{prefix_for(message.guild)}`. Try `/help`.")
        return

    await bot.process_commands(message)


# ----------------------------------------------------------------- reminders
@tasks.loop(minutes=1)
async def bump_reminder():
    try:
        now = int(time.time())
        async with get_db() as conn:
            cur = await conn.execute(
                "SELECT * FROM listings WHERE reminder = 1 AND reminded = 0 AND last_bump + ? <= ?",
                (BUMP_COOLDOWN, now),
            )
            due = await cur.fetchall()
            for row in due:
                ch = bot.get_channel(row["bump_channel"] or row["channel_id"])
                if ch:
                    try:
                        await ch.send(f"{EMOJIS.get('bump')} Your server can be bumped again! Use `/bump`.")
                    except discord.HTTPException:
                        pass
                await conn.execute("UPDATE listings SET reminded = 1 WHERE guild_id = ?", (row["guild_id"],))
            await conn.commit()
    except Exception as exc:  # never let one bad run kill the loop
        print(f"[reminder] error: {exc!r}")


@bump_reminder.before_loop
async def before_reminder():
    await bot.wait_until_ready()


# ------------------------------------------------------------ rotating status
@tasks.loop(seconds=45)
async def rotate_presence():
    try:
        async with get_db() as conn:
            cur = await conn.execute("SELECT COUNT(*) AS n FROM listings")
            listed = (await cur.fetchone())["n"]
        states = [
            f"/help • {len(bot.guilds):,} servers",
            f"{listed:,} servers listed",
            CREDIT,
            f"{DEFAULT_PREFIX}help • bump every 2h",
        ]
        name = states[rotate_presence.current_loop % len(states)]
        await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.watching, name=name))
    except Exception as exc:
        print(f"[presence] error: {exc!r}")


@rotate_presence.before_loop
async def before_presence():
    await bot.wait_until_ready()


# ------------------------------------------------------------ error handling
@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        msg = "You need the **Manage Server** permission to use this."
    elif isinstance(error, app_commands.CommandOnCooldown):
        msg = f"Slow down! Try again in {fmt_remaining(int(error.retry_after) + 1)}."
    elif isinstance(error, app_commands.NoPrivateMessage):
        msg = "This command only works inside a server."
    elif isinstance(error, app_commands.CheckFailure):
        msg = "You can't use this command."
    else:
        msg = "Something went wrong. Please try again."
        print(f"Command error: {error!r}")
    try:
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)
    except discord.HTTPException:
        pass


@bot.event
async def on_command_error(ctx: commands.Context, error: commands.CommandError):
    error = getattr(error, "original", error)
    if isinstance(error, (commands.CommandNotFound, commands.NotOwner)):
        return
    if isinstance(error, commands.MissingPermissions):
        msg = "You need the **Manage Server** permission to use this."
    elif isinstance(error, commands.NoPrivateMessage):
        msg = "This command only works inside a server."
    elif isinstance(error, commands.CommandOnCooldown):
        msg = f"Slow down! Try again in {fmt_remaining(int(error.retry_after) + 1)}."
    elif isinstance(error, (commands.BadArgument, commands.MissingRequiredArgument)):
        if ctx.command and ctx.command.usage:
            msg = f"Usage: `{prefix_for(ctx.guild)}{ctx.command.name} {ctx.command.usage}`"
        else:
            msg = f"Invalid usage. Try `{prefix_for(ctx.guild)}help`."
    else:
        msg = "Something went wrong. Please try again."
        print(f"Prefix command error in {ctx.command}: {error!r}")
    try:
        await ctx.send(msg)
    except discord.HTTPException:
        pass


# Remove listings and prefixes when the bot is kicked
@bot.event
async def on_guild_remove(guild: discord.Guild):
    PREFIX_CACHE.pop(guild.id, None)
    async with get_db() as conn:
        await conn.execute("DELETE FROM listings WHERE guild_id = ?", (guild.id,))
        await conn.execute("DELETE FROM prefixes WHERE guild_id = ?", (guild.id,))
        await conn.commit()


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("Set DISCORD_TOKEN in your .env file.")
    try:
        bot.run(TOKEN)
    except discord.PrivilegedIntentsRequired:
        raise SystemExit(
            "\nMessage Content intent is off. Open https://discord.com/developers/applications -> "
            "your app -> Bot -> enable 'MESSAGE CONTENT INTENT', save, then start the bot again."
        )
