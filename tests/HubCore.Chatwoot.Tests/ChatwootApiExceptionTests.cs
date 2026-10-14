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
}
