<div align="center">

<img src="assets/banner.png" alt="BumpBoard" width="720">

### ♛ BumpBoard `v2.0.0`
**Server Listing & Bump Network**

By **Shivam** / **Alter Devs**

</div>

---

List your community, bump it every 2 hours, and have your ad delivered to every opted-in server. Gold-and-black design end to end: Components V2 panels, custom emoji, branded embeds and artwork.

## Highlights

- **Bump network**: `/bump` or `!bump` posts your ad in every listed server (2h cooldown, atomic so it can't be double-fired), with a **Join server** button under each ad.
- **Slash + prefix for everything**: every command works both ways. Per-server prefix with `!setprefix`.
- **Components V2 panels**: `/help` (interactive page selector) and `/about` (banner, live stats, credits).
- **Custom gold/black emoji**: 13 hand-drawn icons, auto-uploaded as application emoji.
- **Mention card**: tag the bot on its own and it answers with a branded embed showing the server prefix.
- **Leaderboard, preview, browse**: `/leaderboard`, `/preview`, `/browse [category]`.
- **Rotating status**: server count, listings, credits and help hint.
- **Safety**: opt-in only, no pings in ads, mass-mention blocking, `/report`, owner `ban_server` / `unban_server`, automatic cleanup of dead channels.
- **Branding layer**: one file (`branding.py`) signs every embed and panel with *BumpBoard • By Shivam / Alter Devs*.

## Setup

1. Go to https://discord.com/developers/applications, create an application and add a Bot.
2. Copy the bot token. Under **Bot -> Privileged Gateway Intents**, enable **MESSAGE CONTENT INTENT** (needed for prefix commands like `!bump`). If it's off, the bot stops with a message telling you exactly this.
3. Invite the bot with the `bot` and `applications.commands` scopes and these permissions: View Channels, Send Messages, Embed Links.
4. Install and run (Python 3.10+):

```bash
pip install -r requirements.txt
cp .env.example .env     # fill in DISCORD_TOKEN, OWNER_ID, REPORT_CHANNEL_ID
python bot.py
```

You'll see the gold console banner and `[emoji] uploaded ...` lines on the first start.

## Make it look the part

Upload the artwork in `assets/` in the Developer Portal:

- `assets/logo.png` -> **General Information -> App Icon** (this becomes the bot avatar)
- `assets/banner.png` -> **Bot -> Banner** (shows on the bot's profile)

`/about` also displays the banner automatically. Set `SUPPORT_URL` and `BOT_INVITE_URL` in `.env` to show link buttons on `/help` and `/about`.

## Commands

| Slash | Prefix | Who | What it does |
|---|---|---|---|
| `/help` | `!help` | Anyone | Interactive help panel |
| `/about` | `!about` | Anyone | Banner, live stats and credits |
| `/setup` | `!setup #channel category invite description` | Manage Server | List your server |
| `/bump` | `!bump` | Manage Server | Send your ad to all listed servers (2h cooldown) |
| `/preview` | `!preview` | Anyone | See how your ad looks |
| `/browse [category]` | `!browse [category]` | Anyone | Page through listed servers |
| `/leaderboard` | `!leaderboard` (`!lb`, `!top`) | Anyone | Top 10 most-bumped servers |
| `/stats` | `!stats` | Anyone | Your bump count and cooldown |
| `/reminder` | `!reminder on/off` | Manage Server | Toggle the "you can bump again" ping |
| `/unlist` | `!unlist` | Manage Server | Remove your server |
| `/report` | `!report server_id reason` | Anyone | Report a server to you (the owner) |
| `/ping` | `!ping` | Anyone | Gateway latency |
| `/ban_server`, `/unban_server` | `!ban_server id [reason]`, `!unban_server id` | Bot owner | Moderation |
| - | `!setprefix <new>`, `!prefix` | Manage Server / Anyone | Change or show the prefix |
| - | `!sync` | Bot owner | Re-sync slash commands |

Example: `!setup #bump-ads gaming https://discord.gg/abc123 A friendly gaming community with events every week.`

Categories: General, Gaming, Anime, Art, Music, Programming, Study, Roleplay, Community, Memes, Other.

## Prefix and mentions

- Default prefix is `!` (change the default with `DEFAULT_PREFIX` in `.env`). Admins change it per server with `!setprefix ?`; `!prefix` shows it. `@BumpBoard help` always works too.
- Mention the bot by itself and it replies with a gold embed showing the current prefix and a quick start.

## Project layout

```
bot.py            commands, bump engine, database, events
branding.py       name, credits, colours, branded embed + console banner
help_panel.py     /help  (Components V2)
about_panel.py    /about (Components V2)
emoji_manager.py  uploads and serves the custom emoji
make_emojis.py    draws the emoji      -> emojis/
make_assets.py    paints logo + banner -> assets/
```

## Customising

- Rename or re-credit everything from `branding.py`.
- Restyle the emoji (`make_emojis.py`) or the logo/banner (`make_assets.py`), re-run them, and delete old emoji in the Developer Portal's Emoji tab so new ones upload.

## Notes

- Data lives in a local SQLite file (`bumpboard.db`).
- Bumps are sent one at a time with a short delay to respect rate limits. If you grow past a few hundred servers, move delivery to a queue/worker.
- Only servers that opted in via `/setup` ever receive ads. Keep Discord's Developer Policy and ToS in mind.

---

<div align="center">♛ <b>BumpBoard</b> • By Shivam / Alter Devs</div>
