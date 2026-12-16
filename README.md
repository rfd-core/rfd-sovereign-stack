# Red Feather Dynasty — Sovereign Stack Build Bundle

Drop this bundle into `/opt/sovereign-stack` on `alibamu-prod-01` (64.177.56.24):

1. Run `bash scripts/setup-github-and-oracle.sh` in your local `rfd-core/redfeatherdynasty` repo (and apply `command-api/rate-limit-patch.ts` to `command-api/server.ts`).
2. Copy `.env.example` to `.env` and fill in `OPENWEBUI_SECRET_KEY`, `RFD_AGENT_SECRET`, `CF_ACCESS_TEAM_DOMAIN`, and `CF_ACCESS_AUD`.
3. Run `bash scripts/deploy-vultr.sh` on `alibamu-prod-01`.
4. Open `https://ai.redfeatherdynasty.com` behind Cloudflare Access and claim your admin account.
