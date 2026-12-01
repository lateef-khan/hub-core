# open-webui-image: the Hub's Open WebUI

The stock Open WebUI image plus the Python packages the Hub's filters ask Open WebUI to install. Today
that is LiteLLM, for the doc router ([docs/open-webui/doc-router.md](../docs/open-webui/doc-router.md)).
It has no company input, so the release workflow pushes it as `ghcr.io/lateef-khan/hub-open-webui:<version>`,
and compose runs it as the `open-webui` service (`hub/open-webui/compose.yaml`). A company's CI and
server only pull it, at the Hub Core release in `.copier-answers.yml`, with the Hub Core key like the
`hub-agents` image.

Why: a filter's `requirements:` line makes Open WebUI run `pip install` when setup saves the filter and
at every start, into the container only. On the stock image every new container downloaded LiteLLM again,
and when the download failed the doc router found no LiteLLM and did nothing. In this image the packages
are installed once, at build time. The `pip install` Open WebUI still runs finds them and downloads
nothing.

## The version has one home

The Dockerfile does not name LiteLLM. It reads the `requirements:` line of the doc router
(`template/hub/<open-webui>/filters/doc_router.py`) and installs that line, so the image and the filter
cannot drift. To bump LiteLLM, change that line, and `tests/open-webui/requirements.txt` with it. Do not
add a version to the Dockerfile.

That is also why the build context is the repository root:

```sh
docker build -f open-webui-image/Dockerfile -t ghcr.io/lateef-khan/hub-open-webui:local .
open-webui-image/test/test.sh ghcr.io/lateef-khan/hub-open-webui:local
```

`test/test.sh` runs the image with no network and fails when pip needs the package index for the router's
`requirements:` line, or when `litellm.adecisions` does not import. CI runs it on every change to this
folder or to the router's head, and the release workflow runs it before it pushes.

## Open WebUI version

The `FROM` line is the one place Open WebUI's version is written for the image. To bump it, read Open
WebUI's release notes, change the tag, and change the other places that name the version (`grep -rn
0.13.3`).
