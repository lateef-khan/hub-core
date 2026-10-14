using System.Net;

using HubCore.TestKit;

using Xunit;

using static HubCore.Chatwoot.Tests.TestChatwoot;

namespace HubCore.Chatwoot.Tests;

/// <summary>A refused call, at the wire. The refusal is the one a live Chatwoot sent.</summary>
public sealed class ChatwootApiExceptionTests
{
    [Fact]
    public async Task ARefusalThrowsWithTheStatusAndWhatChatwootSaid()
    {
        var wire = new ReplayingHandler("contact_phone_taken", HttpStatusCode.UnprocessableEntity) { Folder = "Chatwoot" };

        var thrown = await Assert.ThrowsAsync<ChatwootApiException>(
            () => Client(wire).Contacts.UpdateAsync(21, new() { PhoneNumber = "+13125550100" }, Cancel));

        Assert.Equal(HttpStatusCode.UnprocessableEntity, thrown.StatusCode);
        Assert.Contains("Phone number has already been taken", thrown.ResponseBody);
    }

    [Fact]
    public async Task ASuccessThatIsNotJsonThrowsWithTheStatusTheBodyAndTheJsonError()
    {
        // A sign-in or error page in front of Chatwoot answers 200 with a page.
        var wire = new ReplayingHandler("not_json") { Folder = "Chatwoot" };

        var thrown = await Assert.ThrowsAsync<ChatwootApiException>(() => Client(wire).Contacts.GetAsync(3, Cancel));

        Assert.Equal(HttpStatusCode.OK, thrown.StatusCode);
        Assert.Contains("502 Bad Gateway", thrown.ResponseBody);
        Assert.IsAssignableFrom<System.Text.Json.JsonException>(thrown.InnerException);
    }

    [Fact]
    public async Task ASuccessWithoutThePayloadItNeedsThrowsWithTheStatus()
    {
        // The sign-in link is valid JSON, but it is not a contact's {"payload": ...}.
        var wire = new ReplayingHandler("sso_link") { Folder = "Chatwoot" };

        var thrown = await Assert.ThrowsAsync<ChatwootApiException>(() => Client(wire).Contacts.GetAsync(3, Cancel));

        Assert.Equal(HttpStatusCode.OK, thrown.StatusCode);
        Assert.IsAssignableFrom<System.Text.Json.JsonException>(thrown.InnerException);
    }
}
