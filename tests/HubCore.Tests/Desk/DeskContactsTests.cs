using System.Net;

using HubCore.Desk;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Desk;

public sealed class DeskContactsTests
{
    [Fact]
    public async Task AnEmailIsSavedThroughTheStaffApiAsTheServiceUser()
    {
        var wire = Replay("contact_updated");

        var update = await new DeskContacts(Client(wire, ServiceToken)).UpdateEmailAsync(20, "dana@example.com", Cancel);

        Assert.True(update.WasSaved);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("PATCH", $"{Account}/contacts/20", ServiceToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"email":"dana@example.com"}""", request.Body);
    }

    // contact_phone_taken is a real 422: the reason is read from its message whichever field was refused.
    [Fact]
    public async Task AValueAnotherContactHasIsRefusedWithChatwootsReason()
    {
        var wire = ReplayWithStatus("contact_phone_taken", HttpStatusCode.UnprocessableEntity);

        var update = await new DeskContacts(Client(wire, ServiceToken)).UpdateEmailAsync(21, "dana@example.com", Cancel);

        Assert.False(update.WasSaved);
        Assert.Equal("Phone number has already been taken", update.Refusal);
    }

    [Fact]
    public async Task AnyOtherFailureIsNotARefusal()
    {
        var wire = ReplayWithStatus(payload: null, HttpStatusCode.InternalServerError);

        await Assert.ThrowsAsync<HubCore.Chatwoot.ChatwootApiException>(
            () => new DeskContacts(Client(wire, ServiceToken)).UpdateEmailAsync(21, "dana@example.com", Cancel));
    }

    [Fact]
    public async Task CustomFieldsAreSetThroughTheStaffApi()
    {
        var wire = Replay("contact_updated");

        var update = await new DeskContacts(Client(wire, ServiceToken))
            .UpdateAttributesAsync(20, new Dictionary<string, string> { ["probe_serial"] = "SN123" }, Cancel);

        Assert.True(update.WasSaved);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(($"{Account}/contacts/20", ServiceToken), (request.Url, request.Token));
        AssertJson("""{"custom_attributes":{"probe_serial":"SN123"}}""", request.Body);
    }
}
