#!/usr/bin/env bash
# Deploy to a Hugging Face Docker Space.
#
#   ./deploy_hf.sh <hf-username>/<space-name>            # Space is created private if it doesn't exist
#   ./deploy_hf.sh <hf-username>/<space-name> --public   # create it public instead
#
# Uploads only what is committed in git (so .env and other local files never leave your machine),
# plus the search index in qdrant_db/. Commit your changes before deploying.
# Needs: `hf auth login` once.
set -euo pipefail

SPACE="${1:?usage: ./deploy_hf.sh <hf-username>/<space-name> [--public]}"
VISIBILITY="${2:---private}"
cd "$(dirname "$0")"
HF="${HF:-.venv/bin/hf}"

if [ -n "$(git status --porcelain)" ]; then
  echo "You have uncommitted changes. Only committed files are deployed; commit first." >&2
  exit 1
fi

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

git archive HEAD | tar -x -C "$STAGE"                                # committed files only
rsync -a --exclude .lock qdrant_db/ "$STAGE/qdrant_db/"              # search index (not in git)
cp Dockerfile.hf "$STAGE/Dockerfile"                                 # Spaces build ./Dockerfile
cp Dockerfile.hf.dockerignore "$STAGE/.dockerignore"
rm -f "$STAGE/Dockerfile.hf" "$STAGE/Dockerfile.hf.dockerignore"

# Spaces read their settings from the YAML block at the top of README.md
{
  cat <<'EOF'
---
title: Business RAG
emoji: 📄
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

EOF
  cat README.md
} > "$STAGE/README.md"

"$HF" repos create "$SPACE" --type space --sdk docker "$VISIBILITY" --exist-ok
"$HF" upload "$SPACE" "$STAGE" . --repo-type space --delete "*" \
  --commit-message "Deploy $(git rev-parse --short HEAD)"

echo
echo "Deployed. Building at https://huggingface.co/spaces/$SPACE"
echo "Set these in the Space's Settings → Variables and secrets: GROQ_API_KEY, JWT_SECRET, DATABASE_URL"
