using HubCore.Access;
using HubCore.ErpSignIn;

using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.Tests.Access;

/// <summary>What the company gets wrong is caught at startup, and what it gives lands in the ERP sign-in.</summary>
public sealed class StartupTests
{
    [Fact]
    public async Task AnEntryTheDocumentDoesNotDeclareFailsTheStartAndNamesIt()
    {
        var document = AccessSite.Document.Replace("\n  gamma: { agent: helper }", string.Empty, StringComparison.Ordinal);

        var failure = await Assert.ThrowsAsync<InvalidOperationException>(() => AccessSite.StartAsync(document: document));

        Assert.Contains("gamma", failure.Message, StringComparison.Ordinal);
        Assert.DoesNotContain("alpha", failure.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task AnUndefinedPermissionOrABlankNameStopsTheHost()
    {
        Action<ErpAccessOptions<Tier>>[] mistakes =
        [
            options => options.Roles["Role-X"] = (Tier)99,
            options => options.Roles[" "] = Tier.Gold,
            options => options.Entries[Tier.Billing] = " ",
            options => options.Entries[(Tier)99] = "alpha",
            options => options.DeskPermission = (Tier)99,
            options => options.CacheLifetime = TimeSpan.Zero,
        ];

        foreach (var mistake in mistakes)
        {
            // The sign-in reads the access options too, so the same failure can come twice, in one AggregateException.
            var failure = await Assert.ThrowsAnyAsync<Exception>(() => AccessSite.StartAsync(mistake));

            Assert.Contains("Hub Core: ErpAccess names an undefined Permission", failure.Message, StringComparison.Ordinal);
        }
    }

    [Fact]
    public void TheCompanysClientIdAndCookieNameGoIntoTheSignInAndAnHttpErpKeepsThePlainCookie()
    {
        var sign = SignIn("http://erp.test");

        Assert.Equal((TierAccess.ClientId, TierAccess.CookieName, CookieSecurePolicy.SameAsRequest), (sign.ClientId, sign.CookieName, sign.SecurePolicy));
    }

    [Fact]
    public void WhereTheErpIsOnHttpsTheCookieIsAHostCookieSentOnlyOverHttps()
    {
        var sign = SignIn("https://erp.example.com");

        Assert.Equal(("__Host-" + TierAccess.CookieName, CookieSecurePolicy.Always), (sign.CookieName, sign.SecurePolicy));
    }

    [Fact]
    public void ConfigurationNamesAnotherClientIdAndTheCompanysIsTheFallback()
    {
        var sign = SignIn("http://erp.test", new() { ["Auth:Erp:ClientId"] = "staging-hub" });

        Assert.Equal("staging-hub", sign.ClientId);
    }

    [Fact]
    public void ABannedPersonMayStillCallMeAlongsideWhatTheHostLeavesOpenToThem()
    {
        var sign = SignIn("http://erp.test", sign: options => options.BannedMayCall = ["/v1/status"]);

        Assert.Equal(["/v1/status", HubRoutes.MePattern], sign.BannedMayCall);
    }

    [Fact]
    public void TheSignInOptionsTheHostSetsApplyWhicheverCallComesFirst()
    {
        var before = SignIn("http://erp.test", sign: options => options.DefaultReturnPath = "/chat/", signInFirst: true);
        var after = SignIn("http://erp.test", sign: options => options.DefaultReturnPath = "/chat/", signInFirst: false);

        Assert.Equal(("/chat/", "/chat/"), (before.DefaultReturnPath, after.DefaultReturnPath));
    }

    [Fact]
    public void CallingAddErpAccessTwiceIsAMistake()
    {
        var services = new ServiceCollection();
        var hub = services.AddHubCore(new ConfigurationBuilder().Build()).AddErpAccess<Tier>(TierAccess.Configure);

        Assert.Throws<InvalidOperationException>(() => hub.AddErpAccess<Tier>(TierAccess.Configure));
    }

    private static ErpSignInOptions SignIn(string authority, Dictionary<string, string?>? more = null, Action<ErpSignInOptions>? sign = null, bool signInFirst = true)
    {
        var settings = AccessSite.Settings(authority);

        foreach (var (key, value) in more ?? [])
        {
            settings[key] = value;
        }

        var services = new ServiceCollection();
        var hub = services.AddHubCore(new ConfigurationBuilder().AddInMemoryCollection(settings).Build());

        if (signInFirst)
        {
            hub.AddErpSignIn(sign).AddErpAccess<Tier>(TierAccess.Configure);
        }
        else
        {
            hub.AddErpAccess<Tier>(TierAccess.Configure).AddErpSignIn(sign);
        }

        using var provider = services.BuildServiceProvider();

        return provider.GetRequiredService<IOptions<ErpSignInOptions>>().Value;
    }
}
