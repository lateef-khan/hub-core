using System.Text.Json.Serialization;

namespace HubCore.Frappe.Models;

/// <summary>A Frappe user.</summary>
public sealed class User
{
    /// <summary>The user's id in Frappe, which is normally its email.</summary>
    public required string Name { get; init; }

    /// <summary>The user's email.</summary>
    public string? Email { get; init; }

    /// <summary>Whether the user can sign in.</summary>
    [JsonConverter(typeof(FrappeBoolConverter))]
    public bool Enabled { get; init; }
}
