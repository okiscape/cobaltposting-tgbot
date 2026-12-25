import aiohttp

import cog


class Handler(cog.Cog):
    def __init__(self, bot: cog.Bot):
        super().__init__(bot)
        self._githubCache = cog.types.AsyncLRUTTLCache(maxsize=10, ttl=300)

    async def get_latest_commit(self):
        async def _fetch():
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(
                        f"{self.bot.config.GITHUB_API_URL}/commits?per_page=1",
                        timeout=aiohttp.ClientTimeout(total=10),
                    ) as resp:
                        if resp.status != 200:
                            return None
                        data = await resp.json()
            except Exception:
                return None

            if not data or not isinstance(data, list) or len(data) == 0:
                return None
            commit = data[0]
            sha = commit.get("sha", "")[:7]
            committer = commit.get("commit", {}).get("committer", {})
            date = committer.get("date", "")[:10]
            message = commit.get("commit", {}).get("message", "").split("\n")[0]
            return {"sha": sha, "date": date, "message": message}

        return await self._githubCache.resolve("latest_commit", _fetch)

    @cog.regMessage(cog.F.text == "/start")
    async def command(self, message: cog.Message):
        user = await self.bot.dbm.readUsers(userId=message.from_user.id)
        if user:
            user = user[0]
            channel = await self.bot.get_chat(user.channelId)
            await message.answer(f"""<b>Welcome to the Cobalt Posting bot!</b>
You can use this bot for quick posting in your channel.

Or /setup to change your channel.
You're currently posting in <b><a href="{channel.invite_link}">{channel.title}</a></b>""")
        else:
            await message.answer("""<b>Welcome to the Cobalt Posting bot!</b>
You can use this bot for quick posting in your channel.

Or /setup to setup bot in your channel.""")

    @cog.regMessage(cog.F.text == "/about")
    async def aboutCommand(self, message: cog.Message):
        commit = await self.get_latest_commit()
        uptime = cog.sh.format_uptime(self.bot.startedAt)
        committed = ""
        if commit:
            committed += (
                f"\n<pre>Latest commit: <code>{commit['sha']}</code> ({commit['date']})"
                f" - Uptime: {uptime}"
                f"\nMessage: {cog.sh.escapeHtml(commit['message'])}</pre>"
            )
        else:
            committed += f"\n<pre>Uptime: {uptime}</pre>"

        await message.answer(
            f"""This is the Cobalt-powered Posting bot for quick posting in your channel.

<b>This bot uses:</b>
 - https://github.com/imputnet/cobalt powered nodes
 - https://github.com/aiogram/aiogram
and maybe something else
{committed}
<a href="{cog.config.REPO_URL}">Sources</a><i> created by <a href="https://github.com/okiscape">okiscape</a> (@nvr_bio)</i>"""
        )


def setup(bot: cog.Bot):
    Handler(bot=bot).register()
