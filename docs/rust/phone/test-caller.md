# test-caller

`test-caller` is a dev tool, not part of the image: a scripted caller that opens a direct
GPT-Live session and plays recorded lines (`tests/audio/*.pcm`, PCM16 at 24 kHz) into the same
call code. The lines in `tests/audio` are `price` ("how much was that again"), `person` ("can I talk to a person") and `bye` ("no, that's all, thanks, bye"). The first line, `console`, which names a machine, is not kept in the repository: it is recorded at the release test pass with a placeholder model ("x80") and put in `OPENWEBUI_TEST_CALLER_AUDIO_DIR`. It uses the feature's settings and `OPENWEBUI_HUB_URL`, `OPENWEBUI_HUB_TOKEN` and `OPENWEBUI_HUB_PASSWORD`, plus `OPENWEBUI_TEST_CALLER_SCRIPTS` (such as
`console,price,person;console,bye`, one call per script), `OPENWEBUI_TEST_CALLER_AUDIO_DIR`,
`OPENWEBUI_TEST_CALLER_CALLS` and `OPENWEBUI_TEST_CALLER_TOOL_PORT` (`8790`; Open WebUI's phone tool must point at it). It talks to the real model and to OpenAI.
