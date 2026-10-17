#!/bin/sh
# Builds the release tarball hub-desk-<version>.tar.gz. See README.md for its layout.
#
# Usage: desk-image/build-tarball.sh <version> [output-folder]
#
# <version> is the release tag without the leading v (0.3.0, not v0.3.0). The output folder
# defaults to the current one. The tarball is the same bytes for the same files.
set -eu

version="${1:?Usage: build-tarball.sh <version> [output-folder]}"
out="${2:-.}"
here="$(cd "$(dirname "$0")" && pwd)"

mkdir -p "$out"
tarball="$(cd "$out" && pwd)/hub-desk-$version.tar.gz"

cd "$here"
tar --sort=name --owner=0 --group=0 --numeric-owner --mtime='2000-01-01 00:00:00 UTC' \
  -cf - bin initializers | gzip -n > "$tarball"
echo "$tarball"
