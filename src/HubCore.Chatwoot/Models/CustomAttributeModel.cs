using System.Text.Json.Serialization;

namespace HubCore.Chatwoot.Models;

/// <summary>What a custom attribute belongs to.</summary>
[JsonConverter(typeof(JsonStringEnumConverter<CustomAttributeModel>))]
public enum CustomAttributeModel
{
    /// <summary>A conversation's (<c>conversation_attribute</c>).</summary>
    [JsonStringEnumMemberName("conversation_attribute")]
    ConversationAttribute = 0,

    /// <summary>A contact's (<c>contact_attribute</c>).</summary>
    [JsonStringEnumMemberName("contact_attribute")]
    ContactAttribute = 1,
}
