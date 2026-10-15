using System.Net;
using System.Text.Json;
using System.Web;

using HubCore.Frappe.Models;
using HubCore.TestKit;

using Xunit;

using static HubCore.Frappe.Tests.TestFrappe;

namespace HubCore.Frappe.Tests;

/// <summary>
/// The user calls at the wire. The replies are ones a live ERPNext v16 sent, with emails and ids replaced. All but
/// <c>user_created_with_roles</c> came to an API user that may read, create and change users but not their roles; that
/// one came to a user that may also change roles. Without that right, ERPNext drops the roles and still answers 200.
/// </summary>
public sealed class UsersClientTests
{
    [Fact]
    public async Task AUserIsFoundByEmailWithTheApiKeyAndAFilterOnTheEmail()
    {
        var wire = Replay("user_list_one");

        var user = await Client(wire).Users.FindByEmailAsync("jw.hackett@example.test", Cancel);

        Assert.Equal("jw.hackett@example.test", user!.Name);
        Assert.True(user.Enabled);
        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", Token), (request.Method, request.Authorization));
        var url = new Uri(request.Url);
        Assert.Equal($"{Api}/resource/User", url.GetLeftPart(UriPartial.Path));
        var query = HttpUtility.ParseQueryString(url.Query);
        Assert.Equal("""[["email","=","jw.hackett@example.test"]]""", query["filters"]);
        Assert.Equal("""["name","email","enabled"]""", query["fields"]);
    }

    [Fact]
    public async Task AUserTurnedOffIsFoundWithEnabledFalse()
    {
        var user = await Client(Replay("user_list_disabled")).Users.FindByEmailAsync("jw.hackett@example.test", Cancel);

        Assert.False(user!.Enabled);
    }

    [Fact]
    public async Task NoUserWithTheEmailIsNull()
    {
        var user = await Client(Replay("user_list_empty")).Users.FindByEmailAsync("ann.lee@example.test", Cancel);

        Assert.Null(user);
    }

