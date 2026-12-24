#!/bin/bash
# Runs as root on every boot of the recorder VM (set by deploy/gcp_setup.sh).
# Installs/updates the code, runs the recorder as a systemd service, backs up hourly to GCS.
set -e
md() { curl -sf -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/instance/attributes/$1"; }
BUCKET=$(md sm-bucket)
BRANCH=$(md sm-branch)
APP=/opt/sportsModel

apt-get update -y
apt-get install -y python3-venv git
id sm >/dev/null 2>&1 || useradd -m -s /bin/bash sm
mkdir -p /var/sm/live

git config --global --add safe.directory "$APP"   # the checkout is owned by the service user
if [ ! -d "$APP/.git" ]; then
  git clone --depth 1 -b "$BRANCH" https://github.com/aarithundi9/sportsModel "$APP"
else
  git -C "$APP" fetch --depth 1 origin "$BRANCH"
  git -C "$APP" reset --hard FETCH_HEAD
fi
echo "sm-recorder code: $(git -C "$APP" log --oneline -1)"
[ -d "$APP/.venv-live" ] || python3 -m venv "$APP/.venv-live"
"$APP/.venv-live/bin/pip" install -q --upgrade pip
"$APP/.venv-live/bin/pip" install -q requests pandas pyarrow
chown -R sm:sm "$APP" /var/sm

cat > /etc/systemd/system/sm-recorder.service <<EOF
[Unit]
Description=Sports market live recorder
After=network-online.target
Wants=network-online.target

[Service]
User=sm
WorkingDirectory=$APP
ExecStart=$APP/.venv-live/bin/python -m sportsmodel.live.recorder --out /var/sm/live
Restart=always
RestartSec=15
MemoryMax=700M

[Install]
WantedBy=multi-user.target
EOF

# hourly backup to the bucket; keep 45 days locally (everything stays in the bucket)
cat > /etc/cron.d/sm-backup <<EOF
17 * * * * root gcloud storage rsync -r /var/sm/live $BUCKET/live > /var/log/sm-backup.log 2>&1
40 4 * * * root find /var/sm/live -name '*.parquet' -mtime +45 -delete
EOF

systemctl daemon-reload
systemctl enable sm-recorder
systemctl restart sm-recorder
