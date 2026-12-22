# Pending: move to Cloudflare

Plan: [docs/plans/2026-12-23-move-to-cloudflare.md](docs/plans/2026-12-23-move-to-cloudflare.md). Deadline: 2026-12-31.

- [x] Container, Worker and CI
- [x] Database schema and role, loaded with a rehearsal copy
- [x] Test secrets on the Worker (the bot token stays out until the switch)
- [ ] **Julian:** connect the repository for builds
  1. Open the [mikuquest Worker settings](https://dash.cloudflare.com/c580c4403524273d1bece674117472dd/workers/services/view/mikuquest/production/settings)
  2. Under **Build**, choose **Connect**, then pick `TheBooleanJulian/mikuquest`
  3. Production branch: `dev` for the rehearsal
  4. Deploy command: `npx wrangler deploy`. Leave the build command empty and turn off builds for other branches
- [ ] Test at `mikuquest.juliancheung.workers.dev` with the bot off, including the access checks
- [ ] **Julian:** OK the switch (a few minutes offline)
- [ ] Switch: stop the Zeabur bot, load a final backup, start the new bot, move the web address, set the production branch to `main`
- [ ] Check the next 06:00 debrief, then suspend the Zeabur services
