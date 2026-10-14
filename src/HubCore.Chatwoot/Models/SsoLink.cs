namespace HubCore.Chatwoot.Models;

/// <summary>A one-time sign-in link for a user.</summary>
public sealed class SsoLink
{
    /// <summary>The link, which signs the user in once.</summary>
    public string? Url { get; init; }
}
