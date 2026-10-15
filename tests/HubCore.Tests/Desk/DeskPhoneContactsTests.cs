using System.Net;

using HubCore.Desk;
using HubCore.TestKit;

using Microsoft.Extensions.Options;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Desk;

/// <summary>
/// The phone-contact calls at the wire. The replies are the ones local Chatwoot sent, with the contact as 7, its source
/// id as <c>5f0c6c2e-…0007</c>, and the conversation as 31.
/// </summary>
public sealed class DeskPhoneContactsTests
{
    private const string SourceId = "5f0c6c2e-0000-4000-8000-000000000007";

    [Fact]
    public async Task AContactIsFoundByItsExactNumberWithItsInboxKey()
    {
        var wire = Replay("phone_contacts_found");

        Assert.Equal(new DeskPhoneContact(7, SourceId), await Contacts(wire).FindAsync("+12015550100", Cancel));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(($"{Account}/contacts/search?q=%2B12015550100&page=1", ServiceToken), (request.Url, request.Token));
    }

    [Fact]
    public async Task AContactWithNoPlaceInTheInboxHasNoKey()
        => Assert.Equal(new DeskPhoneContact(7, null), await Contacts(Replay("phone_contacts_found_no_inbox")).FindAsync("+12015550100", Cancel));

    [Fact]
    public async Task AKeyInAnotherInboxIsNoKey()
        => Assert.Equal(new DeskPhoneContact(7, null), await Contacts(Replay("phone_contacts_found"), inboxId: 2).FindAsync("+12015550100", Cancel));

    [Fact]
    public async Task NoContactHasTheNumber()
        => Assert.Null(await Contacts(Replay("contacts_none")).FindAsync("+12015550100", Cancel));

    [Fact]
    public async Task APartOfANumberIsNotAContact()
        => Assert.Null(await Contacts(Replay("contacts_found")).FindAsync("+1201555012", Cancel));

    [Fact]
    public async Task AContactIsCreatedInTheInboxAsTheServiceUser()
    {
        var wire = Replay("phone_contact_created");

        Assert.Equal(new DeskPhoneContact(7, SourceId), await Contacts(wire).CreateAsync("+1 201-555-0100", "+12015550100", Cancel));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/contacts", ServiceToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"name":"+1 201-555-0100","phone_number":"+12015550100","inbox_id":1}""", request.Body);
    }

    [Fact]
    public async Task ANumberTakenAMomentAgoGivesTheContactThatHasIt()
    {
        var wire = new ReplayingHandler([("contact_phone_taken", HttpStatusCode.UnprocessableEntity), ("phone_contacts_found", HttpStatusCode.OK)]) { Folder = "Desk" };

        Assert.Equal(new DeskPhoneContact(7, SourceId), await Contacts(wire).CreateAsync("+1 201-555-0100", "+12015550100", Cancel));

        Assert.Equal(["POST", "GET"], wire.Requests.Select(r => r.Method));
        Assert.Equal($"{Account}/contacts/search?q=%2B12015550100&page=1", wire.Requests[1].Url);
    }

    [Fact]
    public async Task ARefusalWithNoContactBehindItIsThrownWithChatwootsWords()
    {
        var wire = new ReplayingHandler([("contact_phone_taken", HttpStatusCode.UnprocessableEntity), ("contacts_none", HttpStatusCode.OK)]) { Folder = "Desk" };

        var thrown = await Assert.ThrowsAsync<HubCore.Chatwoot.ChatwootApiException>(
            () => Contacts(wire).CreateAsync("+1 201-555-0100", "+12015550100", Cancel));

        Assert.Equal(HttpStatusCode.UnprocessableEntity, thrown.StatusCode);
        Assert.Contains("Phone number has already been taken", thrown.ResponseBody, StringComparison.Ordinal);
    }

    [Fact]
    public async Task AContactIsAddedToTheInbox()
    {
        var wire = Replay("phone_contact_inbox_created");

        Assert.Equal(SourceId, await Contacts(wire).AddToInboxAsync(7, Cancel));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/contacts/7/contact_inboxes", ServiceToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"inbox_id":1}""", request.Body);
    }

    [Fact]
    public async Task TheContactsConversationInTheInboxIsFound()
    {
        var wire = Replay("phone_contact_conversations");

        Assert.Equal(31, await Contacts(wire).FindInboxConversationAsync(7, Cancel));
        Assert.Equal($"{Account}/contacts/7/conversations", Assert.Single(wire.Requests).Url);
    }

    [Fact]
    public async Task AContactWithNoConversationHasNone()
        => Assert.Null(await Contacts(Replay("phone_contact_conversations_none")).FindInboxConversationAsync(7, Cancel));

    [Fact]
    public async Task AConversationIsCreatedInTheInboxAsTheServiceUser()
    {
        var wire = Replay("phone_conversation_created");

        Assert.Equal(31, await Contacts(wire).CreateConversationAsync(7, SourceId, Cancel));

        var create = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations", ServiceToken), (create.Method, create.Url, create.Token));
        AssertJson($$"""{"source_id":"{{SourceId}}","inbox_id":1,"contact_id":7}""", create.Body);
    }

    private static DeskPhoneContacts Contacts(HttpMessageHandler wire, int inboxId = 1)
        => new(Client(wire, ServiceToken), Options.Create(new DeskOptions { InboxIdentifier = Inbox, InboxId = 99, PhoneInboxId = inboxId }));
}
