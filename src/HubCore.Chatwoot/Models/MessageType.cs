using System.Text.Json.Serialization;

namespace HubCore.Chatwoot.Models;

/// <summary>
/// Which way a message went. Chatwoot answers with the number and takes the word on a create.
/// </summary>
public enum MessageType
{
    /// <summary>From the contact.</summary>
    [JsonStringEnumMemberName("incoming")]
    Incoming = 0,

    /// <summary>To the contact, or a private note.</summary>
    [JsonStringEnumMemberName("outgoing")]
    Outgoing = 1,

    /// <summary>A line Chatwoot writes itself, such as "Conversation was resolved".</summary>
    [JsonStringEnumMemberName("activity")]
    Activity = 2,

    /// <summary>A template message.</summary>
    [JsonStringEnumMemberName("template")]
    Template = 3,
}
