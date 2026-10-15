using System.Buffers.Text;
using System.Text.Json;

using HubCore.TestKit;

using Xunit;

using static HubCore.Twenty.SignIn.Tests.TestTwenty;

namespace HubCore.Twenty.SignIn.Tests;

public sealed class SignInClientTests
{
    [Fact]
    public void TheSignInUrlGoesToTheAddOnWithANoteThatNamesTheUser()
    {
        var clock = new TestTimeProvider(DateTimeOffset.FromUnixTimeSeconds(1_800_000_000));
        var client = Client(new ReplayingHandler(payload: null) { Folder = "Twenty" }, clock: clock);

        var url = new Uri(client.SignIn.CreateUrl("3b7c1d52"));

        Assert.Equal(Auth, url.GetLeftPart(UriPartial.Path));
        var note = url.Query.TrimStart('?')["note=".Length..];
        var claims = JsonDocument.Parse(Base64Url.DecodeFromChars(note.Split('.')[1])).RootElement;
        Assert.Equal("3b7c1d52", claims.GetProperty("sub").GetString());
        Assert.Equal(1_800_000_060, claims.GetProperty("exp").GetInt64());
    }

    [Fact]
    public void ThePublicUrlStartsTheLinkWhenItIsSet()
    {
        var client = Client(new ReplayingHandler(payload: null) { Folder = "Twenty" }, publicUrl: "https://crm.public.example.test");

        var url = new Uri(client.SignIn.CreateUrl("3b7c1d52"));

        Assert.Equal("https://crm.public.example.test/auth/hub", url.GetLeftPart(UriPartial.Path));
    }

    [Fact]
    public void AnEmptyPublicUrlFallsBackToTheBaseUrl()
    {
        var client = Client(new ReplayingHandler(payload: null) { Folder = "Twenty" }, publicUrl: "");

        var url = new Uri(client.SignIn.CreateUrl("3b7c1d52"));

        Assert.Equal(Auth, url.GetLeftPart(UriPartial.Path));
    }
}
