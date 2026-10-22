using System.Text.Json;

using AgentCore.Application.Conversation;
using AgentCore.Application.Conversation.Memory;
using AgentCore.Application.Configuration.Parsing;
using AgentCore.Application.Ports;
using AgentCore.AspNetCore.DependencyInjection;

using HubCore.Tests.Access;
using HubCore.Tests.Desk;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;

using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

using Xunit;

using static HubCore.Tests.Launcher.TestLauncher;

namespace HubCore.Tests.OpenApi;

/// <summary>
/// The contract the web package's API client is generated from.
/// </summary>
/// <remarks>
/// <para>
/// The document is built here rather than by <c>Microsoft.Extensions.ApiDescription.Server</c> at build time. That tool
/// runs a real <c>Program</c>, and an Implementation's startup reads settings and secrets a build machine does not have.
/// </para>
/// <para>
/// Only routes with an operation id are in the document: the Desk open route, the thread list, the answer feedback routes, the widget settings and
/// <c>GET /v1/me</c>.
/// AgentCore's own AG-UI routes are left out by <c>AddHubOpenApi</c>: the AG-UI runtime reads them, and a generated
/// client for them would be wrong rather than merely unused.
/// </para>
/// </remarks>
public sealed class OpenApiDocumentTests
{
    /// <summary>Where the document is written, relative to the repository root.</summary>
    private const string DocumentPath = "web/openapi/hub.json";

    private const string Entries = """
        apiVersion: agentcore/v1
        agents:
          items:
            - { id: helper, instructions: "answer" }
        entries:
          main: { agent: helper }
        """;

    /// <summary>The operations the web package expects to find a function for.</summary>
    private static readonly string[] Expected =
    [
        "listThreads",
        "createThread",
        "getThread",
        "updateThread",
        "deleteThread",
        "getFeedbackSettings",
        "listFeedback",
        "saveFeedback",
        "clearFeedback",
        "getWidgetSettings",
        "goToHubApp",
        "getMe",
    ];

    /// <summary>
    /// Writes the document the generator reads, so a route change shows up as a diff.
    /// </summary>
    /// <remarks>
    /// CI runs the suite and then <c>git diff --exit-code</c> on the file. A route whose shape changed without its client
    /// being regenerated fails there, which is the whole reason the file is checked in rather than built into
    /// <c>obj</c>.
    /// </remarks>
    [Fact]
    public async Task TheDocumentOnDiskMatchesTheRoutes()
    {
        var written = await BuildAsync();
        var path = Path.Combine(RepositoryRoot(), DocumentPath);

        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        await File.WriteAllTextAsync(path, written, TestContext.Current.CancellationToken);

        Assert.False(string.IsNullOrWhiteSpace(written));
    }

    /// <summary>
    /// Every described route answers with a named type, so no generated body comes back as unknown.
    /// </summary>
    /// <remarks>
    /// This is what stops a handler drifting back to a bare <c>IResult</c> with no <c>Produces&lt;T&gt;</c> beside it.
    /// The failure it catches is silent otherwise: the build stays green, the client generates, and every field on the
    /// response is gone.
    /// </remarks>
    [Fact]
    public async Task EveryDescribedRouteNamesTheTypeItAnswersWith()
    {
        using var document = JsonDocument.Parse(await BuildAsync());

        var operations = Operations(document).ToDictionary(o => o.OperationId, o => o.Body);

        Assert.Equal([.. Expected.Order()], [.. operations.Keys.Order()]);

        foreach (var (operationId, body) in operations)
        {
            if (body is null)
            {
                continue;
            }

            // A list route's schema is an array of a named type rather than a $ref itself; the item is what must be named.
            var named = body.Value.TryGetProperty("type", out var type) && type.ValueEquals("array")
                ? body.Value.GetProperty("items")
                : body.Value;

            Assert.True(
                named.TryGetProperty("$ref", out _),
                $"{operationId} answers with an inline schema rather than a named type. "
                    + "Give its route a Produces<T>() naming the record it returns.");
        }
    }

    private static IEnumerable<(string OperationId, JsonElement? Body)> Operations(JsonDocument document)
    {
        foreach (var path in document.RootElement.GetProperty("paths").EnumerateObject())
        {
            foreach (var method in path.Value.EnumerateObject())
            {
                yield return (method.Value.GetProperty("operationId").GetString()!, SuccessBody(method.Value));
            }
        }
    }

    private static JsonElement? SuccessBody(JsonElement operation)
    {
        var responses = operation.GetProperty("responses");

        foreach (var code in (string[])["200", "201"])
        {
            if (responses.TryGetProperty(code, out var response)
                && response.TryGetProperty("content", out var content)
                && content.TryGetProperty("application/json", out var json))
            {
                return json.GetProperty("schema");
            }
        }

        return null;
    }

    private static async Task<string> BuildAsync()
    {
        var settings = TestDesk.Settings(Settings(new Dictionary<string, string?>(AccessSite.Settings("http://erp.test")) { ["PublicChat:Entry"] = "main" }));

        using var host = await new HostBuilder()
            .ConfigureWebHost(web => web
                .UseTestServer()
                .ConfigureServices(services =>
                {
                    services.AddHubCore(new ConfigurationBuilder().AddInMemoryCollection(settings).Build())
                        .AddHubOpenApi()
                        .AddDeskLinking()
                        .AddThreads()
                        .UseAnswerFeedbackStore<InMemoryAnswerFeedbackStore>()
                        .AddPublicChat()
                        .AddErpAccess<Tier>(options =>
                        {
                            options.Roles["Staff"] = Tier.Gold;
                            options.Entries[Tier.Gold] = "main";
                            options.ClientId = "hub";
                        });
                    services.AddRouting();

                    // Present so the route builder reads these as injected services rather than as request bodies.
                    // Nothing calls them: no route is ever invoked here.
                    services.AddSingleton<ILinkedUserStore>(new InMemoryLinkedUserStore());
                    services.AddSingleton<IPersonDirectory>(new FakePersonDirectory());
                    services.AddSingleton<IEntryAgentPicker>(new FakeEntryAgentPicker("main"));
                    services.AddSingleton<IConversations>(new Conversations(new InMemoryConversationStore(), blobs: null));

                    // The AG-UI route is mapped by the public chat, and AgentCore must be booted to map it.
                    services.AddAgentCore(options =>
                    {
                        options.Configuration = ConfigurationLoader.LoadYaml(Entries);
                        options.UseChatClients(_ => new NoModels());
                    });
                })
                .Configure(app =>
                {
                    app.UseRouting();
                    app.UseEndpoints(endpoints =>
                    {
                        endpoints.MapHubCore();
                        endpoints.MapOpenApi();
                    });
                }))
            .StartAsync(TestContext.Current.CancellationToken);

        return await host.GetTestClient()
            .GetStringAsync("/openapi/v1.json", TestContext.Current.CancellationToken)
            .ConfigureAwait(false);
    }

    private static string RepositoryRoot()
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);

        while (directory is not null && !File.Exists(Path.Combine(directory.FullName, "HubCore.slnx")))
        {
            directory = directory.Parent;
        }

        return directory?.FullName
            ?? throw new InvalidOperationException("HubCore.slnx is above no parent of the test binaries.");
    }
}
