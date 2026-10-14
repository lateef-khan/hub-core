using System.Text.Json.Serialization;

namespace HubCore.ErpNext.Models;

/// <summary>An ERPNext user.</summary>
public sealed class User
{
    /// <summary>The user's id in ERPNext, which is normally its email.</summary>
    public required string Name { get; init; }

    /// <summary>The user's email.</summary>
    public string? Email { get; init; }

    /// <summary>Whether the user can sign in.</summary>
    [JsonConverter(typeof(FrappeBoolConverter))]
    public bool Enabled { get; init; }
}
