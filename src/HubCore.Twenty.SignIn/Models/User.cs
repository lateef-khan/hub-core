namespace HubCore.Twenty.SignIn.Models;

/// <summary>A CRM user.</summary>
public sealed class User
{
    /// <summary>The user's id in the CRM.</summary>
    public required string Id { get; init; }
}
