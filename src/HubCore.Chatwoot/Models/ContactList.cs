namespace HubCore.Chatwoot.Models;

/// <summary>One page of contacts.</summary>
public sealed class ContactList
{
    /// <summary>The counts and the page.</summary>
    public ContactListMeta? Meta { get; init; }

    /// <summary>The contacts on this page.</summary>
    public IReadOnlyList<Contact> Payload { get; init; } = [];
}

/// <summary>The counts on a page of contacts.</summary>
public sealed class ContactListMeta
{
    /// <summary>How many contacts match, on every page.</summary>
    public int Count { get; init; }

    /// <summary>This page's number, from 1.</summary>
    public int CurrentPage { get; init; }

    /// <summary>Whether a later page holds more.</summary>
    public bool HasMore { get; init; }
}