    [Fact]
    public async Task AUserIsCreatedWithNoRolesAndNoWelcomeMailWhenNoneAreGiven()
    {
        var wire = Replay("user_created", HttpStatusCode.OK);

        var user = await Client(wire).Users.CreateAsync(
            new() { Email = "jw.hackett@example.test", FirstName = "JW", LastName = "Hackett" }, Cancel);

        Assert.Equal("jw.hackett@example.test", user.Name);
        Assert.True(user.Enabled);
        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Api}/resource/User", Token), (request.Method, request.Url, request.Authorization));
        Assert.Equal(
            """{"email":"jw.hackett@example.test","first_name":"JW","last_name":"Hackett","send_welcome_email":0}""",
            request.Body);
    }

    [Fact]
    public async Task AUserIsCreatedWithTheGivenRolesAsFrappeRoleRows()
    {
        var wire = Replay("user_created_with_roles");

        await Client(wire).Users.CreateAsync(
            new() { Email = "jw.hackett@example.test", FirstName = "JW", LastName = "Hackett", Roles = ["Sales User", "Stock User"] }, Cancel);

        Assert.Equal(
            """{"email":"jw.hackett@example.test","first_name":"JW","last_name":"Hackett","send_welcome_email":0,"roles":[{"role":"Sales User"},{"role":"Stock User"}]}""",
            Assert.Single(wire.Requests).Body);
    }

    // Frappe adds its own frappe row after the rows sent.
    [Fact]
    public async Task AUserIsCreatedWithTheGivenSocialLoginRows()
    {
        var wire = Replay("user_created_with_hub_login");

        var user = await Client(wire).Users.CreateAsync(
            new()
            {
                Email = "jw.hackett@example.test",
                FirstName = "JW",
                LastName = "Hackett",
                SocialLogins = [new() { Provider = "hub", UserId = "jw.hackett@example.test" }],
            },
            Cancel);

        Assert.Equal(
            """{"email":"jw.hackett@example.test","first_name":"JW","last_name":"Hackett","send_welcome_email":0,"social_logins":[{"provider":"hub","userid":"jw.hackett@example.test"}]}""",
            Assert.Single(wire.Requests).Body);
        Assert.Equal([("hub", "jw.hackett@example.test"), ("frappe", ZeroId)], Logins(user));
    }

    [Fact]
    public async Task ACreateForAnEmailERPNextHasThrowsWithTheConflictAndWhatFrappeSaid()
    {
        var wire = Replay("user_duplicate", HttpStatusCode.Conflict);

        var thrown = await Assert.ThrowsAsync<FrappeApiException>(
            () => Client(wire).Users.CreateAsync(new() { Email = "jw.hackett@example.test", FirstName = "JW", LastName = "Hackett" }, Cancel));

        Assert.Equal(HttpStatusCode.Conflict, thrown.StatusCode);
        Assert.Equal("DuplicateEntryError", thrown.ExceptionType);
    }

    [Fact]
    public async Task AUserIsTurnedOffWithAPutOfEnabledZero()
    {
        var wire = Replay("user_disabled");

        var user = await Client(wire).Users.UpdateAsync("jw.hackett@example.test", new() { Enabled = false }, Cancel);

        Assert.False(user.Enabled);
        var request = Assert.Single(wire.Requests);
        Assert.Equal(("PUT", Token), (request.Method, request.Authorization));
        Assert.Equal("/api/resource/User/jw.hackett@example.test", Uri.UnescapeDataString(new Uri(request.Url).AbsolutePath));
        Assert.Equal("""{"enabled":0}""", request.Body);
    }

    [Fact]
    public async Task AUserIsTurnedBackOnWithAPutOfEnabledOne()
    {
        var wire = Replay("user_enabled");

        var user = await Client(wire).Users.UpdateAsync("jw.hackett@example.test", new() { Enabled = true }, Cancel);

        Assert.True(user.Enabled);
        Assert.Equal("""{"enabled":1}""", Assert.Single(wire.Requests).Body);
    }

    [Fact]
    public async Task AWholeUserIsReadByIdWithItsSocialLoginRows()
    {
        var wire = Replay("user_get_with_hub_login");

        var user = await Client(wire).Users.GetAsync("jw.hackett@example.test", Cancel);

        Assert.Equal(("jw.hackett@example.test", true), (user.Name, user.Enabled));
        Assert.Equal([("google", "104857600000000000001"), ("frappe", ZeroId), ("hub", "jw.hackett@example.test")], Logins(user));
        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", Token), (request.Method, request.Authorization));
        Assert.Equal("/api/resource/User/jw.hackett@example.test", Uri.UnescapeDataString(new Uri(request.Url).AbsolutePath));
    }

    // A PUT of social_logins would replace the table; frappe.client.insert appends the one row on the site.
    [Fact]
    public async Task ASocialLoginRowIsAddedThroughFrappeClientInsertAndTheOtherRowsStay()
    {
        var wire = Replay("user_hub_login_added");

        var user = await Client(wire).Users.AddSocialLoginAsync(
            "jw.hackett@example.test", new() { Provider = "hub", UserId = "jw.hackett@example.test" }, Cancel);

        Assert.Equal([("google", "104857600000000000001"), ("frappe", ZeroId), ("hub", "jw.hackett@example.test")], Logins(user));
        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Api}/method/frappe.client.insert", Token), (request.Method, request.Url, request.Authorization));
        Assert.Equal(
            """{"doc":{"doctype":"User Social Login","parenttype":"User","parent":"jw.hackett@example.test","parentfield":"social_logins","provider":"hub","userid":"jw.hackett@example.test"}}""",
            request.Body);
    }

    [Fact]
    public async Task AnUpdateOfAUserERPNextDoesNotHaveThrowsWithNotFound()
    {
        var wire = Replay("user_not_found", HttpStatusCode.NotFound);

        var thrown = await Assert.ThrowsAsync<FrappeApiException>(
            () => Client(wire).Users.UpdateAsync("ghost@example.test", new() { Enabled = false }, Cancel));

        Assert.Equal(HttpStatusCode.NotFound, thrown.StatusCode);
        Assert.Contains("DoesNotExistError", thrown.ResponseBody);
        Assert.Equal("DoesNotExistError", thrown.ExceptionType);
    }

    [Fact]
    public async Task ASuccessThatIsNotAFrappeReplayThrowsWithTheStatusAndBody()
    {
        // A sign-in page in front of ERPNext (Cloudflare Access, for one) answers 200 with a page.
        var thrown = await Assert.ThrowsAsync<FrappeApiException>(
            () => Client(Replay("not_json")).Users.FindByEmailAsync("ann.lee@example.test", Cancel));

        Assert.Equal(HttpStatusCode.OK, thrown.StatusCode);
        Assert.Contains("502 Bad Gateway", thrown.ResponseBody);
        Assert.Null(thrown.ExceptionType);
        Assert.IsAssignableFrom<JsonException>(thrown.InnerException);
    }

    [Fact]
    public async Task ASuccessWithNoDataThrows()
    {
        var thrown = await Assert.ThrowsAsync<FrappeApiException>(
            () => Client(Replay("not_a_list")).Users.FindByEmailAsync("ann.lee@example.test", Cancel));

        Assert.IsAssignableFrom<JsonException>(thrown.InnerException);
    }

    private const string ZeroId = "000000000000000000000000000000000000000";

    private static (string, string?)[] Logins(User user) => [.. user.SocialLogins.Select(login => (login.Provider, login.UserId))];

    private static ReplayingHandler Replay(string payload, HttpStatusCode status = HttpStatusCode.OK)
        => new(payload, status) { Folder = "Frappe" };
}
