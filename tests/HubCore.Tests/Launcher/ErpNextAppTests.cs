using System.Net;

using HubCore.Launcher;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;
using HubCore.Tests.Desk;

using Microsoft.Extensions.DependencyInjection;

using Xunit;

using static HubCore.Tests.Launcher.TestLauncher;

namespace HubCore.Tests.Launcher;

/// <summary>
/// The ERPNext Linked app through <see cref="LinkPerson"/>. The replies are hand-made in Frappe v16's documented REST
/// shape, to be replaced by ones a live ERPNext sent.
/// </summary>
public sealed class ErpNextAppTests
{
    private const string PersonId = "person-1";
    private const string Users = "http://erp.test/api/resource/User";
    private const string Token = "token key-1:secret-1";
    private static readonly PersonCard Jw = new(PersonId, "JW Hackett", "jw.hackett@example.test");

    // The adopted user has the Sales User role (erp_user_enabled lists it). Any write to it could change roles, so the
    // only call allowed is the lookup.
    [Fact]
    public async Task AnErpUserWithThePersonsEmailIsAdoptedWithItsRolesAndNoWrite()
    {
        var wire = Replay("erp_user_list_one");
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(wire, links);

        var state = await host.Get<LinkPerson>().RunAsync(PersonId, "erp", Cancel);

        Assert.Equal(LinkState.Ready, state);
        Assert.Equal([new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true)], links.All);
        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", Token), (request.Method, request.Authorization));
        Assert.StartsWith(Users, request.Url, StringComparison.Ordinal);
    }

    [Fact]
    public async Task AnErpUserTurnedOffIsAdoptedAndTurnedBackOn()
    {
        var wire = Replay("erp_user_list_disabled", "erp_user_enabled");
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(wire, links);

        await host.Get<LinkPerson>().RunAsync(PersonId, "erp", Cancel);

        Assert.Equal([new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true)], links.All);
        Assert.Equal(["GET", "PUT"], wire.Requests.Select(request => request.Method));
        Assert.Equal("""{"enabled":1}""", wire.Requests[1].Body);
        Assert.Equal("/api/resource/User/jw.hackett@example.test", Uri.UnescapeDataString(new Uri(wire.Requests[1].Url).AbsolutePath));
    }

    [Fact]
    public async Task AnEmailERPNextDoesNotHaveMakesASystemUserFromThePersonsName()
    {
        var wire = Replay("erp_user_list_empty", "erp_user_created");
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(wire, links);

        await host.Get<LinkPerson>().RunAsync(PersonId, "erp", Cancel);

        Assert.Equal([new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true)], links.All);
        Assert.Equal(["GET", "POST"], wire.Requests.Select(request => request.Method));
        TestDesk.AssertJson(
            """{"email":"jw.hackett@example.test","first_name":"JW","last_name":"Hackett","user_type":"System User","send_welcome_email":0}""",
            wire.Requests[1].Body);
    }

    [Fact]
    public async Task AnUnlinkTurnsTheErpUserOffAndDeletesTheLinkedUser()
    {
        var wire = Replay("erp_user_disabled");
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true), Cancel);
        await using var host = Start(wire, links);

        await host.Get<LinkPerson>().UnlinkAsync(PersonId, "erp", Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("PUT", Token), (request.Method, request.Authorization));
        Assert.Equal("""{"enabled":0}""", request.Body);
        Assert.Empty(links.All);
    }

    // Frappe answers a PUT of enabled 0 on a user already off with the document again.
    [Fact]
    public async Task TurningAnErpUserOffTwiceIsNotAnError()
    {
        var wire = Replay("erp_user_disabled", "erp_user_disabled");
        await using var host = Start(wire, new InMemoryLinkedUserStore());
        var erp = host.Get<IEnumerable<ILinkedApp>>().Single(app => app.App == "erp");

        await erp.RemoveUserAsync("jw.hackett@example.test", Cancel);
        await erp.RemoveUserAsync("jw.hackett@example.test", Cancel);

        Assert.Equal(["PUT", "PUT"], wire.Requests.Select(request => request.Method));
    }

    [Fact]
    public async Task AnErpUserERPNextNoLongerHasCountsAsRemovedAndTheLinkedUserGoes()
    {
        var wire = new ReplayingHandler("erp_user_not_found", HttpStatusCode.NotFound) { Folder = "Launcher" };
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true), Cancel);
        await using var host = Start(wire, links);

        await host.Get<LinkPerson>().UnlinkAsync(PersonId, "erp", Cancel);

        Assert.Empty(links.All);
    }

    [Fact]
    public async Task AnUnlinkERPNextRefusesKeepsTheLinkedUser()
    {
        var wire = new ReplayingHandler(payload: null, HttpStatusCode.Forbidden) { Folder = "Launcher" };
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true), Cancel);
        await using var host = Start(wire, links);

        await Assert.ThrowsAnyAsync<HttpRequestException>(() => host.Get<LinkPerson>().UnlinkAsync(PersonId, "erp", Cancel));

        Assert.Single(links.All);
    }

    private static ReplayingHandler Replay(params string[] payloads) => new(payloads) { Folder = "Launcher" };

    private static TestDeskHost Start(HttpMessageHandler wire, InMemoryLinkedUserStore links)
        => TestDeskHost.Start(
            wire,
            hub =>
            {
                hub.AddErpNextApp();
                hub.Services.AddSingleton<ILinkedUserStore>(links);
                hub.Services.AddSingleton<IPersonDirectory>(new FakePersonDirectory(Jw));
            },
            settings: Settings());
}
