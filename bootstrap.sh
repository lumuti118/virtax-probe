#!/usr/bin/env bash
# vxlab bootstrap: single-node Virtax on THIS ephemeral host, over SSH to itself.
# Assumes: passwordless sudo, systemd, kernel >= 6.17, /dev/kvm (preflight checks).
# Writes .virtax-env (VIRTAX_API / VIRTAX_API_KEY) for later steps; never prints the key.
set -euo pipefail
cd "$(dirname "$0")"
POOL_GIB="${VXLAB_POOL_GIB:-8}"
WORK="${VXLAB_WORK:-$PWD/.vxlab}"
mkdir -p "$WORK"
export PATH="$HOME/.local/bin:$PATH"

echo "== preflight =="
python3 vxlab.py preflight --pool-gib "$POOL_GIB" | tee "$WORK/preflight.json"

echo "== self-SSH =="
if [ ! -f "$HOME/.ssh/vxlab" ]; then
  mkdir -p "$HOME/.ssh"; chmod 700 "$HOME/.ssh"
  ssh-keygen -t ed25519 -N "" -f "$HOME/.ssh/vxlab" -q
  cat "$HOME/.ssh/vxlab.pub" >> "$HOME/.ssh/authorized_keys"
  chmod 600 "$HOME/.ssh/authorized_keys"
fi
cat > "$HOME/.ssh/config" <<EOF
Host vxlab-self
  HostName 127.0.0.1
  User $(id -un)
  IdentityFile $HOME/.ssh/vxlab
  StrictHostKeyChecking no
  UserKnownHostsFile /dev/null
  LogLevel ERROR
EOF
command -v sshd >/dev/null || { sudo apt-get update -qq && sudo apt-get install -y -qq openssh-server; }
sudo systemctl start ssh 2>/dev/null || sudo service ssh start 2>/dev/null || sudo /usr/sbin/sshd || true
ssh vxlab-self 'sudo -n true && echo self-ssh+sudo OK'

echo "== install virtax-install + vx =="
cd "$WORK"
[ -x ./virtax-install ] || curl -fsSL https://storage.googleapis.com/virtax-releases/install-virtax-install.sh | sh
command -v vx >/dev/null || curl -fsSL https://storage.googleapis.com/virtax-releases/install-vx.sh | sh
export PATH="$HOME/.local/bin:$PATH"

echo "== cluster.toml =="
[ -f cluster.toml ] || ./virtax-install init --example single-node
CARD_IP=$(python3 -c "import json;d=json.load(open('preflight.json'));print(d['card'],d['ip'])")
CARD=${CARD_IP% *}; IP=${CARD_IP#* }
python3 ../vxlab.py patch cluster.toml --ssh vxlab-self --ip "$IP" --card "$CARD" --pool-gib "$POOL_GIB"
./virtax-install up cluster.toml --dry-run

echo "== up (retry once: a fresh single node can refuse its documented"
echo "   address on the first run and accept the same file on the second) =="
if ! ./virtax-install up cluster.toml; then
  echo "first up refused; retrying the same file once"
  ./virtax-install up cluster.toml
fi

# Operator key stays in the file; only its path is exported onwards.
umask 077
cat > ../.virtax-env <<EOF
export VIRTAX_API=$IP
export VIRTAX_API_KEY=\$(cat "$WORK/.virtax-state/api-key")
export PATH="$HOME/.local/bin:\$PATH"
EOF
# shellcheck disable=SC1091
source ../.virtax-env
echo "== nodes =="
vx node list
echo "bootstrap OK"
