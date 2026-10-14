using System.Net;

using Microsoft.Extensions.Options;

using HubCore.TestKit;

using Xunit;

namespace HubCore.Twenty.SignIn.Tests;

public sealed class CrmUsersTests
{
    [Fact]
    public async Task ANewUserIsAskedOfTheAddOnWithTheSecretAndASplitName()
    {
        var wire = new ReplayingHandler("crm_user_created", HttpStatusCode.Created) { Folder = "Twenty" };

        var id = await Users(wire).CreateUserAsync("JW Hackett", "jw.hackett@example.test", Cancel);

        Assert.Equal("b3b3aae7-1714-4fd6-9002-093eab25e3bd", id);
        var request = Assert.Single(wire.Requests);
        Assert.Equal("https://crm.example.test/auth/hub/users", request.Url);
        Assert.Equal("Bearer hub-secret", request.Authorization);
        Assert.Equal("""{"email":"jw.hackett@example.test","firstName":"JW","lastName":"Hackett"}""", request.Body);
    }

    [Fact]
    public async Task DeletingAUserAsksTheAddOnWithTheSecret()
    {
        var wire = new ReplayingHandler(payload: null, HttpStatusCode.NoContent) { Folder = "Twenty" };

        await Users(wire).DeleteUserAsync("b3b3aae7-1714-4fd6-9002-093eab25e3bd", Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal("DELETE", request.Method);
        Assert.Equal("https://crm.example.test/auth/hub/users/b3b3aae7-1714-4fd6-9002-093eab25e3bd", request.Url);
        Assert.Equal("Bearer hub-secret", request.Authorization);
    }

    [Fact]
    public async Task TheLastAdminIsCrmRefused()
    {
        var wire = new ReplayingHandler(payload: null, HttpStatusCode.Conflict) { Folder = "Twenty" };

        var refused = await Assert.ThrowsAsync<CrmRefusedException>(() => Users(wire).DeleteUserAsync("u1", Cancel));
        Assert.Equal("CRM will not remove its last admin. Make another CRM admin first.", refused.Message);
    }

    [Fact]
    public async Task AFailedDeleteIsCrmUnavailable()
    {
        var wire = new ReplayingHandler(payload: null, HttpStatusCode.BadGateway) { Folder = "Twenty" };

        await Assert.ThrowsAsync<CrmUnavailableException>(() => Users(wire).DeleteUserAsync("u1", Cancel));
    }

    [Fact]
    public void TheSignInUrlGoesToTheAddOnOnTheCrmAddressWithANote()
    {
        var url = new Uri(Users(new ReplayingHandler(payload: null) { Folder = "Twenty" }).SignInUrl("3b7c1d52"));

        Assert.Equal("https://crm.example.test/auth/hub", url.GetLeftPart(UriPartial.Path));
        Assert.StartsWith("note=ey", url.Query.TrimStart('?'));
    }

    [Fact]
    public async Task AnEmptyBaseUrlIsCrmUnavailableNotARelativeUriCrash()
    {
        var options = Options.Create(new TwentySignInOptions { BaseUrl = string.Empty, HubSecret = "hub-secret" });
        var users = new CrmUsers(
            new HttpClient(new ReplayingHandler(payload: null) { Folder = "Twenty" }),
            options,
            new TestTimeProvider(DateTimeOffset.UtcNow));

        var refused = await Assert.ThrowsAsync<CrmUnavailableException>(
            () => users.CreateUserAsync("Ann Lee", "ann.lee@example.test", Cancel));
        Assert.Equal("CRM is not set up yet.", refused.Message);
    }

    [Fact]
    public async Task AFailedCreateIsCrmUnavailable()
    {
        var wire = new ReplayingHandler(payload: null, HttpStatusCode.NotFound) { Folder = "Twenty" };

        var refused = await Assert.ThrowsAsync<CrmUnavailableException>(
            () => Users(wire).CreateUserAsync("Ann Lee", "ann.lee@example.test", Cancel));
        Assert.Equal("CRM did not answer.", refused.Message);
    }

    [Fact]
    public async Task AOneWordNameSplitsToFirstNameOnly()
    {
        var wire = new ReplayingHandler("crm_user_created", HttpStatusCode.Created) { Folder = "Twenty" };

        var id = await Users(wire).CreateUserAsync("Cher", "cher@example.test", Cancel);

        Assert.Equal("b3b3aae7-1714-4fd6-9002-093eab25e3bd", id);
        var request = Assert.Single(wire.Requests);
        Assert.Equal("""{"email":"cher@example.test","firstName":"Cher","lastName":""}""", request.Body);
    }

    [Fact]
    public async Task ASuccessWithNoJsonBodyIsCrmUnavailable()
    {
        // A sign-in page in front of the add-on (Cloudflare Access, for one) answers 200 with a body
        // that is not the add-on's reply.
        var wire = new ReplayingHandler(payload: null, HttpStatusCode.OK) { Folder = "Twenty" };

        var refused = await Assert.ThrowsAsync<CrmUnavailableException>(
            () => Users(wire).CreateUserAsync("Ann Lee", "ann.lee@example.test", Cancel));
        Assert.Equal("CRM did not answer.", refused.Message);
    }

    [Fact]
    public async Task AnAddOnThatNeverAnswersIsCrmUnavailable()
    {
        var users = new CrmUsers(
            new HttpClient(new HangingHandler()) { Timeout = TimeSpan.FromMilliseconds(50) },
            Options.Create(new TwentySignInOptions { BaseUrl = "https://crm.example.test", HubSecret = "hub-secret" }),
            new TestTimeProvider(DateTimeOffset.UtcNow));

        var refused = await Assert.ThrowsAsync<CrmUnavailableException>(
            () => users.CreateUserAsync("Ann Lee", "ann.lee@example.test", Cancel));
        Assert.Equal("CRM did not answer.", refused.Message);
    }

    private static CancellationToken Cancel => TestContext.Current.CancellationToken;

    private static CrmUsers Users(ReplayingHandler wire) => new(
        new HttpClient(wire),
        Options.Create(new TwentySignInOptions { BaseUrl = "https://crm.example.test", HubSecret = "hub-secret" }),
        new TestTimeProvider(DateTimeOffset.UtcNow));

    private sealed class HangingHandler : HttpMessageHandler
    {
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            await Task.Delay(Timeout.Infinite, cancellationToken);
            return new HttpResponseMessage(HttpStatusCode.OK);
        }
    }
}
