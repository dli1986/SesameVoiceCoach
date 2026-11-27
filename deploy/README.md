# Deploy

`bootstrap.sh` is a one-shot, idempotent provisioning script that turns a fresh
Ubuntu VM (any cloud -- Azure, AWS, a spare laptop running Ubuntu, whatever)
into a fully running SesameVoiceCoach MCP server behind Caddy, in one command.
Safe to re-run; every step checks for existing state first.

Not Docker, on purpose -- see `../spec.md`'s discussion. The target VM is a
tight 2vCPU/4GB box running other services (Xray/WireGuard); a Docker daemon's
baseline memory overhead isn't worth it for one small single-process Python
service. This script gets the same "redeploy anywhere" benefit without the tax.

## Prerequisites (must be true before running)

1. **Ubuntu** (tested on 24.04). Anything apt-based and systemd-based should
   work; not tested elsewhere.
2. **DNS already points at this VM's public IP** for whatever domain you pass
   as `DOMAIN` (e.g. `mcp.yourdomain.com` -> an A record -> this VM's IP).
   Caddy's automatic HTTPS (TLS-ALPN-01, no port 80 needed) will fail to issue
   a certificate if the domain doesn't resolve here yet.
3. **A private GitHub repo already exists** to hold synced practice data (the
   `sesame-voice-coach-data`-style repo). The script generates a dedicated SSH
   deploy key and pauses, printing the public key, so you can paste it into
   that repo's *Settings -> Deploy keys* (check "Allow write access") before
   continuing -- this one step can't be automated, it requires the GitHub UI.
4. Run as root (`sudo ./bootstrap.sh` or as root directly).

## Usage

```bash
sudo DOMAIN=mcp.yourdomain.com \
     DATA_REPO_URL=git@github.com:youruser/sesame-voice-coach-data.git \
     ./bootstrap.sh
```

Optional env vars:
- `CODE_REPO_URL` (default: `https://github.com/dli1986/SesameVoiceCoach.git`)
- `SERVICE_USER` (default: `sesame-mcp`) -- the dedicated, no-login system
  account everything runs under, isolated from other services on the box.

## What it sets up

| Step | What |
|---|---|
| 1 | Dedicated system user (`$SERVICE_USER`), no login shell |
| 2 | `python3-venv`, `git`, `fail2ban`, etc. |
| 3 | Caddy, via the official apt repo (verified against a real running deployment, not guessed) |
| 4 | A per-repo SSH deploy key for the data repo (pauses for you to add it to GitHub) |
| 5 | Clones the code repo + data repo under `/opt/$SERVICE_USER/` |
| 6 | A venv + `pip install -r requirements.txt` |
| 7 | `.env` with a freshly generated random `MCP_PATH` secret (only Sesame's "Add custom app" form has no auth field at all, so this secret path segment IS the access control -- see spec.md chapter 0) |
| 8 | systemd units: the MCP server itself, a Caddy reverse proxy (TLS-ALPN-01, JSON access log), and a 15-minute timer that `git pull`s the data repo |
| 9 | A fail2ban jail keying off Caddy's access log (`client_ip` + `status:404` -- this server has exactly one valid path, so any 404 is a scanner) + a `ufw allow 443/tcp` rule |

## What it deliberately does NOT do

- Doesn't touch port 80 (TLS-ALPN-01 only, per the security chapter's "minimize exposed ports" decision).
- Doesn't set up PCA -- that's a separate, not-yet-built phase (see spec.md's
  cross-project diagram). When it lands, it'll likely get its own subdomain
  (e.g. `pca.yourdomain.com`) and its own systemd service on the same VM,
  following the same pattern this script establishes.
- Doesn't configure an LLM API key for PCA, or anything PCA-specific.
- Doesn't buy/configure the domain itself -- DNS must already be live (see
  Prerequisites above).

## After running

The script prints the exact URL to paste into Sesame's "Add custom app ->
Remote MCP server URL" field. Also paste the Skill prompt from the main
[README.md](../README.md) into `Maya -> Agents -> Skills -> Create your first
skill` -- the custom app alone only gives Maya tool *access*, not instructions
on when/how to use the tools.
