using System.Buffers.Text;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

using HubCore.TestKit;

using Xunit;

using static HubCore.Frappe.Tests.TestFrappe;

namespace HubCore.Frappe.Tests;

public sealed class SignInClientTests
{
    private const string Path = "/api/method/hub_sign_in.sign_in";

    [Fact]
    public void TheSignInUrlGoesToTheFrappeMethodWithANoteThatCarriesTheClaims()
    {
        var clock = new TestTimeProvider(DateTimeOffset.FromUnixTimeSeconds(1_800_000_000));
        var client = Client(Wire(), clock: clock);

        var url = new Uri(client.SignIn.CreateUrl("jw.hackett@example.test", "erp"));

        Assert.Equal($"https://erp.example.test{Path}", url.GetLeftPart(UriPartial.Path));
        var note = Uri.UnescapeDataString(url.Query.TrimStart('?')["note=".Length..]);
        var parts = note.Split('.');

        Assert.Equal("""{"alg":"HS256","typ":"JWT"}""", Encoding.UTF8.GetString(Base64Url.DecodeFromChars(parts[0])));
        var claims = JsonDocument.Parse(Base64Url.DecodeFromChars(parts[1])).RootElement;
        Assert.Equal("jw.hackett@example.test", claims.GetProperty("sub").GetString());
        Assert.Equal("erp", claims.GetProperty("aud").GetString());
        Assert.Equal(1_800_000_060, claims.GetProperty("exp").GetInt64());
        Assert.Equal(32, claims.GetProperty("jti").GetString()!.Length);

        var expected = HMACSHA256.HashData(Encoding.UTF8.GetBytes(Secret), Encoding.ASCII.GetBytes($"{parts[0]}.{parts[1]}"));
        Assert.Equal(expected, Base64Url.DecodeFromChars(parts[2]));
    }

    [Fact]
    public void TheNotesAudienceIsTheAppTheLinkOpens()
    {
        var url = new Uri(Client(Wire()).SignIn.CreateUrl("jw.hackett@example.test", "crm"));

        var note = Uri.UnescapeDataString(url.Query.TrimStart('?')["note=".Length..]);
        var claims = JsonDocument.Parse(Base64Url.DecodeFromChars(note.Split('.')[1])).RootElement;
        Assert.Equal("crm", claims.GetProperty("aud").GetString());
    }

    [Fact]
    public void TwoNotesForOneUserDoNotShareAnId()
    {
        var client = Client(Wire());

        string Jti(string link)
        {
            var note = Uri.UnescapeDataString(new Uri(link).Query.TrimStart('?')["note=".Length..]);
            return JsonDocument.Parse(Base64Url.DecodeFromChars(note.Split('.')[1])).RootElement.GetProperty("jti").GetString()!;
        }

        Assert.NotEqual(Jti(client.SignIn.CreateUrl("a@example.test", "erp")), Jti(client.SignIn.CreateUrl("a@example.test", "erp")));
    }

    [Fact]
    public void ThePublicUrlStartsTheLinkWhenItIsSet()
    {
        var client = Client(Wire(), publicUrl: "https://erp.public.example.test");

        var url = new Uri(client.SignIn.CreateUrl("jw.hackett@example.test", "erp"));

        Assert.Equal($"https://erp.public.example.test{Path}", url.GetLeftPart(UriPartial.Path));
    }

    [Fact]
    public void AnEmptyPublicUrlFallsBackToTheBaseUrl()
    {
        var client = Client(Wire(), publicUrl: "");

        var url = new Uri(client.SignIn.CreateUrl("jw.hackett@example.test", "erp"));

        Assert.Equal($"https://erp.example.test{Path}", url.GetLeftPart(UriPartial.Path));
    }

    private static ReplayingHandler Wire() => new(payload: null) { Folder = "Frappe" };
}
