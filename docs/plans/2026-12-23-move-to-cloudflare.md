# Move MikuQuest off Zeabur

Status: **proposed**. Deadline: Zeabur ends on 2026-12-31.

## Approach

Run the existing Python code in one always-on Cloudflare Container, with the data in the shared Supabase project under
its own `mikuquest` schema. A JavaScript rewrite (the original migration plan) can follow later if it is worth it.

- A small Worker answers the web address and passes requests to the container.
- The container runs both `bot.py` and the web app. The bot keeps polling, and the scheduled jobs stay as they are.
- A one-minute Cron Trigger keeps the container awake and restarts it if it stops.
- GitHub Actions builds and deploys the image on a push to `main`, as in `cyborg-juliana`.
- Nothing needs a persistent disk: all state is in Postgres. The Google Calendar token was the only file, and calendar
  sync has never imported a quest, so it starts disconnected.

## Cost

Always-on container, from Cloudflare's published prices on 2026-12-23, before included usage and CPU:

| Size | Memory | About per month |
|---|---|---|
| `lite` | 256 MiB | US$2 |
| `basic` | 1 GiB | US$7 |

Start with `lite` and move up only if memory runs short.

## Steps

1. Merge the open quest-ownership fix, with its tests passing.
2. Code: `Dockerfile`, Worker, `wrangler.jsonc`, deploy workflow, `/healthz`, and at most 3 database connections per
   process (10 today).
3. Database: add the schema and a least-privilege role in `thebooleanjulian-db`.
4. Set the secrets on the Worker: bot token, database URL, session secret, Anthropic key.
5. Rehearse: load a backup into the new schema, compare row counts, and test the web app on a test address with the bot
   turned off.
6. Switch over: stop the Zeabur bot and web app, take a final backup, load it, compare counts, start the new bot, then
   move the web address.
7. Watch the next 06:00 debrief, then suspend the Zeabur services.

Only one copy of the bot may poll at a time, so the old bot stops before the new one starts. Expect a few minutes offline.

## Checks before release

- Two accounts: neither can see or change the other's quests by changing an ID, on the web and in Telegram.
- No keys in the repository, image or pages.
- The database role can only reach its own schema.
- Every `/app` route refuses a visitor who is not signed in.
- Row counts match between the final backup and the new schema, and new IDs continue after the highest old one.

## Rollback

Stop the new bot, start the Zeabur services and point the web address back. This works only until 2026-12-31, and quests
added after the switch would need copying back.
