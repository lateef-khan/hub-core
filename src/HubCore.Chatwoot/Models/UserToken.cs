namespace HubCore.Chatwoot.Models;

/// <summary>The access token of a user the Platform App made, as the Platform API gives it.</summary>
public sealed class UserToken
{
    /// <summary>The user's <c>api_access_token</c>.</summary>
    public string? AccessToken { get; init; }
}
