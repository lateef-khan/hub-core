# The stock Open WebUI image plus the Python packages the Hub's filters ask Open WebUI to install. Today
# that is LiteLLM, for the doc router. The release workflow builds it from the repository root and
# pushes it as ghcr.io/lateef-khan/hub-open-webui:<version>:
#
#   docker build -f open-webui-image/Dockerfile -t hub-open-webui .
#
# The packages are not listed here. They are the `requirements:` line in the head of the doc router
# (template/hub/<open-webui>/filters/doc_router.py), the same line Open WebUI reads, so the image and
# the filter cannot name different versions. Open WebUI runs `pip install` on that line at every start
# and every time setup saves the filter; with the packages already here, pip finds them and downloads
# nothing.
#
# To bump Open WebUI, change the tag below and read its release notes first.
# The ops kit folder has a template name with braces and spaces; a glob finds it without quoting it.
FROM debian:stable-slim AS requirements
COPY template/hub/ /kit/
RUN sed -n 's/^requirements: *//p' /kit/*open-webui*/filters/doc_router.py | tr ',' '\n' | sed 's/^ *//; s/ *$//; /^$/d' > /requirements.txt \
    && test -s /requirements.txt

FROM ghcr.io/open-webui/open-webui:v0.13.3-slim
COPY --from=requirements /requirements.txt /tmp/requirements.txt
# Into the system Python that Open WebUI runs. LiteLLM needs a newer boto3 than Open WebUI ships, so pip
# replaces it here, once, instead of in every new container.
RUN pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt
