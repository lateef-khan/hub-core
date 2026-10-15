using System.Text.Json.Serialization;

namespace HubCore.Chatwoot.Models;

/// <summary>A conversation's status.</summary>
[JsonConverter(typeof(JsonStringEnumConverter<ConversationStatus>))]
public enum ConversationStatus
{
    /// <summary><c>open</c>: waiting on staff.</summary>
    [JsonStringEnumMemberName("open")]
    Open,

    /// <summary><c>resolved</c>: closed.</summary>
    [JsonStringEnumMemberName("resolved")]
    Resolved,

    /// <summary><c>pending</c>: held by a bot.</summary>
    [JsonStringEnumMemberName("pending")]
    Pending,

    /// <summary><c>snoozed</c>: put off until later.</summary>
    [JsonStringEnumMemberName("snoozed")]
    Snoozed,
}
