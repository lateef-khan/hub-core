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
/// The Desk make steps against real Chatwoot replies, a Linked app's make and removal, the CRM's against real CRM add-on
/// replies, and the resume and refusal cases, on the Launcher as a host wires it.
/// </summary>
public sealed class LinkPersonTests
{
    private const string PersonId = "person-1";

    [Fact]
    public async Task AFreshDeskCreateMakesTheUserJoinsAccountAndInboxAndEndsReady()
    {
        var wire = Replay(
            "platform_user_created",
            "agents",
            "account_user_created",
            "inbox_members",
            "inbox_members",
            "user_token",
            "profile_new_user",
            "notification_settings_default",
            "notification_settings_updated",
            "profile_new_user");
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(wire, links, new PersonCard(PersonId, "Lateef Khan", "lateef.khan@example.test"));

        var state = await host.Get<LinkPerson>().RunAsync(PersonId, HubApps.Desk, Cancel);

        Assert.Equal(LinkState.Ready, state);
        Assert.Equal([new LinkedUser(PersonId, HubApps.Desk, "4", Ready: true)], links.All);
        Assert.Equal(
            [
                ($"{Platform}/users", PlatformToken),
                ($"{Account}/agents", AdminToken),
                ($"{Platform}/accounts/2/account_users", PlatformToken),
                ($"{Account}/inbox_members", AdminToken),
                ($"{Account}/inbox_members", AdminToken),
                ($"{Platform}/users/4/token", PlatformToken),
                ("http://chatwoot.test/api/v1/profile", "user-4-token"),
                ($"{Account}/notification_settings", "user-4-token"),
                ($"{Account}/notification_settings", "user-4-token"),
                ("http://chatwoot.test/api/v1/profile", "user-4-token"),
            ],
            wire.Requests.Select(request => (request.Url, request.Token)));
    }

    // The alerts are worth having and not worth keeping a Person out of the Desk for.
    [Fact]
    public async Task ADeskThatRefusesTheAlertsStillEndsReady()
    {
        var wire = new ReplayingHandler(
            [
                ("platform_user_created", HttpStatusCode.OK),
                ("agents", HttpStatusCode.OK),
                ("account_user_created", HttpStatusCode.OK),
                ("inbox_members", HttpStatusCode.OK),
                ("inbox_members", HttpStatusCode.OK),
                (null, HttpStatusCode.Unauthorized),
            ])
        { Folder = "Launcher" };
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(wire, links, new PersonCard(PersonId, "Lateef Khan", "lateef.khan@example.test"));

        Assert.Equal(LinkState.Ready, await host.Get<LinkPerson>().RunAsync(PersonId, HubApps.Desk, Cancel));
        Assert.Equal([new LinkedUser(PersonId, HubApps.Desk, "4", Ready: true)], links.All);
    }

    // platform_user_adopted is the Desk's administrator, id 1, which agents lists as an administrator. Joining the
    // account again would make it an agent, so that call must not happen.
    [Fact]
    public async Task AnEmailAlreadyInTheDeskIsAdoptedAndKeepsItsAdministratorRole()
    {
        var wire = Replay("platform_user_adopted", "agents", "inbox_members");
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(wire, links, new PersonCard(PersonId, "Desk Admin", "desk-admin@example.test"));

        var state = await host.Get<LinkPerson>().RunAsync(PersonId, HubApps.Desk, Cancel);

        Assert.Equal(LinkState.Ready, state);
        Assert.Equal([new LinkedUser(PersonId, HubApps.Desk, "1", Ready: true)], links.All);
        Assert.Equal(
            [$"{Platform}/users", $"{Account}/agents", $"{Account}/inbox_members", $"{Account}/inbox_members"],
            DeskSetup(wire));
    }

