# Image privacy

`release.yml` pushes eight images to GHCR: `hub-chatwoot`, `hub-erp`, `hub-agents`, `hub-terminal`,
`hub-ms365-mail`, `hub-postgres`, `hub-open-webui` and `hub-agno`, all under `ghcr.io/lateef-khan/`.
They must stay private.

- An image's visibility is its own. It is not the repository's: a public repository can have private
  images, and making the repository public or private does not change any image.
- A public image can never be made private again. Do not make an image public, not even for a test.
- The owner sets an image's visibility on its package page (Package settings > Danger Zone).

## The release check

After each image's push, the step "The image is private" runs `scripts/check-image-private.sh` with the
image's name. It reads the image's visibility from
`GET /users/lateef-khan/packages/container/<name>` with the workflow's own token, and the job fails when
the answer is not `private`. The image jobs have `packages: write`, which lets the token read the image.

A failed check means the image is public now, with every version in it. The release does not undo that.
Tell the owner at once.

A new image (one GHCR has never had) is made at its first push, and GitHub's docs do not agree on the
visibility it gets. The check runs after that first push too, so a new image that came out public fails
its release.
