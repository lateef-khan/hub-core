using System.Net;
using System.Security.Claims;
using System.Text;

using HubCore.ErpSignIn;
using HubCore.TestKit;

using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Authentication.OpenIdConnect;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.Tests.ErpSignIn;

/// <summary>The ERP sign-in against a fake Frappe site: the OpenID Connect trip, the session cookie, the API guard, and the ERP's users.</summary>
public sealed class ErpSignInTests
{
    private const string Authority = "http://erp.test";
    private const string ClientId = "hub-test";
    private const string Secret = "a-client-secret-of-at-least-32-characters";

    private static CancellationToken Cancel => TestContext.Current.CancellationToken;

    [Fact]
    public async Task ASignedOutBrowserVisitIsSentToTheErpWithPkceAndComesBackWithACookieHoldingThePersonId()
    {
        var personId = Guid.NewGuid();
        await using var site = await Site.StartAsync();
        site.Erp.Sub = personId.ToString();

        var toErp = await site.Browser.GetAsync("/v1/who", navigate: true);

        Assert.Equal(HttpStatusCode.Redirect, toErp.StatusCode);
        var authorize = toErp.Headers.Location!;
        Assert.Equal($"{Authority}/api/method/frappe.integrations.oauth2.authorize", authorize.GetLeftPart(UriPartial.Path));
        var query = Query(authorize);
        Assert.Equal(("code", ClientId, "S256"), (query["response_type"], query["client_id"], query["code_challenge_method"]));
        Assert.Equal("http://localhost/signin-erp", query["redirect_uri"]);
        Assert.Equal(["openid", "email", "profile"], query["scope"].Split(' '));
        Assert.False(string.IsNullOrEmpty(query["code_challenge"]));

        await site.CompleteSignInAsync(query);

        Assert.Equal(personId.ToString(), await site.Browser.TextAsync("/v1/who"));
        // The code is only worth anything with the verifier PKCE made.
        var token = Assert.Single(site.Erp.TokenRequests);
        Assert.Equal(("authorization_code", "abc"), (token["grant_type"], token["code"]));
        Assert.False(string.IsNullOrEmpty(token["code_verifier"]));
    }

    [Fact]
    public async Task ASignedOutFetchGets401AndIsNotSentThroughTheErp()
    {
        await using var site = await Site.StartAsync();

        var response = await site.Browser.GetAsync("/v1/who", navigate: false);

        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
    }

    [Fact]
    public async Task AnIdTokenWhoseSubIsNotAUuidFailsTheSignInAndMakesNoSession()
    {
        await using var site = await Site.StartAsync();
        site.Erp.Sub = "not-a-guid";

        var query = Query((await site.Browser.GetAsync("/signin", navigate: true)).Headers.Location!);
        var callback = await site.CallbackAsync(query);

        Assert.Equal(HttpStatusCode.BadRequest, callback.StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, (await site.Browser.GetAsync("/v1/who", navigate: false)).StatusCode);
    }

    [Fact]
    public async Task AnIdTokenSignedWithAnotherSecretFailsTheSignIn()
    {
        await using var site = await Site.StartAsync(erpSecret: "another-secret-of-at-least-32-characters!!");

        var query = Query((await site.Browser.GetAsync("/signin", navigate: true)).Headers.Location!);

        Assert.Equal(HttpStatusCode.BadRequest, (await site.CallbackAsync(query)).StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, (await site.Browser.GetAsync("/v1/who", navigate: false)).StatusCode);
    }

    [Theory]
    [InlineData("/v1/who", "/v1/who")]
    [InlineData("//evil.test/x", "/start")]
    [InlineData("/\\evil.test/x", "/start")]
    [InlineData("/\t/evil.test", "/start")]
    [InlineData(null, "/start")]
    public async Task AReturnUrlIsKeptOnlyWhenItIsAPathOnThisHost(string? returnUrl, string landsOn)
    {
        await using var site = await Site.StartAsync(more: new() { ["Auth:Erp:DefaultReturnPath"] = "/start" });

        var query = Query((await site.Browser.GetAsync("/signin" + (returnUrl is null ? string.Empty : "?returnUrl=" + Uri.EscapeDataString(returnUrl)), navigate: true)).Headers.Location!);
        var callback = await site.CallbackAsync(query);

        Assert.Equal(HttpStatusCode.Redirect, callback.StatusCode);
        Assert.Equal(landsOn, callback.Headers.Location!.OriginalString);
    }

