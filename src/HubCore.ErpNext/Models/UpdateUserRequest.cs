using System.Text.Json.Serialization;

namespace HubCore.ErpNext.Models;

/// <summary>The body that changes an ERPNext user.</summary>
public sealed class UpdateUserRequest
{
    /// <summary>Whether the user can sign in. A user turned off keeps its documents and roles.</summary>
    [JsonConverter(typeof(FrappeBoolConverter))]
    public required bool Enabled { get; init; }
}
