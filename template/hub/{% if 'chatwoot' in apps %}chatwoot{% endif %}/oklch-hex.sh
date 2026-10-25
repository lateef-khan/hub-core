#!/usr/bin/env bash
# Prints an OKLCH colour as an sRGB hex: oklch-hex.sh "oklch(0.48 0.16 255.5)" gives #015bb5. The
# brand colours (brand/brand.env) are OKLCH, but Chatwoot's widget_color wants hex. The steps and
# matrices are Bjorn Ottosson's (https://bottosson.github.io/posts/oklab/): OKLCH to OKLab to linear
# sRGB, then the sRGB curve. A colour outside sRGB is clamped, as a browser would show it.
# Only the plain form "oklch(L C H)" is read; L may be a percentage.
set -euo pipefail

input="${1:?usage: oklch-hex.sh \"oklch(L C H)\"}"
if [[ ! "$input" =~ ^[[:space:]]*oklch\([[:space:]]*([0-9.]+%?)[[:space:]]+([0-9.]+)[[:space:]]+([0-9.]+)(deg)?[[:space:]]*\)[[:space:]]*$ ]]; then
    echo "Not an oklch(L C H) colour: $input" >&2
    exit 1
fi

awk -v l="${BASH_REMATCH[1]}" -v c="${BASH_REMATCH[2]}" -v h="${BASH_REMATCH[3]}" 'BEGIN {
    if (l ~ /%$/) { sub(/%$/, "", l); l = l / 100 }
    pi = atan2(0, -1)
    a = c * cos(h * pi / 180)
    b = c * sin(h * pi / 180)

    l_ = l + 0.3963377774 * a + 0.2158037573 * b
    m_ = l - 0.1055613458 * a - 0.0638541728 * b
    s_ = l - 0.0894841775 * a - 1.2914855480 * b
    cl = l_ ^ 3; cm = m_ ^ 3; cs = s_ ^ 3

    lin[1] = +4.0767416621 * cl - 3.3077115913 * cm + 0.2309699292 * cs
    lin[2] = -1.2684380046 * cl + 2.6097574011 * cm - 0.3413193965 * cs
    lin[3] = -0.0041960863 * cl - 0.7034186147 * cm + 1.7076147010 * cs

    out = "#"
    for (i = 1; i <= 3; i++) {
        x = lin[i]
        if (x < 0) x = 0
        if (x > 1) x = 1
        x = (x <= 0.0031308) ? 12.92 * x : 1.055 * x ^ (1 / 2.4) - 0.055
        out = out sprintf("%02x", int(x * 255 + 0.5))
    }
    print out
}'
