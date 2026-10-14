using System.Net;

using HubCore.Launcher;

using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.FileProviders;

using Xunit;

namespace HubCore.Tests.Launcher;

/// <summary>
/// The middleware and routing that keep the Launcher's pages on <see cref="HubOptions.Host"/>, and let the Launcher
/// frame the chat and the Implementation's own pages.
/// </summary>
public sealed class HubHostTests : IDisposable
{
    private const string HubHost = "hub.example.test";
    private const string ChatHost = "chat.example.test";

    private readonly string _wwwroot = Directory.CreateTempSubdirectory("hub-host-tests").FullName;

    public HubHostTests()
    {
        var chat = Path.Combine(_wwwroot, "chat");
        Directory.CreateDirectory(chat);
        File.WriteAllText(Path.Combine(chat, "hub.html"), "<html>hub</html>");
        File.WriteAllText(Path.Combine(chat, "settings.html"), "<html>settings</html>");
        File.WriteAllText(Path.Combine(chat, "index.html"), "<html>index</html>");
    }

    [Fact]
    public async Task TheHubHostServesTheLauncherAtTheRoot()
    {
        await using var app = await StartAsync(HubHost);

        var response = await GetAsync(app, HubHost, "/");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal("<html>hub</html>", await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken));
    }

    [Fact]
    public async Task TheLauncherRootMayNeverBeFramed()
    {
        await using var app = await StartAsync(HubHost, widgetOrigin: "http://localhost:8899");

        var response = await GetAsync(app, HubHost, "/");

        Assert.Equal("frame-ancestors 'none'", Assert.Single(response.Headers.GetValues("Content-Security-Policy")));
    }

    [Fact]
    public async Task AnImplementationPageMayOnlyBeFramedBySelfNotByAWidgetOrigin()
    {
        await using var app = await StartAsync(HubHost, widgetOrigin: "http://localhost:8899");

        var response = await GetAsync(app, HubHost, "/chat/settings.html");

        Assert.Equal("frame-ancestors 'self'", Assert.Single(response.Headers.GetValues("Content-Security-Policy")));
    }

    [Fact]
    public async Task TheChatHostDoesNotServeTheLauncherPages()
    {
        await using var app = await StartAsync(HubHost);

        var settings = await GetAsync(app, ChatHost, "/chat/settings.html");
        var root = await GetAsync(app, ChatHost, "/");

        Assert.Equal((HttpStatusCode.NotFound, HttpStatusCode.NotFound), (settings.StatusCode, root.StatusCode));
    }

    [Fact]
    public async Task ChatPagesMayBeFramedBySelf()
    {
        await using var app = await StartAsync(hubHost: "", widgetOrigin: "http://localhost:8899");

        var response = await GetAsync(app, ChatHost, "/chat/");

        Assert.Equal("frame-ancestors 'self' http://localhost:8899", Assert.Single(response.Headers.GetValues("Content-Security-Policy")));
    }

    [Fact]
    public async Task WithNoHubHostEveryHostServesTheLauncher()
    {
        await using var app = await StartAsync(hubHost: "");

        var response = await GetAsync(app, "localhost:5299", "/");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal("<html>hub</html>", await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken));
    }

    [Theory]
    [InlineData("/chat//settings.html")]
    [InlineData("/chat/settings.html/")]
    [InlineData("/CHAT/Settings.html")]
    [InlineData("//chat/hub.html")]
    public async Task ADifferentlySpelledLauncherPagePathIsAlso404OnTheChatHost(string path)
    {
        await using var app = await StartAsync(HubHost);

        var context = await SendAsync(app, ChatHost, path);

        Assert.Equal(StatusCodes.Status404NotFound, context.Response.StatusCode);
    }

    [Fact]
    public async Task TheHubHostStillServesAnImplementationPageAtItsExactPath()
    {
        await using var app = await StartAsync(HubHost);

        var context = await SendAsync(app, HubHost, "/chat/settings.html");

        Assert.Equal(StatusCodes.Status200OK, context.Response.StatusCode);
    }

    public void Dispose() => Directory.Delete(_wwwroot, recursive: true);

    private async Task<WebApplication> StartAsync(string hubHost, string? widgetOrigin = null)
    {
        var settings = new Dictionary<string, string?>
        {
            ["Hub:Host"] = hubHost,
            ["Hub:HubOnlyPages:0"] = "settings.html",
        };

        if (widgetOrigin is not null)
        {
            settings["Widget:AllowedOrigins:0"] = widgetOrigin;
        }

        var configuration = new ConfigurationBuilder().AddInMemoryCollection(settings).Build();

        var builder = WebApplication.CreateSlimBuilder();
        builder.WebHost.UseTestServer();
        builder.Environment.WebRootPath = _wwwroot;
        builder.Environment.WebRootFileProvider = new PhysicalFileProvider(_wwwroot);
        builder.Services.AddOptions<HubOptions>().Bind(configuration.GetSection(HubOptions.SectionName));

        var app = builder.Build();

        app.UseWidgetFrameAncestors(configuration);
        app.UseHubHost();
        app.UseStaticFiles();
        app.MapFallbackToFile("/chat/{*path:nonfile}", "chat/index.html");
        app.MapHubPage();

        await app.StartAsync(TestContext.Current.CancellationToken);

        return app;
    }

    private static Task<HttpResponseMessage> GetAsync(WebApplication app, string host, string path)
    {
        var request = new HttpRequestMessage(HttpMethod.Get, path);
        request.Headers.Host = host;
        return app.GetTestClient().SendAsync(request, TestContext.Current.CancellationToken);
    }

    /// <summary>
    /// Sends a request with <paramref name="path"/> set verbatim, so a repeated or leading <c>//</c> reaches the pipeline
    /// exactly as written instead of being normalized away before the request is sent.
    /// </summary>
    private static Task<HttpContext> SendAsync(WebApplication app, string host, string path)
        => app.GetTestServer().SendAsync(
            context =>
            {
                context.Request.Method = HttpMethods.Get;
                context.Request.Host = new HostString(host);
                context.Request.Path = path;
            },
            TestContext.Current.CancellationToken);
}
