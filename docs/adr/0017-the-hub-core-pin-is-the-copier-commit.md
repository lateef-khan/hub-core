# The Hub Core pin is the copier commit

A company's repo keeps the Hub Core version in one place: `_commit` in `.copier-answers.yml`. The image builds, the compose and just files, the version check and the server deploy all read it. `Directory.Build.props` is gone from the ops kit. This supersedes the `Directory.Build.props` part of ADR 0015.

Copier already writes `_commit` on every `copier update`, so a second file would only hold the same number twice. The old file needed a `sed` in `just hub-core-bump` and a check that both numbers matched. With one source, neither is needed. The file name was a C# name that nothing read as C#.

The recipes read the pin with `sed`, without its `v`. The server deploy ships `.copier-answers.yml` with the rest of the kit.

A company that took the kit before this change removes `Directory.Build.props` once, in the same commit as its next `just hub-core-bump`. Copier does not delete a file the template no longer lists.
