"""
Uploads the gold/black emoji in ./emojis as Discord *application emoji* (owned by the
bot itself, usable in every server and DM) and exposes them as ready-to-use strings.

If an upload fails for any reason, a plain unicode fallback is used so the bot never breaks.
"""

import os
from typing import Dict

import discord

EMOJI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "emojis")

# name (without "bb_" prefix) -> unicode fallback
FALLBACKS = {
    "help": "❔",
    "bump": "⬆️",
    "setup": "⚙️",
    "browse": "🔎",
    "stats": "📊",
    "reminder": "🔔",
    "report": "🚩",
    "unlist": "❌",
    "crown": "👑",
    "star": "⭐",
    "shield": "🛡️",
    "info": "ℹ️",
    "dot": "•",
}


class EmojiManager:
    def __init__(self) -> None:
        self._map: Dict[str, str] = {}

    def get(self, name: str) -> str:
        """Return the custom emoji string (or unicode fallback) for e.g. 'bump'."""
        return self._map.get(name) or FALLBACKS.get(name, "")

    def partial(self, name: str) -> discord.PartialEmoji:
        """PartialEmoji for use in buttons / select options."""
        return discord.PartialEmoji.from_str(self.get(name))

    async def load(self, bot: discord.Client) -> None:
        try:
            existing = {e.name: e for e in await bot.fetch_application_emojis()}
        except Exception as exc:  # network / permission problem
            print(f"[emoji] could not fetch application emoji: {exc!r}; using fallbacks")
            return

        for fallback_name in FALLBACKS:
            full = f"bb_{fallback_name}"
            emoji = existing.get(full)
            if emoji is None:
                path = os.path.join(EMOJI_DIR, f"{full}.png")
                if not os.path.exists(path):
                    continue
                try:
                    with open(path, "rb") as fh:
                        emoji = await bot.create_application_emoji(name=full, image=fh.read())
                    print(f"[emoji] uploaded {full}")
                except Exception as exc:
                    print(f"[emoji] upload failed for {full}: {exc!r}")
                    continue
            self._map[fallback_name] = str(emoji)


EMOJIS = EmojiManager()
