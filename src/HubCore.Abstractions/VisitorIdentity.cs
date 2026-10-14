using System.Security.Claims;

namespace HubCore;

/// <summary>
/// How a Visitor's principal is marked: an identity of <see cref="AuthenticationType"/> whose
/// <see cref="ClaimTypes.NameIdentifier"/> claim holds the Visitor's key.
/// </summary>
public static class VisitorIdentity
{
    /// <summary>The authentication type of a Visitor's identity.</summary>
    public const string AuthenticationType = "HubCore.Visitor";

    /// <summary>Builds the principal of one Visitor.</summary>
    /// <param name="visitorKey">The Visitor's key.</param>
    /// <returns>A principal with one authenticated Visitor identity.</returns>
    public static ClaimsPrincipal Create(string visitorKey)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(visitorKey);

        return new ClaimsPrincipal(new ClaimsIdentity([new Claim(ClaimTypes.NameIdentifier, visitorKey)], AuthenticationType));
    }
}
