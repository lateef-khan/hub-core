using HubCore.Handoffs.Bot;
using HubCore.Desk;
using HubCore.Tests.Desk;

using Microsoft.Extensions.DependencyInjection;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Handoffs.Bot;

/// <summary>
/// What the Visitor's own contact already holds. <c>visitor_contact</c> is a live Chatwoot's: contact 20 with a phone and
/// no email.
/// </summary>
public sealed class KnownContactToolTests
{
    [Fact]
    public async Task TheContactIsReadAsTheVisitorOfTheChat()
    {
        var wire = Replay("visitor_contact");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs());
        await host.Conversations.CreateAsync("cw_one", Cancel);
        await host.Conversations.SetCustomAsync("cw_one", new ChatwootIds(18, "probe-visitor-key-1").Write(custom: null), Cancel);

        var answer = await host.Get<KnownContactTool>().ReadAsync("cw_one", Cancel);

        Assert.Equal(new KnownContactAnswer("+13125550100", Email: null), answer);
        Assert.Equal("http://chatwoot.test/public/api/v1/inboxes/inbox-key/contacts/probe-visitor-key-1", Assert.Single(wire.Requests).Url);
    }

    [Fact]
    public async Task AChatThatIsNotADeskOneKnowsNothing()
    {
        var wire = Replay("visitor_contact");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs());
        await host.Conversations.CreateAsync("signed-in-thread", Cancel);

        var answer = await host.Get<KnownContactTool>().ReadAsync("signed-in-thread", Cancel);

        Assert.Equal(new KnownContactAnswer(Phone: null, Email: null), answer);
        Assert.Empty(wire.Requests);
    }
}
