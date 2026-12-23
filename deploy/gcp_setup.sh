#!/usr/bin/env bash
# One-command setup of the live market recorder on Google Cloud. Run it in Cloud Shell:
#   curl -sL https://raw.githubusercontent.com/aarithundi9/sportsModel/claude/hopeful-allen-ghzdiy/deploy/gcp_setup.sh | bash
# Creates (only if missing): a storage bucket for backups and a small VM that runs the
# recorder 24/7 as a service. Safe to re-run. Optional overrides via env vars:
#   PROJECT, ZONE (us-east1-b), VM (sm-recorder), MACHINE (e2-micro), BUCKET
set -euo pipefail

PROJECT=${PROJECT:-$(gcloud config get-value project 2>/dev/null || true)}
ZONE=${ZONE:-us-east1-b}
REGION=${ZONE%-*}
VM=${VM:-sm-recorder}
MACHINE=${MACHINE:-e2-micro}
BRANCH=${BRANCH:-claude/hopeful-allen-ghzdiy}
REPO=https://raw.githubusercontent.com/aarithundi9/sportsModel/$BRANCH

if [ -z "$PROJECT" ] || [ "$PROJECT" = "(unset)" ]; then
  echo "No Google Cloud project selected. List yours with:  gcloud projects list"
  echo "Then run:  gcloud config set project YOUR_PROJECT_ID   and re-run this command."
  exit 1
fi
BUCKET=${BUCKET:-gs://${PROJECT}-sm-live}
echo "Project: $PROJECT   Zone: $ZONE   VM: $VM ($MACHINE)   Backups: $BUCKET"

echo "[1/4] Enabling Compute Engine and Cloud Storage APIs (first time can take a minute)..."
gcloud services enable compute.googleapis.com storage.googleapis.com --project "$PROJECT"

echo "[2/4] Backup bucket..."
if ! gcloud storage buckets describe "$BUCKET" --project "$PROJECT" >/dev/null 2>&1; then
  gcloud storage buckets create "$BUCKET" --project "$PROJECT" --location "$REGION" --uniform-bucket-level-access
fi

echo "[3/4] Recorder VM..."
curl -sfL "$REPO/deploy/vm_startup.sh" -o /tmp/sm_vm_startup.sh
if gcloud compute instances describe "$VM" --zone "$ZONE" --project "$PROJECT" >/dev/null 2>&1; then
  echo "VM exists; updating its startup script and restarting it to pull the latest code."
  gcloud compute instances add-metadata "$VM" --zone "$ZONE" --project "$PROJECT" \
    --metadata "sm-bucket=$BUCKET,sm-branch=$BRANCH" --metadata-from-file startup-script=/tmp/sm_vm_startup.sh
  gcloud compute instances reset "$VM" --zone "$ZONE" --project "$PROJECT" --quiet
else
  gcloud compute instances create "$VM" --project "$PROJECT" --zone "$ZONE" \
    --machine-type "$MACHINE" --image-family debian-12 --image-project debian-cloud \
    --boot-disk-size 30GB --boot-disk-type pd-standard --scopes storage-rw \
    --metadata "sm-bucket=$BUCKET,sm-branch=$BRANCH" \
    --metadata-from-file startup-script=/tmp/sm_vm_startup.sh
fi

echo "[4/4] Done. The VM installs itself in about 3-5 minutes, then records continuously."
echo
echo "Check it's running (after ~5 min):"
echo "  gcloud compute ssh $VM --zone $ZONE --command 'sudo journalctl -u sm-recorder -n 30 --no-pager'"
echo "See recorded files:"
echo "  gcloud compute ssh $VM --zone $ZONE --command 'du -sh /var/sm/live/*'"
echo "Backups (hourly):  gcloud storage ls $BUCKET/live/"
