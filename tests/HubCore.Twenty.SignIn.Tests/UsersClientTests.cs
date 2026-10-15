using System.Net;

using HubCore.Twenty.SignIn.Models;
using HubCore.TestKit;

using Xunit;

using static HubCore.Twenty.SignIn.Tests.TestTwenty;

namespace HubCore.Twenty.SignIn.Tests;

/// <summary>The add-on's user endpoints at the wire. The reply is the one a live CRM sent.</summary>
public sealed class UsersClientTests
{
    [Fact]
    public async Task AUserIsCreatedWithTheSecretAndTheNameParts()
    {
        var wire = new ReplayingHandler("crm_user_created", HttpStatusCode.Created) { Folder = "Twenty" };

        var user = await Client(wire).Users.CreateAsync(
            new() { Email = "jw.hackett@example.test", FirstName = "JW", LastName = "Hackett" }, Cancel);

        Assert.Equal("b3b3aae7-1714-4fd6-9002-093eab25e3bd", user.Id);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Auth}/users", $"Bearer {Secret}"), (request.Method, request.Url, request.Authorization));
        Assert.Equal("""{"email":"jw.hackett@example.test","firstName":"JW","lastName":"Hackett"}""", request.Body);
    }

    [Fact]
    public async Task ARefusedCreateThrowsWithTheStatus()
    {
        var wire = new ReplayingHandler("not_json", HttpStatusCode.BadGateway) { Folder = "Twenty" };

        var thrown = await Assert.ThrowsAsync<TwentyApiException>(
            () => Client(wire).Users.CreateAsync(new() { Email = "ann.lee@example.test", FirstName = "Ann", LastName = "Lee" }, Cancel));

        Assert.Equal(HttpStatusCode.BadGateway, thrown.StatusCode);
        Assert.Contains("502 Bad Gateway", thrown.ResponseBody);
    }

    [Fact]
    public async Task ASuccessThatIsNotTheAddOnsReplyThrowsWithTheStatusAndBody()
    {
        // A sign-in page in front of the CRM (Cloudflare Access, for one) answers 200 with a page.
        var wire = new ReplayingHandler("not_json") { Folder = "Twenty" };

        var thrown = await Assert.ThrowsAsync<TwentyApiException>(
            () => Client(wire).Users.CreateAsync(new() { Email = "ann.lee@example.test", FirstName = "Ann", LastName = "Lee" }, Cancel));

        Assert.Equal(HttpStatusCode.OK, thrown.StatusCode);
        Assert.Contains("502 Bad Gateway", thrown.ResponseBody);
        Assert.IsAssignableFrom<System.Text.Json.JsonException>(thrown.InnerException);
    }

    [Fact]
    public async Task AUserIsDeletedWithTheSecret()
    {
        var wire = new ReplayingHandler(payload: null, HttpStatusCode.NoContent) { Folder = "Twenty" };

        await Client(wire).Users.DeleteAsync("b3b3aae7-1714-4fd6-9002-093eab25e3bd", Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(
            ("DELETE", $"{Auth}/users/b3b3aae7-1714-4fd6-9002-093eab25e3bd", $"Bearer {Secret}"),
            (request.Method, request.Url, request.Authorization));
    }

    [Theory]
    [InlineData(HttpStatusCode.Conflict)]
    [InlineData(HttpStatusCode.BadGateway)]
    public async Task ARefusedDeleteThrowsWithTheStatus(HttpStatusCode status)
    {
        var wire = new ReplayingHandler(payload: null, status) { Folder = "Twenty" };

        var thrown = await Assert.ThrowsAsync<TwentyApiException>(() => Client(wire).Users.DeleteAsync("u1", Cancel));

        Assert.Equal(status, thrown.StatusCode);
    }
}
