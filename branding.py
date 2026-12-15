"""
BumpBoard - branding.
By Shivam / Alter Devs.

One place for the name, credits, colours and shared embed style, so every message
the bot sends carries the same signature.
"""

import os
import sys

import discord

BRAND_NAME = "BumpBoard"
AUTHOR = "Shivam"
TEAM = "Alter Devs"
CREDIT = f"By {AUTHOR} / {TEAM}"
VERSION = "2.0.0"
TAGLINE = "Server Listing & Bump Network"

FOOTER = f"{BRAND_NAME} • {CREDIT}"

GOLD = discord.Colour(0xD4AF37)
GOLD_LIGHT = discord.Colour(0xFFE282)
GOLD_DARK = discord.Colour(0x8C6816)

ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
BANNER_PATH = os.path.join(ASSET_DIR, "banner.png")
LOGO_PATH = os.path.join(ASSET_DIR, "logo.png")


class BEmbed(discord.Embed):
    """discord.Embed that is gold by default and always signed with the brand footer."""

    def __init__(self, *args, **kwargs):
        if "color" not in kwargs and "colour" not in kwargs:
            kwargs["colour"] = GOLD
        super().__init__(*args, **kwargs)
        self.set_footer(text=FOOTER)


def console_banner() -> str:
    """Gold ASCII banner printed on startup (ANSI colours; harmless if unsupported)."""
    lines = [
        f"♛  {BRAND_NAME.upper()}  v{VERSION}",
        TAGLINE,
        CREDIT,
    ]
    width = max(len(s) for s in lines) + 6
    gold = "\033[38;5;220m" if sys.stdout.isatty() else ""
    dim = "\033[38;5;178m" if sys.stdout.isatty() else ""
    reset = "\033[0m" if sys.stdout.isatty() else ""
    out = [f"{gold}╔{'═' * width}╗"]
    for i, s in enumerate(lines):
        out.append(f"{gold}║{dim if i else gold}{s.center(width)}{gold}║")
    out.append(f"╚{'═' * width}╝{reset}")
    return "\n".join(out)
