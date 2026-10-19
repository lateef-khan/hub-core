#!/usr/bin/env bash

# Puts the brand's name, logo, and links (brand/brand.env) where Chatwoot shows its own. Chatwoot
# keeps these as installation config rows, and its Super Admin page locks them behind a paid plan,
# so this writes the rows from the Rails console instead. The logo is baked into the image by the
# company's chatwoot/Dockerfile, from brand/. Safe to run again: it writes the same rows.

set -euo pipefail

compose="${1:?usage: branding.sh <docker compose command>}"

brand="$(dirname "$0")/../brand/value.sh"
export BRAND_NAME BRAND_SHORT_NAME BRAND_WEBSITE_URL BRAND_LOGO_FILE
BRAND_NAME="$("$brand" BRAND_NAME)"
BRAND_SHORT_NAME="$("$brand" BRAND_SHORT_NAME)"
BRAND_WEBSITE_URL="$("$brand" BRAND_WEBSITE_URL)"
BRAND_LOGO_FILE="$("$brand" BRAND_LOGO_FILE)"
[ -f "$(dirname "$0")/../../brand/logos/$BRAND_LOGO_FILE" ] || { echo "brand/logos/$BRAND_LOGO_FILE is missing (BRAND_LOGO_FILE in brand/brand.env)." >&2; exit 1; }

bash -c "$compose exec -T -e BRAND_NAME -e BRAND_SHORT_NAME -e BRAND_WEBSITE_URL -e BRAND_LOGO_FILE web bundle exec rails runner -" <<'RUBY'
logo = "/brand-assets/#{ENV.fetch('BRAND_LOGO_FILE')}"
{
  'INSTALLATION_NAME' => "#{ENV.fetch('BRAND_SHORT_NAME')} Desk",
  'BRAND_NAME' => ENV.fetch('BRAND_NAME'),
  'LOGO' => logo,
  'LOGO_DARK' => logo,
  'LOGO_THUMBNAIL' => logo,
  'BRAND_URL' => ENV.fetch('BRAND_WEBSITE_URL'),
  'WIDGET_BRAND_URL' => ENV.fetch('BRAND_WEBSITE_URL')
}.each do |name, value|
  config = InstallationConfig.find_or_initialize_by(name: name)
  config.value = value
  config.locked = false
  config.save!
end
RUBY
echo "Set Chatwoot's name, logo, and brand links to $BRAND_NAME's (brand/brand.env)." >&2
