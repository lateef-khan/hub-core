namespace HubCore;

/// <summary>The two kinds of <see cref="Caller"/>.</summary>
public enum CallerKind
{
    /// <summary>A staff member who signed in to the Hub.</summary>
    Person,

    /// <summary>A customer who chats through the widget without signing in.</summary>
    Visitor,
}
