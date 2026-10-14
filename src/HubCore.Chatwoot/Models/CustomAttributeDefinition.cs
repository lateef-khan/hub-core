namespace HubCore.Chatwoot.Models;

/// <summary>A custom attribute the account defines for contacts or conversations.</summary>
public sealed class CustomAttributeDefinition
{
    /// <summary>The definition's id.</summary>
    public int Id { get; init; }

    /// <summary>The key values are stored under.</summary>
    public string? AttributeKey { get; init; }

    /// <summary>The name staff see.</summary>
    public string? AttributeDisplayName { get; init; }

    /// <summary>The type, such as <c>text</c>, <c>number</c>, <c>list</c>, or <c>date</c>.</summary>
    public string? AttributeDisplayType { get; init; }

    /// <summary>The description staff see.</summary>
    public string? AttributeDescription { get; init; }

    /// <summary>Whether it is a contact's or a conversation's.</summary>
    public CustomAttributeModel AttributeModel { get; init; }
}
