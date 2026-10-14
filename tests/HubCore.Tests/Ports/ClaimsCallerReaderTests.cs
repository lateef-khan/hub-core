using System.Security.Claims;

using HubCore.Callers;
using HubCore.TestKit.Fakes;

using Xunit;

namespace HubCore.Tests.Ports;

/// <summary>Which Caller a principal is.</summary>
public sealed class ClaimsCallerReaderTests
{
    private readonly ClaimsCallerReader _reader = new();

    [Fact]
    public void IsTheTokenSubject()
    {
        var caller = _reader.Read(FakeAuth.WithClaims(new Claim(ClaimTypes.NameIdentifier, "user_123")));

        Assert.Equal(new Caller("user_123", null, null, CallerKind.Person), caller);
    }

    [Fact]
    public void CarriesTheEmailAndNameBesideTheSubject()
    {
        var caller = _reader.Read(FakeAuth.Person("user_123", "someone@example.com", "JW Hackett"));

        Assert.Equal(new Caller("user_123", "someone@example.com", "JW Hackett", CallerKind.Person), caller);
    }

    [Fact]
    public void IsAbsentWhenTheTokenNamesNoSubject()
    {
        Assert.Null(_reader.Read(FakeAuth.WithClaims(new Claim(ClaimTypes.Email, "someone@example.com"))));
    }

    [Fact]
    public void IsAbsentForAnAnonymousCaller()
    {
        Assert.Null(_reader.Read(new ClaimsPrincipal(new ClaimsIdentity())));
    }

    [Fact]
    public void IsAVisitorForTheVisitorPrincipal()
    {
        Assert.Equal(new Caller("abc-123", null, null, CallerKind.Visitor), _reader.Read(FakeAuth.Visitor("abc-123")));
    }
}
