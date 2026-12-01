#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Checking Docker ==="
docker run --rm hello-world

echo "=== 2. Installing uv ==="
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  # shellcheck disable=SC1090
  source "$HOME/.local/bin/env"
fi
uv --version

echo "=== 3. Installing harbor==0.20.0 with websockets ==="
uv tool install harbor==0.20.0 --with websockets
harbor --version

echo "=== 4. Configuring git line endings ==="
git config --global core.autocrlf input

echo "=== 5. Cloning google-research/ple into ~/ple ==="
cd "$HOME"
if [ ! -d "$HOME/ple" ]; then
  git clone https://github.com/google-research/ple.git
fi
cd "$HOME/ple"

echo "=== 6. Creating ~/agy-gemini entry repo ==="
if [ ! -d "$HOME/agy-gemini" ]; then
  cp -r sample_submissions/agy-gemini "$HOME/agy-gemini"
  git -C "$HOME/agy-gemini" init -q
  git -C "$HOME/agy-gemini" add -A
  git -C "$HOME/agy-gemini" commit -qm "agy-gemini sample"
  sed -i 's|^model_api:.*|model_api: gemini/gemini-3.8-flash|' "$HOME/agy-gemini/submission.yaml"
fi

echo "=== 7. Creating local.env template if missing ==="
if [ ! -f "$HOME/ple/local.env" ]; then
  cat > "$HOME/ple/local.env" <<'EOF'
GEMINI_API_KEY=<your AI Studio key>
HF_TOKEN=<your Hugging Face read token>
EOF
  echo "Created ~/ple/local.env — fill in your keys before running kit check."
fi

echo "=== Done! Next steps ==="
echo "1. Edit ~/ple/local.env with your GEMINI_API_KEY and HF_TOKEN."
echo "2. Run: cd ~/ple && uv run python -m kit check ../agy-gemini --env-file local.env"
echo "3. Run: uv run python eval/run.py ../agy-gemini --env-file local.env --tasks wind-diaphragm-shear"
