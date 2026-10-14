using HubCore.Callers;
using HubCore.PublicChat;

using Microsoft.AspNetCore.Http;

using Xunit;

namespace HubCore.Tests.PublicChat;

/// <summary>The key the widget keeps in the browser becomes a Visitor, whatever header an older widget sent it in.</summary>
public sealed class VisitorPrincipalTests
{
    private const string OldHeader = "X-Old-Visitor";

    [Fact]
    public void ARequestOnTheNamedHeaderIsTheSameVisitorAsBefore()
    {
        var options = new PublicChatOptions { VisitorHeader = OldHeader };

        var visitor = VisitorPrincipal.Read(RequestWith(OldHeader, "probe-visitor-key-1"), options);

        Assert.Equal(
            new Caller("probe-visitor-key-1", Email: null, Name: null, CallerKind.Visitor),
            new ClaimsCallerReader().Read(visitor!));
    }

    [Theory]
    [InlineData("")]
    [InlineData("has space")]
    [InlineData("visitor:abc")]
    public void AKeyThatIsNotWellFormedIsNobody(string key)
        => Assert.Null(VisitorPrincipal.Read(RequestWith(new PublicChatOptions().VisitorHeader, key), new PublicChatOptions()));

    [Fact]
    public void AKeyOfTheLongestLengthIsAcceptedAndOneLongerIsNot()
    {
        Assert.True(VisitorPrincipal.IsWellFormed(new string('a', VisitorPrincipal.MaxLength)));
        Assert.False(VisitorPrincipal.IsWellFormed(new string('a', VisitorPrincipal.MaxLength + 1)));
    }

    private static HttpRequest RequestWith(string header, string key)
    {
        var context = new DefaultHttpContext();
        context.Request.Headers[header] = key;
        return context.Request;
    }
}
