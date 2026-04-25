#!/usr/bin/env bash
# Scrape modal.com branding (colors + fonts + components) via Firecrawl /v2/scrape.
# Usage: FIRECRAWL_API_KEY=fc-... ./scripts/scrape_modal_brand.sh
# Output: refs/modal/branding.json + refs/modal/home-screenshot.png
set -euo pipefail

: "${FIRECRAWL_API_KEY:?set FIRECRAWL_API_KEY (get one at firecrawl.dev)}"

mkdir -p refs/modal

echo "→ scraping modal.com branding + full-page screenshot…"
curl -s -X POST https://api.firecrawl.dev/v2/scrape \
  -H "Authorization: Bearer $FIRECRAWL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://modal.com",
    "formats": ["branding", "screenshot@fullPage"]
  }' > refs/modal/raw.json

echo "→ extracting branding profile → refs/modal/branding.json"
python3 -c "
import json, sys
raw = json.load(open('refs/modal/raw.json'))
data = raw.get('data', {})
branding = data.get('branding', {})
json.dump(branding, open('refs/modal/branding.json', 'w'), indent=2)
shot = data.get('screenshot')
if shot:
    print(f'screenshot url: {shot}')
    open('refs/modal/screenshot-url.txt', 'w').write(shot)
print('colors:', json.dumps(branding.get('colors', {}), indent=2))
print('fonts:', json.dumps(branding.get('fonts', []), indent=2))
"

# If screenshot is a URL, fetch it
if [ -f refs/modal/screenshot-url.txt ]; then
  url=$(cat refs/modal/screenshot-url.txt)
  echo "→ downloading screenshot → refs/modal/home.png"
  curl -s -o refs/modal/home.png "$url"
fi

echo "✓ done. see refs/modal/branding.json"
