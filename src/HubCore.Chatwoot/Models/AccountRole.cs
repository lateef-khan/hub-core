using System.Text.Json.Serialization;

namespace HubCore.Chatwoot.Models;

/// <summary>A user's role in an account.</summary>
[JsonConverter(typeof(JsonStringEnumConverter<AccountRole>))]
public enum AccountRole
{
    /// <summary><c>agent</c>.</summary>
    [JsonStringEnumMemberName("agent")]
    Agent,

    /// <summary><c>administrator</c>.</summary>
    [JsonStringEnumMemberName("administrator")]
    Administrator,
}
