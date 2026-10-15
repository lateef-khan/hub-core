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
/// The Frappe Linked apps through <see cref="LinkPerson"/>. The replies are ones a live ERPNext v16 sent to an API user
/// that may read, create and change users, with emails and ids replaced.
/// </summary>
public sealed class FrappeAppTests
{
    private const string PersonId = "person-1";
    private const string Users = "http://erp.test/api/resource/User";
    private const string Token = "token key-1:secret-1";
    private static readonly PersonCard Jw = new(PersonId, "JW Hackett", "jw.hackett@example.test");

    // The adopted user has the Sales User role (frappe_user_enabled lists it). Any write to it could change roles, so the
    // only call allowed is the lookup.
    [Fact]
    public async Task AnErpUserWithThePersonsEmailIsAdoptedWithItsRolesAndNoWrite()
    {
        var wire = Replay("frappe_user_list_one");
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
        var wire = Replay("frappe_user_list_disabled", "frappe_user_enabled");
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(wire, links);

        await host.Get<LinkPerson>().RunAsync(PersonId, "erp", Cancel);

        Assert.Equal([new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true)], links.All);
        Assert.Equal(["GET", "PUT"], wire.Requests.Select(request => request.Method));
        Assert.Equal("""{"enabled":1}""", wire.Requests[1].Body);
        Assert.Equal("/api/resource/User/jw.hackett@example.test", Uri.UnescapeDataString(new Uri(wire.Requests[1].Url).AbsolutePath));
    }

    [Fact]
    public async Task AnEmailERPNextDoesNotHaveMakesAUserWithNoRolesFromThePersonsName()
    {
        var wire = Replay("frappe_user_list_empty", "frappe_user_created");
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(wire, links);

        await host.Get<LinkPerson>().RunAsync(PersonId, "erp", Cancel);

        Assert.Equal([new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true)], links.All);
        Assert.Equal(["GET", "POST"], wire.Requests.Select(request => request.Method));
        TestDesk.AssertJson(
            """{"email":"jw.hackett@example.test","first_name":"JW","last_name":"Hackett","send_welcome_email":0}""",
            wire.Requests[1].Body);
    }

    [Fact]
    public async Task TheConfiguredNewUserRolesGoOnTheMadeUser()
    {
        var wire = Replay("frappe_user_list_empty", "frappe_user_created_with_roles");
        await using var host = Start(wire, new InMemoryLinkedUserStore(), new() { ["Frappe:NewUserRoles:0"] = "Sales User", ["Frappe:NewUserRoles:1"] = "Stock User" });

        await host.Get<LinkPerson>().RunAsync(PersonId, "erp", Cancel);

        TestDesk.AssertJson(
            """{"email":"jw.hackett@example.test","first_name":"JW","last_name":"Hackett","send_welcome_email":0,"roles":[{"role":"Sales User"},{"role":"Stock User"}]}""",
            wire.Requests[1].Body);
    }

    // Frappe lowercases the email to make the user's id; the Linked user takes the id Frappe answers with.
    [Fact]
    public async Task AMixedCaseEmailLinksToTheLowercaseIdFrappeMade()
    {
        var wire = Replay("frappe_user_list_empty", "frappe_user_created");
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(wire, links, person: new PersonCard(PersonId, "JW Hackett", "JW.Hackett@Example.test"));

        await host.Get<LinkPerson>().RunAsync(PersonId, "erp", Cancel);

        Assert.Equal([new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true)], links.All);
        TestDesk.AssertJson(
            """{"email":"JW.Hackett@Example.test","first_name":"JW","last_name":"Hackett","send_welcome_email":0}""",
            wire.Requests[1].Body);
    }

    [Fact]
    public async Task AnUnlinkTurnsTheErpUserOffAndDeletesTheLinkedUser()
    {
        var wire = Replay("frappe_user_disabled");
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
        var wire = Replay("frappe_user_disabled", "frappe_user_disabled");
        await using var host = Start(wire, new InMemoryLinkedUserStore());
        var erp = host.Get<IEnumerable<ILinkedApp>>().Single(app => app.App == "erp");

        await erp.RemoveUserAsync("jw.hackett@example.test", Cancel);
        await erp.RemoveUserAsync("jw.hackett@example.test", Cancel);

        Assert.Equal(["PUT", "PUT"], wire.Requests.Select(request => request.Method));
    }

    [Fact]
    public async Task AnErpUserERPNextNoLongerHasCountsAsRemovedAndTheLinkedUserGoes()
    {
        var wire = new ReplayingHandler("frappe_user_not_found", HttpStatusCode.NotFound) { Folder = "Launcher" };
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true), Cancel);
        await using var host = Start(wire, links);

        await host.Get<LinkPerson>().UnlinkAsync(PersonId, "erp", Cancel);

        Assert.Empty(links.All);
    }

    // A 404 from a proxy or a wrong route says nothing about the user, so the ERP user may still be on.
    [Fact]
    public async Task ANotFoundThatIsNotFrappesIsAnErrorAndKeepsTheLinkedUser()
    {
        var wire = new ReplayingHandler(payload: null, HttpStatusCode.NotFound) { Folder = "Launcher" };
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true), Cancel);
        await using var host = Start(wire, links);

        await Assert.ThrowsAnyAsync<HttpRequestException>(() => host.Get<LinkPerson>().UnlinkAsync(PersonId, "erp", Cancel));

        Assert.Single(links.All);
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

    // Review Focus 4: the CRM adopts the Frappe user the ERP made; the only call is the lookup.
    [Fact]
    public async Task APersonWithTheErpGivenTheCrmGetsNoSecondFrappeUserAndTheSameId()
    {
        var wire = Replay("frappe_user_list_one");
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true), Cancel);
        await using var host = Start(wire, links, crm: true);

        await host.Get<LinkPerson>().RunAsync(PersonId, "crm", Cancel);

        Assert.Equal(
            [new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true), new LinkedUser(PersonId, "crm", "jw.hackett@example.test", Ready: true)],
            links.All);
        Assert.Equal(["GET"], wire.Requests.Select(request => request.Method));
    }

    // Review Focus 1: the Frappe user still stands behind the ERP, so it stays on.
    [Fact]
    public async Task APersonWithTheErpAndTheCrmWhoLosesTheCrmKeepsTheFrappeUserOn()
    {
        var wire = Replay();
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true), Cancel);
        await links.SaveAsync(new LinkedUser(PersonId, "crm", "jw.hackett@example.test", Ready: true), Cancel);
        await using var host = Start(wire, links, crm: true);

        await host.Get<LinkPerson>().UnlinkAsync(PersonId, "crm", Cancel);

        Assert.Empty(wire.Requests);
        Assert.Equal([new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true)], links.All);
    }

    // Review Focus 2.
    [Fact]
    public async Task APersonWhoLosesTheLastFrappeAppHasTheFrappeUserTurnedOff()
    {
        var wire = Replay("frappe_user_disabled");
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true), Cancel);
        await links.SaveAsync(new LinkedUser(PersonId, "crm", "jw.hackett@example.test", Ready: true), Cancel);
        await using var host = Start(wire, links, crm: true);

        await host.Get<LinkPerson>().UnlinkAsync(PersonId, "crm", Cancel);
        await host.Get<LinkPerson>().UnlinkAsync(PersonId, "erp", Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("PUT", """{"enabled":0}"""), (request.Method, request.Body));
        Assert.Equal("/api/resource/User/jw.hackett@example.test", Uri.UnescapeDataString(new Uri(request.Url).AbsolutePath));
        Assert.Empty(links.All);
    }

    // Two links in the group to two Frappe users (the email changed between the grants) share nothing: each user is
    // turned off as its link goes.
    [Fact]
    public async Task TwoFrappeAppsLinkedToTwoUsersTurnEachUserOffAsItsLinkGoes()
    {
        var wire = Replay("frappe_user_disabled", "frappe_user_disabled");
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "erp", "b@example.test", Ready: true), Cancel);
        await links.SaveAsync(new LinkedUser(PersonId, "crm", "a@example.test", Ready: true), Cancel);
        await using var host = Start(wire, links, crm: true);

        await host.Get<LinkPerson>().UnlinkAsync(PersonId, "erp", Cancel);

        var first = Assert.Single(wire.Requests);
        Assert.Equal(("PUT", """{"enabled":0}"""), (first.Method, first.Body));
        Assert.Equal("/api/resource/User/b@example.test", Uri.UnescapeDataString(new Uri(first.Url).AbsolutePath));
        Assert.Equal([new LinkedUser(PersonId, "crm", "a@example.test", Ready: true)], links.All);

        await host.Get<LinkPerson>().UnlinkAsync(PersonId, "crm", Cancel);

        Assert.Equal(2, wire.Requests.Count);
        Assert.Equal("/api/resource/User/a@example.test", Uri.UnescapeDataString(new Uri(wire.Requests[1].Url).AbsolutePath));
        Assert.Empty(links.All);
    }

    private static ReplayingHandler Replay(params string[] payloads) => new(payloads) { Folder = "Launcher" };

    private static TestDeskHost Start(
        HttpMessageHandler wire,
        InMemoryLinkedUserStore links,
        Dictionary<string, string?>? more = null,
        PersonCard? person = null,
        bool crm = false)
        => TestDeskHost.Start(
            wire,
            hub =>
            {
                hub.AddFrappeApp("erp", "ERP", "/desk");

                if (crm)
                {
                    hub.AddFrappeApp("crm", "CRM", "/crm");
                }

                hub.Services.AddSingleton<ILinkedUserStore>(links);
                hub.Services.AddSingleton<IPersonDirectory>(new FakePersonDirectory(person ?? Jw));
            },
            settings: Settings(more));
}
