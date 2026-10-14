using System.Security.Claims;

namespace HubCore.Callers;

/// <summary>
/// The default <see cref="ICallerReader"/>. A Person is the first authenticated identity with a
/// <see cref="ClaimTypes.NameIdentifier"/> claim, with its <see cref="ClaimTypes.Email"/> and
/// <see cref="ClaimTypes.Name"/> claims; a Visitor is an identity marked by <see cref="VisitorIdentity"/>.
/// </summary>
public sealed class ClaimsCallerReader : ICallerReader
{
    /// <inheritdoc />
    public Caller? Read(ClaimsPrincipal principal)
    {
        ArgumentNullException.ThrowIfNull(principal);

        foreach (var identity in principal.Identities)
        {
            if (!identity.IsAuthenticated || ValueOf(identity, ClaimTypes.NameIdentifier) is not { } id)
            {
                continue;
            }

            return identity.AuthenticationType == VisitorIdentity.AuthenticationType
                ? new Caller(id, null, null, CallerKind.Visitor)
                : new Caller(id, ValueOf(identity, ClaimTypes.Email), ValueOf(identity, ClaimTypes.Name), CallerKind.Person);
        }

        return null;
    }

    private static string? ValueOf(ClaimsIdentity identity, string type)
        => identity.FindFirst(type)?.Value is { } value && !string.IsNullOrWhiteSpace(value) ? value : null;
}
