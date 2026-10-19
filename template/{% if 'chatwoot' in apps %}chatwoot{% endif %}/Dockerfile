# The company's Chatwoot image: stock Chatwoot, Hub Core's Desk files, and the brand. To update
# Chatwoot, change the tag, then run `just chatwoot down && just chatwoot up` (local) or
# `just chatwoot prod-update` (production). Hub Core's compose file (hub/chatwoot/compose.yaml)
# passes in HUB_CORE_VERSION, HubCoreVersion in ../Directory.Build.props, and the build contexts.
#
# Hub Core ships its Desk files (two initializers and bin/brand-icons) as a files-only image,
# ghcr.io/lateef-khan/hub-desk:<version>. It is not a base image: Chatwoot below is the stock image.
# Pulling it needs a login, which the recipes do (hub/registry/with-registry.sh).

ARG HUB_CORE_VERSION=unset
# registry (default) or local: HUB_CORE_LOCAL=1 reads ../../hub-core/desk-image instead, with no login.
ARG HUB_DESK_SOURCE=registry

# Both sources give the same files: /initializers and /bin/brand-icons.
FROM ghcr.io/lateef-khan/hub-desk:${HUB_CORE_VERSION} AS hub-desk-registry

FROM scratch AS hub-desk-local
COPY --from=hub-core initializers /initializers
COPY --from=hub-core bin /bin

FROM hub-desk-${HUB_DESK_SOURCE} AS hub-desk

# The -ce tag is the MIT community edition, without the separately licensed enterprise folder.
# Put small patches below the FROM line only when config and the API cannot do the job.
FROM chatwoot/chatwoot:v4.18.0-ce

# Required: closes a hole in Chatwoot's public contact API.
COPY --from=hub-desk /initializers/hub_public_contact_guard.rb /app/config/initializers/

# Lets the Hub frame Desk, sends anyone not signed in to the Hub, and adds /hub/sign-out. Needs
# HUB_ORIGIN and HUB_LOGIN_URL in the container's environment.
COPY --from=hub-desk /initializers/hub_glue.rb /app/config/initializers/

# The logos (the repo's brand/logos/, the `brand` context), then the browser tab icons made from
# the logo that BRAND_LOGO_FILE in brand/brand.env names.
COPY --from=brand logos/ /app/public/brand-assets/
RUN --mount=type=bind,from=hub-desk,source=/bin,target=/hub-desk/bin \
    --mount=type=bind,from=brand,target=/brand \
    /hub-desk/bin/brand-icons /brand