    [Fact]
    public async Task AHalfDoneCreateResumesAtTheAccountWithoutASecondUser()
    {
        var wire = Replay("agents", "account_user_created", "inbox_members");
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, HubApps.Desk, "7", Ready: false), Cancel);
        await using var host = Start(wire, links, new PersonCard(PersonId, "Half Done", "half.done@example.test"));

        var state = await host.Get<LinkPerson>().RunAsync(PersonId, HubApps.Desk, Cancel);

        Assert.Equal(LinkState.Ready, state);
        Assert.Equal([new LinkedUser(PersonId, HubApps.Desk, "7", Ready: true)], links.All);
        Assert.Equal(
            [$"{Account}/agents", $"{Platform}/accounts/2/account_users", $"{Account}/inbox_members", $"{Account}/inbox_members"],
            DeskSetup(wire));
        TestDesk.AssertJson("""{"user_id":7,"role":"agent"}""", wire.Requests[1].Body);
        TestDesk.AssertJson("""{"inbox_id":1,"user_ids":[7]}""", wire.Requests[2].Body);
        TestDesk.AssertJson("""{"inbox_id":3,"user_ids":[7]}""", wire.Requests[3].Body);
    }

    [Fact]
    public async Task AReadyLinkIsLeftAlone()
    {
        var wire = Replay((string?)null);
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, HubApps.Desk, "7", Ready: true), Cancel);
        await using var host = Start(wire, links, new PersonCard(PersonId, "Already Ready", "ready@example.test"));

        var state = await host.Get<LinkPerson>().RunAsync(PersonId, HubApps.Desk, Cancel);

        Assert.Equal(LinkState.Ready, state);
        Assert.Empty(wire.Requests);
    }

    // When another Person holds the Desk user, the Person's own Linked user, if one appeared meanwhile, is resumed;
    // with none, the make fails.
    [Fact]
    public async Task ADeskUserAnotherPersonHoldsIsRefusedAndLeftUnlinked()
    {
        var wire = Replay("platform_user_created");
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser("person-2", HubApps.Desk, "4", Ready: true), Cancel);
        await using var host = Start(wire, links, new PersonCard(PersonId, "Lateef Khan", "lateef.khan@example.test"));

        await Assert.ThrowsAsync<InvalidOperationException>(() => host.Get<LinkPerson>().RunAsync(PersonId, HubApps.Desk, Cancel));

        Assert.Equal([new LinkedUser("person-2", HubApps.Desk, "4", Ready: true)], links.All);
    }

    [Fact]
    public async Task APersonTheDirectoryDoesNotKnowIsNotFoundAndNoUserIsMade()
    {
        var wire = Replay("platform_user_created");
        await using var host = Start(wire, new InMemoryLinkedUserStore());

        await Assert.ThrowsAsync<KeyNotFoundException>(() => host.Get<LinkPerson>().RunAsync(PersonId, HubApps.Desk, Cancel));

        Assert.Empty(wire.Requests);
    }

    [Fact]
    public async Task ALinkedAppMakeCreatesTheUserFromThePersonAndEndsReady()
    {
        var erp = new FakeLinkedApp("erp", "ERP") { NewUserId = "jw.hackett@example.test" };
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(Replay((string?)null), links, new PersonCard(PersonId, "JW Hackett", "jw.hackett@example.test"), erp);

        var state = await host.Get<LinkPerson>().RunAsync(PersonId, "erp", Cancel);

        Assert.Equal(LinkState.Ready, state);
        Assert.Equal(["create:JW Hackett:jw.hackett@example.test"], erp.Calls);
        Assert.Equal([new LinkedUser(PersonId, "erp", "jw.hackett@example.test", Ready: true)], links.All);
    }

    [Fact]
    public async Task AReadyLinkedAppLinkIsLeftAlone()
    {
        var erp = new FakeLinkedApp("erp", "ERP");
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "erp", "erp-7", Ready: true), Cancel);
        await using var host = Start(Replay((string?)null), links, linkedApp: erp);

        Assert.Equal(LinkState.Ready, await host.Get<LinkPerson>().RunAsync(PersonId, "erp", Cancel));

        Assert.Empty(erp.Calls);
    }

    [Fact]
    public async Task ALinkedAppUserAnotherPersonHoldsIsRefused()
    {
        var erp = new FakeLinkedApp("erp", "ERP") { NewUserId = "erp-7" };
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser("person-2", "erp", "erp-7", Ready: true), Cancel);
        await using var host = Start(Replay((string?)null), links, new PersonCard(PersonId, "Cher", "cher@example.test"), erp);

        await Assert.ThrowsAsync<InvalidOperationException>(() => host.Get<LinkPerson>().RunAsync(PersonId, "erp", Cancel));

        Assert.Equal([new LinkedUser("person-2", "erp", "erp-7", Ready: true)], links.All);
    }

    // "crm" names no app here: no Linked app was added under that id.
    [Fact]
    public async Task AnAppWithNoLinkedAppIsRefusedAndNothingIsMade()
    {
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(Replay((string?)null), links, new PersonCard(PersonId, "Cher", "cher@example.test"), new FakeLinkedApp("erp", "ERP"));

        await Assert.ThrowsAsync<ArgumentOutOfRangeException>(() => host.Get<LinkPerson>().RunAsync(PersonId, "crm", Cancel));
        await Assert.ThrowsAsync<ArgumentOutOfRangeException>(() => host.Get<LinkPerson>().UnlinkAsync(PersonId, "crm", Cancel));

        Assert.Empty(links.All);
    }

    [Fact]
    public async Task AnUnlinkTurnsTheUserOffAndDeletesTheLinkedUserAndASecondUnlinkDoesNothing()
    {
        var erp = new FakeLinkedApp("erp", "ERP");
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "erp", "erp-7", Ready: true), Cancel);
        await using var host = Start(Replay((string?)null), links, linkedApp: erp);

        await host.Get<LinkPerson>().UnlinkAsync(PersonId, "erp", Cancel);
        await host.Get<LinkPerson>().UnlinkAsync(PersonId, "erp", Cancel);

        Assert.Equal(["remove:erp-7"], erp.Calls);
        Assert.Empty(links.All);
    }

    [Fact]
    public async Task AnUnlinkTheAppRefusesKeepsTheLinkedUser()
    {
        var erp = new FakeLinkedApp("erp", "ERP") { RemoveFails = new HttpRequestException("refused", null, HttpStatusCode.BadGateway) };
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "erp", "erp-7", Ready: true), Cancel);
        await using var host = Start(Replay((string?)null), links, linkedApp: erp);

        await Assert.ThrowsAsync<HttpRequestException>(() => host.Get<LinkPerson>().UnlinkAsync(PersonId, "erp", Cancel));

        Assert.Equal([new LinkedUser(PersonId, "erp", "erp-7", Ready: true)], links.All);
    }

    [Fact]
    public async Task ACrmEmailTheCrmAlreadyHasIsAdoptedAndTheLinkIsReady()
    {
        var wire = new ReplayingHandler("crm_user_adopted", HttpStatusCode.Created) { Folder = "Launcher" };
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(wire, links, new PersonCard(PersonId, "CRM Admin", "admin@example.test"), twenty: true);

        var state = await host.Get<LinkPerson>().RunAsync(PersonId, "crm", Cancel);

        Assert.Equal(LinkState.Ready, state);
        Assert.Equal([new LinkedUser(PersonId, "crm", "8ed762b5-ddb7-4558-8958-1f05351931d0", Ready: true)], links.All);
        var request = Assert.Single(wire.Requests);
        Assert.Equal(("http://twenty.test/auth/hub/users", $"Bearer {HubSecret}"), (request.Url, request.Authorization));
        TestDesk.AssertJson("""{"email":"admin@example.test","firstName":"CRM","lastName":"Admin"}""", request.Body);
    }

    [Fact]
    public async Task AOneWordNameSplitsToFirstNameOnly()
    {
        var wire = new ReplayingHandler("crm_user_created", HttpStatusCode.Created) { Folder = "Launcher" };
        var links = new InMemoryLinkedUserStore();
        await using var host = Start(wire, links, new PersonCard(PersonId, "Cher", "cher@example.test"), twenty: true);

        await host.Get<LinkPerson>().RunAsync(PersonId, "crm", Cancel);

        Assert.Equal("b3b3aae7-1714-4fd6-9002-093eab25e3bd", Assert.Single(links.All).ExternalId);
        TestDesk.AssertJson("""{"email":"cher@example.test","firstName":"Cher","lastName":""}""", Assert.Single(wire.Requests).Body);
    }

    [Theory]
    [InlineData("JW Hackett", "JW", "Hackett")]
    [InlineData("Mary Ann Lee", "Mary", "Ann Lee")]
    [InlineData("Cher", "Cher", "")]
    public void AFullNameSplitsAtItsFirstSpace(string name, string firstName, string lastName)
        => Assert.Equal((firstName, lastName), FullName.Split(name));

    [Fact]
    public async Task ACrmUnlinkRemovesTheMemberThroughTheAddOn()
    {
        var wire = new ReplayingHandler(payload: null, HttpStatusCode.NoContent) { Folder = "Launcher" };
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, "crm", "b3b3aae7-1714-4fd6-9002-093eab25e3bd", Ready: true), Cancel);
        await using var host = Start(wire, links, twenty: true);

        await host.Get<LinkPerson>().UnlinkAsync(PersonId, "crm", Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(
            ("DELETE", "http://twenty.test/auth/hub/users/b3b3aae7-1714-4fd6-9002-093eab25e3bd", $"Bearer {HubSecret}"),
            (request.Method, request.Url, request.Authorization));
        Assert.Empty(links.All);
    }

    [Fact]
    public async Task ARejoinPutsTheDeskUserBackInTheAccountAndTheInbox()
    {
        var wire = Replay("agents", "account_user_created", "inbox_members");
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, HubApps.Desk, "7", Ready: false), Cancel);
        await using var host = Start(wire, links);

        Assert.True(await host.Get<LinkPerson>().RejoinDeskAsync(PersonId, Cancel));

        Assert.Equal([new LinkedUser(PersonId, HubApps.Desk, "7", Ready: true)], links.All);
        Assert.Equal(
            [$"{Account}/agents", $"{Platform}/accounts/2/account_users", $"{Account}/inbox_members", $"{Account}/inbox_members"],
            DeskSetup(wire));
    }

    [Fact]
    public async Task ARejoinWithNoDeskLinkMakesNoUser()
    {
        var wire = Replay("platform_user_created");
        await using var host = Start(wire, new InMemoryLinkedUserStore(), new PersonCard(PersonId, "Lateef Khan", "lateef.khan@example.test"));

        Assert.False(await host.Get<LinkPerson>().RejoinDeskAsync(PersonId, Cancel));

        Assert.Empty(wire.Requests);
    }

    // A ban that removes the Desk link while the rejoin's Desk calls run wins: the link stays removed.
    [Fact]
    public async Task ARejoinLeavesALinkRemovedMeanwhileRemoved()
    {
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser(PersonId, HubApps.Desk, "7", Ready: false), Cancel);
        var wire = new RemovesTheLinkOnTheInboxJoin(Replay("agents", "account_user_created", "inbox_members"), links);
        await using var host = Start(wire, links);

        Assert.False(await host.Get<LinkPerson>().RejoinDeskAsync(PersonId, Cancel));

        Assert.Empty(links.All);
    }

    /// <summary>The calls that make a Desk user a member, in order, without the alerts, which have tests of their own.</summary>
    private static IEnumerable<string> DeskSetup(ReplayingHandler wire)
        => wire.Requests
            .Select(request => request.Url)
            .Where(url => !url.EndsWith("/token", StringComparison.Ordinal)
                && !url.EndsWith("/profile", StringComparison.Ordinal)
                && !url.EndsWith("/notification_settings", StringComparison.Ordinal));

    private static TestDeskHost Start(
        HttpMessageHandler wire, InMemoryLinkedUserStore links, PersonCard? person = null, FakeLinkedApp? linkedApp = null, bool twenty = false)
        => TestDeskHost.Start(
            wire,
            hub =>
            {
                hub.AddLauncher();

                if (linkedApp is not null)
                {
                    hub.Services.AddSingleton<ILinkedApp>(linkedApp);
                }

                if (twenty)
                {
                    hub.AddTwentyApp();
                }

                hub.Services.AddSingleton<ILinkedUserStore>(links);
                hub.Services.AddSingleton<IPersonDirectory>(person is null ? new FakePersonDirectory() : new FakePersonDirectory(person));
            },
            settings: Settings());

    private sealed class RemovesTheLinkOnTheInboxJoin(HttpMessageHandler inner, InMemoryLinkedUserStore links) : DelegatingHandler(inner)
    {
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            var response = await base.SendAsync(request, cancellationToken);

            if (request.RequestUri!.AbsolutePath.EndsWith("/inbox_members", StringComparison.Ordinal))
            {
                await links.DeleteAsync(PersonId, HubApps.Desk, cancellationToken);
            }

            return response;
        }
    }
}