    [Fact]
    public async Task TheSessionCookieIsHttpOnlyLaxAnAnHourLongAndSliding()
    {
        await using var site = await Site.StartAsync(more: new() { ["Auth:Erp:CookieName"] = "my_session", ["Auth:Erp:SecurePolicy"] = "Always" });
        var query = Query((await site.Browser.GetAsync("/signin", navigate: true)).Headers.Location!);
        var callback = await site.CallbackAsync(query);

        var cookie = callback.Headers.GetValues("Set-Cookie").Single(header => header.StartsWith("my_session=", StringComparison.Ordinal));
        Assert.Contains("httponly", cookie, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("samesite=lax", cookie, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("secure", cookie, StringComparison.OrdinalIgnoreCase);

        var session = site.Services.GetRequiredService<IOptionsMonitor<CookieAuthenticationOptions>>().Get(ErpSignInSchemes.Cookie);
        Assert.Equal((TimeSpan.FromHours(1), true), (session.ExpireTimeSpan, session.SlidingExpiration));
    }

    [Fact]
    public async Task AWriteFromAnotherOriginIsRefusedEvenWithTheCookie()
    {
        await using var site = await Site.StartAsync();
        await site.SignInAsync();

        Assert.Equal(HttpStatusCode.OK, (await site.Browser.PostAsync("/v1/write", fetchSite: "same-origin")).StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, (await site.Browser.PostAsync("/v1/write", fetchSite: "same-site")).StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, (await site.Browser.PostAsync("/v1/write", fetchSite: "cross-site")).StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, (await site.Browser.PostAsync("/v1/write", fetchSite: null)).StatusCode);
    }

    [Fact]
    public async Task ABannedPersonGets401ExceptOnThePathsTheHostLeavesOpenToThem()
    {
        await using var site = await Site.StartAsync(more: new() { ["Auth:Erp:BannedMayCall:0"] = "/v1/me" }, isBanned: _ => true);
        await site.SignInAsync();

        Assert.Equal(HttpStatusCode.Unauthorized, (await site.Browser.GetAsync("/v1/who", navigate: false)).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await site.Browser.GetAsync("/v1/me", navigate: false)).StatusCode);
    }

    [Fact]
    public async Task OpenPathsAnonymousEndpointsAndPathsOutsideTheApiNeedNoSignIn()
    {
        await using var site = await Site.StartAsync();

        Assert.Equal(HttpStatusCode.OK, (await site.Browser.GetAsync("/v1/public/chat", navigate: false)).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await site.Browser.GetAsync("/v1/anonymous", navigate: false)).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await site.Browser.GetAsync("/health", navigate: false)).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await site.Browser.GetAsync("/chat/index.html", navigate: false)).StatusCode);
    }

    [Fact]
    public async Task SignOutEndsTheSessionAndEitherAnswers204InAFrameOrGoesBackToTheErp()
    {
        await using var site = await Site.StartAsync();
        await site.SignInAsync();

        var framed = await site.Browser.GetAsync("/signout?frame=1", navigate: false);
        Assert.Equal(HttpStatusCode.NoContent, framed.StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, (await site.Browser.GetAsync("/v1/who", navigate: false)).StatusCode);

        await site.SignInAsync();
        var plain = await site.Browser.GetAsync("/signout", navigate: true);
        Assert.Equal(HttpStatusCode.Redirect, plain.StatusCode);
        Assert.Equal($"{Authority}/desk", plain.Headers.Location!.OriginalString);
        Assert.Equal(HttpStatusCode.Unauthorized, (await site.Browser.GetAsync("/v1/who", navigate: false)).StatusCode);
    }

    [Theory]
    [InlineData("Authority", "")]
    [InlineData("ClientId", "")]
    [InlineData("ClientSecret", "too-short")]
    [InlineData("ApiKey", "")]
    public async Task AMissingOrWeakSettingStopsTheHostAtStartup(string setting, string value)
    {
        var failure = await Assert.ThrowsAsync<OptionsValidationException>(() => Site.StartAsync(more: new() { [$"Auth:Erp:{setting}"] = value }));

        Assert.Contains($"Auth:Erp:{setting}", failure.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task TheErpUsersAreReadWithTheApiKeyAndBothTheirRolesAndNameComeBack()
    {
        var id = Guid.NewGuid();
        await using var site = await Site.StartAsync();
        site.Erp.Users.Add(new FakeErp.ErpUserDoc("ann@example.test", "Ann Lee", Enabled: true, ["AI-Staff", "Support Team"], id.ToString()));

        var user = await site.Services.GetRequiredService<ErpUsers>().FindByPersonIdAsync(id, Cancel);

        Assert.Equal(["AI-Staff", "Support Team"], user!.Roles);
        Assert.Equal((id, "Ann Lee", true), (user.PersonId, user.FullName, user.Enabled));
        Assert.All(site.Erp.UserCalls, call => Assert.Equal("token key-1:secret-1", call.Authorization));
    }

    [Fact]
    public async Task ATurnedOnUserIsNotBannedAndHoldsItsRolesATurnedOffOrMissingUserIsBanned()
    {
        var on = Guid.NewGuid();
        var off = Guid.NewGuid();
        await using var site = await Site.StartAsync();
        site.Erp.Users.Add(new FakeErp.ErpUserDoc("on@example.test", "On", Enabled: true, ["AI-Admin"], on.ToString()));
        site.Erp.Users.Add(new FakeErp.ErpUserDoc("off@example.test", "Off", Enabled: false, ["AI-Admin"], off.ToString()));

        await using var scope = site.Services.CreateAsyncScope();
        var access = scope.ServiceProvider.GetRequiredService<ErpAccessReader>();

        var turnedOn = await access.ReadAsync(on, Cancel);
        Assert.False(turnedOn.Banned);
        Assert.Equal(["AI-Admin"], turnedOn.Roles);
        Assert.Equal(new ErpAccess(true, []), await access.ReadAsync(off, Cancel));
        Assert.Equal(new ErpAccess(true, []), await access.ReadAsync(Guid.NewGuid(), Cancel));
    }

    [Fact]
    public async Task TwoUsersWithOnePersonIdIsABrokenErpAndPicksNeither()
    {
        var id = Guid.NewGuid();
        await using var site = await Site.StartAsync();
        site.Erp.Users.Add(new FakeErp.ErpUserDoc("a@example.test", "A", Enabled: true, [], id.ToString()));
        site.Erp.Users.Add(new FakeErp.ErpUserDoc("b@example.test", "B", Enabled: true, [], id.ToString()));

        Assert.Null(await site.Services.GetRequiredService<ErpUsers>().FindByPersonIdAsync(id, Cancel));
    }

    [Fact]
    public async Task ThePersonDirectoryReadsNameAndEmailByPersonIdAndByEmail()
    {
        var id = Guid.NewGuid();
        await using var site = await Site.StartAsync();
        site.Erp.Users.Add(new FakeErp.ErpUserDoc("ann@example.test", "Ann Lee", Enabled: true, [], id.ToString()));

        await using var scope = site.Services.CreateAsyncScope();
        var directory = scope.ServiceProvider.GetRequiredService<ErpPersonDirectory>();
        var card = new PersonCard(id.ToString(), "Ann Lee", "ann@example.test");

        Assert.Equal(card, await directory.FindAsync(id.ToString(), Cancel));
        Assert.Equal(card, await directory.FindByEmailAsync("ann@example.test", Cancel));
        Assert.Null(await directory.FindAsync("not-a-guid", Cancel));
        Assert.Null(await directory.FindByEmailAsync("nobody@example.test", Cancel));
    }

    private static Dictionary<string, string> Query(Uri uri)
        => uri.Query.TrimStart('?').Split('&', StringSplitOptions.RemoveEmptyEntries)
            .Select(pair => pair.Split('=', 2))
            .ToDictionary(pair => Uri.UnescapeDataString(pair[0]), pair => Uri.UnescapeDataString(pair[1].Replace('+', ' ')));

    /// <summary>A browser with a cookie jar.</summary>
    private sealed class Browser(HttpClient client)
    {
        private readonly Dictionary<string, string> cookies = [];

        public Task<HttpResponseMessage> GetAsync(string path, bool navigate)
            => SendAsync(new HttpRequestMessage(HttpMethod.Get, path), navigate ? "navigate" : "cors", fetchSite: null);

        public Task<HttpResponseMessage> PostAsync(string path, string? fetchSite)
            => SendAsync(new HttpRequestMessage(HttpMethod.Post, path), "cors", fetchSite);

        public async Task<string> TextAsync(string path)
        {
            var response = await GetAsync(path, navigate: false);
            Assert.Equal(HttpStatusCode.OK, response.StatusCode);
            return await response.Content.ReadAsStringAsync(Cancel);
        }

        public async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, string fetchMode, string? fetchSite)
        {
            request.Headers.Add("Sec-Fetch-Mode", fetchMode);

            if (fetchSite is not null)
            {
                request.Headers.Add("Sec-Fetch-Site", fetchSite);
            }

            if (cookies.Count > 0)
            {
                request.Headers.Add("Cookie", string.Join("; ", cookies.Select(cookie => $"{cookie.Key}={cookie.Value}")));
            }

            var response = await client.SendAsync(request, Cancel);

            if (response.Headers.TryGetValues("Set-Cookie", out var set))
            {
                foreach (var header in set)
                {
                    var pair = header.Split(';')[0].Split('=', 2);

                    if (pair[1].Length == 0 || header.Contains("expires=Thu, 01 Jan 1970", StringComparison.OrdinalIgnoreCase))
                    {
                        cookies.Remove(pair[0]);
                    }
                    else
                    {
                        cookies[pair[0]] = pair[1];
                    }
                }
            }

            return response;
        }
    }

    private sealed class Site(IHost host, FakeErp erp, Browser browser) : IAsyncDisposable
    {
        public FakeErp Erp { get; } = erp;

        public Browser Browser { get; } = browser;

        public IServiceProvider Services => host.Services;

        public static async Task<Site> StartAsync(
            Dictionary<string, string?>? more = null,
            Func<ClaimsPrincipal, bool>? isBanned = null,
            string? erpSecret = null)
        {
            var settings = new Dictionary<string, string?>
            {
                ["Auth:Erp:Authority"] = Authority,
                ["Auth:Erp:ClientId"] = ClientId,
                ["Auth:Erp:ClientSecret"] = Secret,
                ["Auth:Erp:ApiKey"] = "key-1",
                ["Auth:Erp:ApiSecret"] = "secret-1",
            };

            foreach (var (key, value) in more ?? [])
            {
                settings[key] = value;
            }

            var erp = new FakeErp(Authority, ClientId, erpSecret ?? Secret);
            var configuration = new ConfigurationBuilder().AddInMemoryCollection(settings).Build();

            var host = await new HostBuilder()
                .ConfigureWebHost(web => web
                    .UseTestServer()
                    .ConfigureServices(services =>
                    {
                        services.AddRouting();

                        // Before the scheme is added: the handler must be in place when the scheme builds its metadata client.
                        services.PostConfigure<OpenIdConnectOptions>(ErpSignInSchemes.Erp, oidc => oidc.BackchannelHttpHandler = erp);
                        services.AddHubCore(configuration).AddErpSignIn();
                        services.ConfigureHttpClientDefaults(client => client.ConfigurePrimaryHttpMessageHandler(() => erp));
                    })
                    .Configure(app =>
                    {
                        app.UseRouting();
                        app.UseErpSignInOnApi(isBanned);
                        app.UseEndpoints(endpoints =>
                        {
                            endpoints.MapHubCore();
                            endpoints.MapGet("/v1/who", (ClaimsPrincipal user) => user.FindFirstValue(ClaimTypes.NameIdentifier));
                            endpoints.MapGet("/v1/me", () => "me");
                            endpoints.MapPost("/v1/write", () => "written");
                            endpoints.MapGet("/v1/public/chat", () => "open");
                            endpoints.MapGet("/v1/anonymous", () => "open").AllowAnonymous();
                            endpoints.MapGet("/chat/index.html", () => "page");
                        });
                    }))
                .StartAsync(Cancel);

            return new Site(host, erp, new Browser(host.GetTestClient()));
        }

        /// <summary>Plays the browser's side of the callback: the ERP sends it back with a code and the state it was given.</summary>
        public async Task<HttpResponseMessage> CallbackAsync(Dictionary<string, string> authorize)
        {
            Erp.Nonce = authorize["nonce"];

            return await Browser.GetAsync($"/signin-erp?code=abc&state={Uri.EscapeDataString(authorize["state"])}", navigate: true);
        }

        public async Task CompleteSignInAsync(Dictionary<string, string> authorize)
        {
            var callback = await CallbackAsync(authorize);
            Assert.Equal(HttpStatusCode.Redirect, callback.StatusCode);
        }

        public async Task SignInAsync()
        {
            var query = Query((await Browser.GetAsync("/signin", navigate: true)).Headers.Location!);
            await CompleteSignInAsync(query);
        }

        public async ValueTask DisposeAsync()
        {
            await host.StopAsync(Cancel);
            host.Dispose();
        }
    }
}
