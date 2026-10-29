# The C# libraries are deleted

Hub Core's C# libraries are gone: `HubCore`, `HubCore.Abstractions`, `HubCore.Chatwoot`, `HubCore.EntityFrameworkCore`, `HubCore.Frappe` and `HubCore.Twenty.SignIn`, with their tests, the solution files, the shared MSBuild files, and the NuGet publish in the release workflow. The last release that has them is v0.16.0.

What they did now runs elsewhere. The Rust program `hub-agents` does web chat, phone, knowledge search, the call log and staff sign-in, on Open WebUI. The Rust SDK crates replace the Chatwoot, Open WebUI and GoTo clients. The `hub_erp` Frappe app and the ops kit stay, and so do the files images.

The owner chose to delete them over keeping them beside the Rust program, because a company that still ran them would hold two engines for the same work. Git history keeps them.

The ADRs before this one describe the C# libraries by their ports, packages and calls (`AddErpAccess`, `ILinkedApp` and the like). Read those parts as history. What the ADRs decide about who owns what (Hub Core owns no data, ERPNext is the front door, the company owns its roles) still holds.

The ops kit keeps one file with a C# name, `Directory.Build.props` in a company's repo. It holds `HubCoreVersion`, the one pin that the image builds and the version check read, and nothing reads it as MSBuild. It keeps its name so that a company's pin does not move.

> Superseded in part by ADR 0016: the npm package is deleted too.

> Superseded in part by ADR 0017: the pin is `_commit` in `.copier-answers.yml`, and `Directory.Build.props` is gone.
