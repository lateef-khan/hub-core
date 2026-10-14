using System.ComponentModel.DataAnnotations;

using HubCore.TestKit;

using Microsoft.Extensions.Options;

using Xunit;

using static HubCore.Chatwoot.Tests.TestChatwoot;

namespace HubCore.Chatwoot.Tests;

/// <summary>Each Chatwoot API with its own credential: a client may hold one, and each API checks its own before it sends.</summary>
public sealed class CredentialTests
{
    [Fact]
    public async Task AnApplicationCallWithoutTheApplicationTokenThrowsNamingItAndSendsNothing()
    {
        var wire = new ReplayingHandler("teams") { Folder = "Chatwoot" };
        var client = With(wire, apiAccessToken: "", platformToken: PlatformToken);

        var failure = await Assert.ThrowsAsync<InvalidOperationException>(() => client.Teams.ListAsync(Cancel));

        Assert.Equal("Set ChatwootOptions.ApiAccessToken to call Chatwoot's Application API.", failure.Message);
        Assert.Empty(wire.Requests);
    }

    [Fact]
    public async Task APlatformCallWithoutThePlatformTokenThrowsNamingItAndSendsNothing()
    {
        var wire = new ReplayingHandler("sso_link") { Folder = "Chatwoot" };
        var client = With(wire, apiAccessToken: ApiToken, platformToken: null);

        var failure = await Assert.ThrowsAsync<InvalidOperationException>(() => client.Platform.Users.LoginAsync(4, Cancel));

        Assert.Equal("Set ChatwootOptions.PlatformToken to call Chatwoot's Platform API.", failure.Message);
        Assert.Empty(wire.Requests);
    }

    [Fact]
    public async Task AClientWithOnlyThePlatformTokenMakesPlatformCalls()
    {
        var wire = new ReplayingHandler("sso_link") { Folder = "Chatwoot" };

        await With(wire, apiAccessToken: "", platformToken: PlatformToken).Platform.Users.LoginAsync(4, Cancel);

        Assert.Equal(PlatformToken, Assert.Single(wire.Requests).Token);
    }

    [Theory]
    [InlineData("api-token", null, true)]
    [InlineData("", "platform-token", true)]
    [InlineData("", null, false)]
    [InlineData(" ", " ", false)]
    public void TheSettingsNeedAtLeastOneToken(string apiAccessToken, string? platformToken, bool valid)
    {
        var options = new ChatwootOptions { BaseUrl = "http://chatwoot.test/", AccountId = 2, ApiAccessToken = apiAccessToken, PlatformToken = platformToken };

        Assert.Equal(valid, Validator.TryValidateObject(options, new ValidationContext(options), validationResults: null, validateAllProperties: true));
    }

    private static ChatwootClient With(HttpMessageHandler wire, string apiAccessToken, string? platformToken)
        => new(new HttpClient(wire), Options.Create(new ChatwootOptions
        {
            BaseUrl = "http://chatwoot.test/",
            AccountId = 2,
            ApiAccessToken = apiAccessToken,
            PlatformToken = platformToken,
        }));
}
