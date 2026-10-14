using HubCore.TestKit;

using Xunit;

using static HubCore.Chatwoot.Tests.TestChatwoot;

namespace HubCore.Chatwoot.Tests;

/// <summary>Contacts at the wire. The replies are the ones a live Chatwoot sent, kept in <c>Payloads</c>.</summary>
public sealed class ContactsClientTests
{
    private const string SourceId = "5f0c6c2e-0000-4000-8000-000000000007";

    [Fact]
    public async Task SearchSendsTheQueryAndPageAndReadsThePage()
    {
        var wire = new ReplayingHandler("phone_contacts_found") { Folder = "Chatwoot" };

        var found = await Client(wire).Contacts.SearchAsync("+12015550100", cancellationToken: Cancel);

        Assert.Equal((1, 1, false), (found.Meta!.Count, found.Meta.CurrentPage, found.Meta.HasMore));
        var contact = Assert.Single(found.Payload);
        Assert.Equal((7, "+12015550100"), (contact.Id, contact.PhoneNumber));
        var inbox = Assert.Single(contact.ContactInboxes);
        Assert.Equal((SourceId, 1), (inbox.SourceId, inbox.Inbox!.Id));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Account}/contacts/search?q=%2B12015550100&page=1", ApiToken), (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task GetReadsTheContactOutOfItsPayload()
    {
        var wire = new ReplayingHandler("contact_shown") { Folder = "Chatwoot" };

        var contact = await Client(wire).Contacts.GetAsync(3, Cancel);

        Assert.Equal((3, "+1 201-555-0188"), (contact.Id, contact.Name));
        Assert.Equal("8b1e2427-90df-4095-a2bb-4eda33160deb", Assert.Single(contact.ContactInboxes).SourceId);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Account}/contacts/3", ApiToken), (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task CreateSendsOnlyTheFieldsGivenAndReadsTheContactAndItsInbox()
    {
        var wire = new ReplayingHandler("phone_contact_created") { Folder = "Chatwoot" };

        var created = await Client(wire).Contacts.CreateAsync(
            new() { Name = "+1 201-555-0100", PhoneNumber = "+12015550100", InboxId = 1 }, Cancel);

        Assert.Equal(7, created.Contact!.Id);
        Assert.Equal(SourceId, created.ContactInbox!.SourceId);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/contacts", ApiToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"name":"+1 201-555-0100","phone_number":"+12015550100","inbox_id":1}""", request.Body);
    }

    [Fact]
    public async Task UpdatePatchesTheContactAndReadsItBack()
    {
        var wire = new ReplayingHandler("contact_updated") { Folder = "Chatwoot" };

        var contact = await Client(wire).Contacts.UpdateAsync(20, new() { CustomAttributes = new() { ["probe_serial"] = "SN123" } }, Cancel);

        Assert.Equal((20, "+13125550100"), (contact.Id, contact.PhoneNumber));
        Assert.Equal("SN123", (string?)contact.CustomAttributes!["probe_serial"]);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("PATCH", $"{Account}/contacts/20", ApiToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"custom_attributes":{"probe_serial":"SN123"}}""", request.Body);
    }

    [Fact]
    public async Task ListConversationsReadsEachConversationWithItsTeam()
    {
        var wire = new ReplayingHandler("contact_conversations") { Folder = "Chatwoot" };

        var conversations = await Client(wire).Contacts.ListConversationsAsync(1, Cancel);

        var conversation = Assert.Single(conversations);
        Assert.Equal((1, 1, Models.ConversationStatus.Open), (conversation.Id, conversation.InboxId, conversation.Status));
        Assert.Equal(DateTimeOffset.FromUnixTimeSeconds(1790365946), conversation.LastActivityAt);
        Assert.Equal((1, "service", "probe"), (conversation.Meta!.Team!.Id, conversation.Meta.Team.Name, conversation.Meta.Team.Description));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Account}/contacts/1/conversations", ApiToken), (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task CreateContactInboxSendsTheInboxAndReadsTheKey()
    {
        var wire = new ReplayingHandler("phone_contact_inbox_created") { Folder = "Chatwoot" };

        var contactInbox = await Client(wire).Contacts.CreateContactInboxAsync(7, new() { InboxId = 1 }, Cancel);

        Assert.Equal((SourceId, 1), (contactInbox.SourceId, contactInbox.Inbox!.Id));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/contacts/7/contact_inboxes", ApiToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"inbox_id":1}""", request.Body);
    }
}
