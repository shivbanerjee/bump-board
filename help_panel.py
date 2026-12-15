"""
/help panel built with Discord Components V2 (discord.py LayoutView).

Layout:  Container (gold accent)
           ├─ Section: title + bot avatar thumbnail
           ├─ Separator
           ├─ TextDisplay: current page
           ├─ Separator
           ├─ ActionRow: page selector
           └─ ActionRow: link buttons (only if configured)
"""

import os
from typing import Optional

import discord

from branding import FOOTER, GOLD
from emoji_manager import EMOJIS

SUPPORT_URL = os.getenv("SUPPORT_URL", "")
INVITE_URL = os.getenv("BOT_INVITE_URL", "")

PAGES = ["home", "listing", "bumping", "moderation"]


def page_text(page: str) -> str:
    e = EMOJIS.get
    if page == "listing":
        return (
            f"### {e('setup')} Listing your server\n"
            f"{e('dot')} `/setup` - choose the ad channel, write your description, add a permanent "
            f"invite and pick a category.\n"
            f"{e('dot')} `/unlist` - remove your server and stop receiving ads.\n"
            f"{e('dot')} `/stats` - total bumps, cooldown status and servers listed.\n\n"
            f"-# Needs the **Manage Server** permission. The bot needs **Send Messages** and "
            f"**Embed Links** in the ad channel."
        )
    if page == "bumping":
        return (
            f"### {e('bump')} Bumping\n"
            f"{e('dot')} `/bump` - post your ad in every listed server and move up the list. "
            f"Cooldown: **2 hours**.\n"
            f"{e('dot')} `/reminder` - toggle the \"you can bump again\" ping.\n"
            f"{e('dot')} `/browse` - page through listed servers, newest bump first. "
            f"Filter by category.\n"
            f"{e('dot')} `/leaderboard` - the 10 most-bumped servers.\n"
            f"{e('dot')} `/preview` - see exactly how your ad looks.\n"
            f"{e('dot')} `/about` and `/ping` - bot info and latency.\n\n"
            f"-# Ads never ping anyone, and mass mentions are blocked in descriptions."
        )
    if page == "moderation":
        return (
            f"### {e('shield')} Safety & moderation\n"
            f"{e('dot')} `/report` - flag a server for spam, scams or unsuitable ads.\n"
            f"{e('dot')} `/ban_server` / `/unban_server` - bot owner only.\n\n"
            f"-# Only servers that opted in with `/setup` ever receive ads. "
            f"Kicking the bot removes your listing."
        )
    return (
        f"### {e('star')} Get started in 3 steps\n"
        f"**1.** {e('setup')} Run `/setup` to list your server.\n"
        f"**2.** {e('bump')} Run `/bump` every 2 hours to reach everyone.\n"
        f"**3.** {e('browse')} Use `/browse` to discover other communities.\n\n"
        f"{e('info')} Use the menu below to explore each area.\n"
        f"-# Every command works as a slash command **and** with your server prefix "
        f"(default `!`), e.g. `!bump`, `!browse`, `!setup`."
    )


class HelpView(discord.ui.LayoutView):
    def __init__(self, user_id: int, page: str = "home", avatar_url: Optional[str] = None):
        super().__init__(timeout=180)
        self.user_id = user_id
        self.page = page if page in PAGES else "home"
        self.avatar_url = avatar_url
        self.message: Optional[discord.Message] = None
        self._build()

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        self.clear_items()
        e = EMOJIS.get

        container = discord.ui.Container(accent_colour=GOLD)

        header = discord.ui.TextDisplay(
            f"## {e('crown')} BumpBoard Help\n"
            f"Grow your community: list it, bump it, get discovered."
        )
        if self.avatar_url:
            container.add_item(
                discord.ui.Section(header, accessory=discord.ui.Thumbnail(self.avatar_url))
            )
        else:
            container.add_item(header)

        container.add_item(discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large))
        container.add_item(discord.ui.TextDisplay(page_text(self.page)))
        container.add_item(discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))

        select = discord.ui.Select(
            placeholder="Choose a help page...",
            options=[
                discord.SelectOption(label="Overview", value="home", emoji=EMOJIS.partial("star"),
                                     description="Quick start", default=self.page == "home"),
                discord.SelectOption(label="Listing", value="listing", emoji=EMOJIS.partial("setup"),
                                     description="Set up or remove your listing", default=self.page == "listing"),
                discord.SelectOption(label="Bumping", value="bumping", emoji=EMOJIS.partial("bump"),
                                     description="Bump, browse and reminders", default=self.page == "bumping"),
                discord.SelectOption(label="Safety", value="moderation", emoji=EMOJIS.partial("shield"),
                                     description="Reports and moderation", default=self.page == "moderation"),
            ],
        )
        select.callback = self._on_select
        container.add_item(discord.ui.ActionRow(select))

        links = []
        if SUPPORT_URL:
            links.append(discord.ui.Button(label="Support server", url=SUPPORT_URL,
                                           emoji=EMOJIS.partial("help")))
        if INVITE_URL:
            links.append(discord.ui.Button(label="Invite BumpBoard", url=INVITE_URL,
                                           emoji=EMOJIS.partial("crown")))
        if links:
            container.add_item(discord.ui.ActionRow(*links))

        container.add_item(discord.ui.TextDisplay(f"-# {FOOTER}"))
        self.add_item(container)

    # --------------------------------------------------------------- callbacks
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("Run `/help` yourself to use this panel.", ephemeral=True)
            return False
        return True

    async def _on_select(self, interaction: discord.Interaction) -> None:
        self.page = interaction.data["values"][0]
        self._build()
        await interaction.response.edit_message(view=self)

    async def on_timeout(self) -> None:
        for child in self.walk_children():
            if hasattr(child, "disabled"):
                child.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass
