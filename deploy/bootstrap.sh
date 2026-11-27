#!/usr/bin/env bash
# One-click provisioning for SesameVoiceCoach on a FRESH Ubuntu VM (any cloud --
# this is intentionally cloud-agnostic, no Azure/AWS-specific commands).
#
# Deliberately NOT Docker -- see spec.md's discussion: the target VM is a tight
# 2vCPU/4GB box, and this is one small single-process Python service behind
# Caddy, not a multi-service stack. A Docker daemon's baseline overhead isn't
# worth it here; this idempotent script gets the same "redeploy anywhere"
# benefit without the resource tax.
#
# What this does NOT automate (deliberately manual, human-in-the-loop steps):
#   - Pointing DNS (the A record for DOMAIN) at this VM's public IP -- do this
#     BEFORE running, or Caddy's cert issuance will fail.
#   - Adding the generated SSH deploy key to the data repo's GitHub settings
#     (Allow write access) -- the script pauses and waits for you to do this.
#   - Deciding/paying for an LLM API key, if/when PCA also lands on this VM.
#
# Usage:
#   sudo DOMAIN=mcp.yourdomain.com \
#        DATA_REPO_URL=git@github.com:youruser/sesame-voice-coach-data.git \
#        ./bootstrap.sh
#
# Safe to re-run: every step checks for existing state before acting.

set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root (sudo ./bootstrap.sh)." >&2
  exit 1
fi

DOMAIN="${DOMAIN:?Set DOMAIN, e.g. mcp.yourdomain.com (its DNS A record must already point here)}"
DATA_REPO_URL="${DATA_REPO_URL:?Set DATA_REPO_URL, e.g. git@github.com:youruser/sesame-voice-coach-data.git}"
CODE_REPO_URL="${CODE_REPO_URL:-https://github.com/dli1986/SesameVoiceCoach.git}"
SERVICE_USER="${SERVICE_USER:-sesame-mcp}"
INSTALL_ROOT="/opt/${SERVICE_USER}"
SSH_HOST_ALIAS="github-sesame-voice-coach-data"

echo "=== 1/9: service user (${SERVICE_USER}) ==="
id -u "$SERVICE_USER" &>/dev/null || useradd --system --create-home --home-dir "$INSTALL_ROOT" --shell /usr/sbin/nologin "$SERVICE_USER"

echo "=== 2/9: base packages ==="
apt-get update -qq
apt-get install -y -qq python3-venv python3-pip git curl fail2ban >/dev/null

echo "=== 3/9: Caddy (official apt repo, verified against the real deployed VM) ==="
if ! command -v caddy &>/dev/null; then
  apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https >/dev/null
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | tee /etc/apt/sources.list.d/caddy-stable.list >/dev/null
  apt-get update -qq
  apt-get install -y -qq caddy >/dev/null
fi

echo "=== 4/9: deploy key for the data repo ==="
SSH_DIR="$INSTALL_ROOT/.ssh"
KEY_FILE="$SSH_DIR/sesame_voice_coach_data_deploy_key"
if [[ ! -f "$KEY_FILE" ]]; then
  sudo -u "$SERVICE_USER" mkdir -p "$SSH_DIR"
  sudo -u "$SERVICE_USER" ssh-keygen -t ed25519 -f "$KEY_FILE" -N "" -C "${SERVICE_USER}@$(hostname)"
  echo "----------------------------------------------------------------------"
  echo "Add this deploy key to the data repo (Settings -> Deploy keys -> Add"
  echo "deploy key, check 'Allow write access'), then press Enter to continue:"
  echo "----------------------------------------------------------------------"
  cat "$KEY_FILE.pub"
  echo "----------------------------------------------------------------------"
  read -rp "Press Enter once the deploy key has been added to GitHub..."
fi

sudo -u "$SERVICE_USER" tee "$SSH_DIR/config" > /dev/null <<EOF
Host $SSH_HOST_ALIAS
    HostName github.com
    User git
    IdentityFile $KEY_FILE
    IdentitiesOnly yes
EOF
chmod 600 "$SSH_DIR/config"
chown -R "$SERVICE_USER:$SERVICE_USER" "$SSH_DIR"

# Rewrite a github.com SSH URL to use the per-repo deploy-key host alias.
DATA_REPO_ALIAS_URL=$(echo "$DATA_REPO_URL" | sed "s#git@github.com#git@$SSH_HOST_ALIAS#")

echo "=== 5/9: clone repos ==="
[[ -d "$INSTALL_ROOT/SesameVoiceCoach" ]] || sudo -u "$SERVICE_USER" git clone "$CODE_REPO_URL" "$INSTALL_ROOT/SesameVoiceCoach"
[[ -d "$INSTALL_ROOT/sesame-voice-coach-data" ]] || sudo -u "$SERVICE_USER" git clone "$DATA_REPO_ALIAS_URL" "$INSTALL_ROOT/sesame-voice-coach-data"
sudo -u "$SERVICE_USER" mkdir -p \
  "$INSTALL_ROOT/sesame-voice-coach-data/topics" \
  "$INSTALL_ROOT/sesame-voice-coach-data/speaking_feedback" \
  "$INSTALL_ROOT/data"

echo "=== 6/9: venv + dependencies ==="
[[ -d "$INSTALL_ROOT/SesameVoiceCoach/.venv" ]] || sudo -u "$SERVICE_USER" python3 -m venv "$INSTALL_ROOT/SesameVoiceCoach/.venv"
sudo -u "$SERVICE_USER" "$INSTALL_ROOT/SesameVoiceCoach/.venv/bin/pip" install --upgrade pip -q
sudo -u "$SERVICE_USER" "$INSTALL_ROOT/SesameVoiceCoach/.venv/bin/pip" install -r "$INSTALL_ROOT/SesameVoiceCoach/requirements.txt" -q

echo "=== 7/9: .env (generates a random MCP_PATH secret the first time) ==="
ENV_FILE="$INSTALL_ROOT/SesameVoiceCoach/.env"
if [[ ! -f "$ENV_FILE" ]]; then
  SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
  sudo -u "$SERVICE_USER" tee "$ENV_FILE" > /dev/null <<EOF
PRACTICE_TOPICS_DIR=$INSTALL_ROOT/sesame-voice-coach-data/topics
SPEAKING_FEEDBACK_DIR=$INSTALL_ROOT/sesame-voice-coach-data/speaking_feedback
REVIEW_DB_PATH=$INSTALL_ROOT/data/speaking_review.db
MCP_HOST=127.0.0.1
MCP_PORT=8765
MCP_PATH=/mcp/$SECRET
GIT_SYNC_ENABLED=true
GIT_REPO_DIR=$INSTALL_ROOT/sesame-voice-coach-data
EOF
  chmod 600 "$ENV_FILE"
  chown "$SERVICE_USER:$SERVICE_USER" "$ENV_FILE"
fi
MCP_PATH_VALUE=$(grep '^MCP_PATH=' "$ENV_FILE" | cut -d= -f2-)

echo "=== 8/9: systemd units (service + Caddy + git-sync timer) ==="
tee "/etc/systemd/system/${SERVICE_USER}.service" > /dev/null <<EOF
[Unit]
Description=Sesame Voice Coach MCP server
After=network.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$INSTALL_ROOT/SesameVoiceCoach
EnvironmentFile=$ENV_FILE
ExecStart=$INSTALL_ROOT/SesameVoiceCoach/.venv/bin/python -m server.app
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

tee /etc/systemd/system/sesame-data-sync.service > /dev/null <<EOF
[Unit]
Description=Pull sesame-voice-coach-data for SesameVoiceCoach
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=$SERVICE_USER
WorkingDirectory=$INSTALL_ROOT/sesame-voice-coach-data
ExecStart=/usr/bin/git pull --ff-only
EOF

tee /etc/systemd/system/sesame-data-sync.timer > /dev/null <<'EOF'
[Unit]
Description=Periodic pull of sesame-voice-coach-data

[Timer]
OnBootSec=2min
OnUnitActiveSec=15min
Persistent=true

[Install]
WantedBy=timers.target
EOF

mkdir -p /var/log/caddy
chown caddy:caddy /var/log/caddy
tee /etc/caddy/Caddyfile > /dev/null <<EOF
$DOMAIN {
	# TLS-ALPN-01 only: cert issuance/renewal happens entirely over 443, no port 80 needed.
	tls {
		issuer acme {
			disable_http_challenge
		}
	}

	log {
		output file /var/log/caddy/mcp-access.log
		format json
	}

	reverse_proxy 127.0.0.1:8765
}
EOF

echo "=== 9/9: fail2ban jail + firewall ==="
tee /etc/fail2ban/filter.d/caddy-mcp.conf > /dev/null <<'EOF'
[Definition]
failregex = "client_ip":"<HOST>".*"status":404
ignoreregex =
EOF

tee /etc/fail2ban/jail.d/caddy-mcp.local > /dev/null <<'EOF'
[caddy-mcp]
enabled = true
filter = caddy-mcp
logpath = /var/log/caddy/mcp-access.log
maxretry = 10
findtime = 60
bantime = 3600
action = %(action_)s
EOF

command -v ufw &>/dev/null && ufw allow 443/tcp || true

systemctl daemon-reload
systemctl enable --now "${SERVICE_USER}.service"
systemctl enable --now sesame-data-sync.timer
systemctl restart caddy
systemctl restart fail2ban

echo ""
echo "======================================================================"
echo "Done. Verify:"
echo "  systemctl status ${SERVICE_USER}.service --no-pager"
echo "  curl -s -o /dev/null -w '%{http_code}\n' https://$DOMAIN/          # expect 404"
echo "  curl -s -o /dev/null -w '%{http_code}\n' https://$DOMAIN$MCP_PATH_VALUE"
echo ""
echo "Sesame App 'Add custom app' Remote MCP server URL:"
echo "  https://$DOMAIN$MCP_PATH_VALUE"
echo "======================================================================"
