using System.Buffers;
using System.Security.Claims;

namespace HubCore.PublicChat;

/// <summary>
/// Turns the random key the widget keeps in the browser into a Visitor's principal. The key is the Visitor's contact
/// key in the Desk inbox, so it is kept as the widget sent it.
/// </summary>
internal static class VisitorPrincipal
{
    /// <summary>The longest key accepted.</summary>
    public const int MaxLength = 128;

    private static readonly SearchValues<char> Allowed =
        SearchValues.Create("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-");

    /// <summary>
    /// Whether a key the browser sent is one this host will file conversations under: not empty, at most
    /// <see cref="MaxLength"/> characters, and nothing but letters, digits, <c>_</c>, and <c>-</c>.
    /// </summary>
    /// <param name="visitorKey">What the widget sent.</param>
    /// <returns><see langword="true"/> when the key may be used.</returns>
    public static bool IsWellFormed(string? visitorKey)
        => visitorKey is { Length: > 0 and <= MaxLength }
            && !visitorKey.AsSpan().ContainsAnyExcept(Allowed);

    /// <summary>Reads the Visitor's key off a request.</summary>
    /// <param name="request">The request.</param>
    /// <param name="options">Names the header.</param>
    /// <returns>The key, or <see langword="null"/> when the header is missing or its key is not well formed.</returns>
    public static string? KeyOf(HttpRequest request, PublicChatOptions options)
    {
        var key = request.Headers[options.VisitorHeader].ToString();

        return IsWellFormed(key) ? key : null;
    }

    /// <summary>Reads the Visitor off a request.</summary>
    /// <param name="request">The request.</param>
    /// <param name="options">Names the header.</param>
    /// <returns>The Visitor's principal, or <see langword="null"/> when the request carries no usable key.</returns>
    public static ClaimsPrincipal? Read(HttpRequest request, PublicChatOptions options)
        => KeyOf(request, options) is { } key ? VisitorIdentity.Create(key) : null;
}
