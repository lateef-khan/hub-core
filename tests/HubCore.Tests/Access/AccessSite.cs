using AgentCore.Application.Configuration.Parsing;

using HubCore.Access;
using HubCore.ErpSignIn;
using HubCore.Tests.ErpSignIn;

using Microsoft.AspNetCore.Authentication.OpenIdConnect;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

using Xunit;

namespace HubCore.Tests.Access;

/// <summary>
/// A host with the ERP sign-in and the access model, against a fake ERP: the pipeline a company writes, and one gated route
/// per <see cref="Tier"/>.
/// </summary>
internal sealed class AccessSite(IHost host, FakeErp erp, Browser browser) : IAsyncDisposable
{
    public const string Secret = "a-client-secret-of-at-least-32-characters";

    /// <summary>A document that declares every entry the made-up company's Agents run, so the start-up check passes.</summary>
    public const string Document = """
        apiVersion: agentcore/v1
        agents:
          items:
            - { id: helper, instructions: "answer" }
        entries:
          alpha: { agent: helper }
          beta: { agent: helper }
          gamma: { agent: helper }
        """;

    private static CancellationToken Cancel => TestContext.Current.CancellationToken;

    public FakeErp Erp { get; } = erp;

    public Browser Browser { get; } = browser;

    public IServiceProvider Services => host.Services;

    public static async Task<AccessSite> StartAsync(Action<ErpAccessOptions<Tier>>? more = null, string document = Document)
    {
        const string authority = "http://erp.test";

        var erp = new FakeErp(authority, TierAccess.ClientId, Secret);
        var configuration = new ConfigurationBuilder().AddInMemoryCollection(Settings(authority)).Build();

        var host = await new HostBuilder()
            .ConfigureWebHost(web => web
                .UseTestServer()
                .ConfigureServices(services =>
                {
                    services.AddRouting();
                    services.AddSingleton(ConfigurationLoader.LoadYaml(document));

                    // Before the scheme is added: the handler must be in place when the scheme builds its metadata client.
                    services.PostConfigure<OpenIdConnectOptions>(ErpSignInSchemes.Erp, oidc => oidc.BackchannelHttpHandler = erp);
                    services.AddHubCore(configuration).AddErpAccess<Tier>(options =>
                    {
                        TierAccess.Configure(options);
                        more?.Invoke(options);
                    });
                    services.ConfigureHttpClientDefaults(client => client.ConfigurePrimaryHttpMessageHandler(() => erp));
                })
                .Configure(app =>
                {
                    app.UseRouting();
                    app.UseErpSignInOnApi(ErpAccessClaims.IsBanned);
                    app.UseAuthorization();
                    app.UseEndpoints(endpoints =>
                    {
                        endpoints.MapHubCore();
                        endpoints.MapGet("/v1/ping", () => "ok");
                        endpoints.MapGet("/agui/ping", () => "ok");

                        foreach (var tier in Enum.GetValues<Tier>())
                        {
                            endpoints.MapGet($"/v1/gate/{tier}", () => "ok").RequirePermission(tier);
                        }

                        endpoints.MapGet("/v1/gate/gold-or-silver", () => "ok").RequireAnyPermission(Tier.Gold, Tier.Silver);
                    });
                }))
            .StartAsync(Cancel);

        return new AccessSite(host, erp, new Browser(host.GetTestClient()));
    }

    /// <summary>The settings the ERP sign-in reads that the made-up company does not give in code.</summary>
    public static Dictionary<string, string?> Settings(string authority)
        => new()
        {
            ["Auth:Erp:Authority"] = authority,
            ["Auth:Erp:ClientSecret"] = Secret,
            ["Auth:Erp:ApiKey"] = "key-1",
            ["Auth:Erp:ApiSecret"] = "secret-1",
        };

    /// <summary>Adds an ERP user whose Person id is <paramref name="personId"/>.</summary>
    public void AddUser(Guid personId, string fullName, bool enabled, params string[] roles)
        => Erp.Users.Add(new FakeErp.ErpUserDoc($"{personId:N}@example.test", fullName, enabled, roles, personId.ToString()));

    /// <summary>Signs a browser in as the ERP user <paramref name="personId"/> with the whole OpenID Connect trip.</summary>
    public async Task SignInAsync(Guid personId)
    {
        Erp.Sub = personId.ToString();

        var authorize = Browser.Query((await Browser.GetAsync("/signin", navigate: true)).Headers.Location!);
        Erp.Nonce = authorize["nonce"];

        var callback = await Browser.GetAsync($"/signin-erp?code=abc&state={Uri.EscapeDataString(authorize["state"])}", navigate: true);
        Assert.Equal(System.Net.HttpStatusCode.Redirect, callback.StatusCode);
    }

    public async ValueTask DisposeAsync()
    {
        await host.StopAsync(Cancel);
        host.Dispose();
    }
}
