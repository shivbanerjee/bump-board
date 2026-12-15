"""
BumpBoard - /about showcase panel (Components V2).  By Shivam / Alter Devs.

Container (gold accent)
  ├─ MediaGallery: banner artwork
  ├─ TextDisplay:  name, version, tagline
  ├─ Separator
  ├─ TextDisplay:  live stats
  ├─ Separator
  ├─ Section:      credits + bot avatar
  └─ ActionRow:    link buttons (if configured)
"""

import os
import platform
from typing import Optional

import discord

from branding import (
    AUTHOR, BANNER_PATH, BRAND_NAME, FOOTER, GOLD, TAGLINE, TEAM, VERSION,
)
from emoji_manager import EMOJIS

SUPPORT_URL = os.getenv("SUPPORT_URL", "")
INVITE_URL = os.getenv("BOT_INVITE_URL", "")
BANNER_NAME = "banner.png"


def banner_file() -> Optional[discord.File]:
    """Fresh discord.File for the banner (files can only be sent once), or None if missing."""
    if os.path.exists(BANNER_PATH):
        return discord.File(BANNER_PATH, filename=BANNER_NAME)
    return None


def fmt_duration(seconds: int) -> str:
    d, rem = divmod(max(int(seconds), 0), 86400)
    h, rem = divmod(rem, 3600)
    m, _ = divmod(rem, 60)
    parts = []
    if d:
        parts.append(f"{d}d")
    if h or d:
        parts.append(f"{h}h")
    parts.append(f"{m}m")
    return " ".join(parts)


class AboutView(discord.ui.LayoutView):
    def __init__(self, stats: dict, avatar_url: Optional[str] = None, with_banner: bool = True):
        super().__init__(timeout=None)
        e = EMOJIS.get

        container = discord.ui.Container(accent_colour=GOLD)

        if with_banner:
            container.add_item(discord.ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{BANNER_NAME}")))
            container.add_item(discord.ui.Separator(visible=False, spacing=discord.SeparatorSpacing.small))

        container.add_item(discord.ui.TextDisplay(
            f"## {e('crown')} {BRAND_NAME} `v{VERSION}`\n"
            f"{TAGLINE}. List your community, bump it every 2 hours and get discovered "
            f"by thousands."
        ))
        container.add_item(discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large))

        container.add_item(discord.ui.TextDisplay(
            f"{e('stats')} **Servers** `{stats['servers']:,}`   {e('star')} **Listed** `{stats['listed']:,}`\n"
            f"{e('bump')} **Total bumps** `{stats['bumps']:,}`   {e('info')} **Latency** `{stats['latency']} ms`\n"
            f"{e('shield')} **Uptime** `{fmt_duration(stats['uptime'])}`"
        ))
        container.add_item(discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large))

        credits = discord.ui.TextDisplay(
            f"### {e('crown')} Crafted by\n"
            f"**{AUTHOR}** • **{TEAM}**\n"
            f"-# discord.py {discord.__version__} • Python {platform.python_version()}"
        )
        if avatar_url:
            container.add_item(discord.ui.Section(credits, accessory=discord.ui.Thumbnail(avatar_url)))
        else:
            container.add_item(credits)

        links = []
        if SUPPORT_URL:
            links.append(discord.ui.Button(label="Support server", url=SUPPORT_URL, emoji=EMOJIS.partial("help")))
        if INVITE_URL:
            links.append(discord.ui.Button(label="Invite BumpBoard", url=INVITE_URL, emoji=EMOJIS.partial("crown")))
        if links:
            container.add_item(discord.ui.ActionRow(*links))

        container.add_item(discord.ui.TextDisplay(f"-# {FOOTER}"))
        self.add_item(container)
