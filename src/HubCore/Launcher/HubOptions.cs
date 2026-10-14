namespace HubCore.Launcher;

/// <summary>Where the Launcher is served, where its apps live, and how its own tiles read.</summary>
public sealed class HubOptions
{
    /// <summary>The configuration section these options bind from.</summary>
    public const string SectionName = "Hub";

    /// <summary>
    /// The host name the Launcher answers on, such as <c>hub.example.com</c>. Empty serves it on every host, which is
    /// what local runs on <c>localhost</c> want.
    /// </summary>
    public string Host { get; set; } = string.Empty;

    /// <summary>The Desk's address, such as <c>https://desk.example.com</c>.</summary>
    public string DeskUrl { get; set; } = string.Empty;

    /// <summary>
    /// The CRM's address, such as <c>https://crm.example.com</c>. Used only when the CRM sign-in add-on is off: the
    /// CRM tile then opens it in a new tab. With the add-on on, the add-on's browser address replaces it.
    /// </summary>
    public string CrmUrl { get; set; } = string.Empty;

    /// <summary>Where the staff chat is served; the chat tile opens it.</summary>
    public string ChatPath { get; set; } = "/chat/";

    /// <summary>The chat tile's label.</summary>
    public string ChatTitle { get; set; } = "Chat";

    /// <summary>The Launcher page's file, which <c>/</c> on <see cref="Host"/> serves.</summary>
    public string HubPagePath { get; set; } = "/chat/hub.html";

    /// <summary>
    /// File names of the Implementation's own pages that, like the Launcher page, are served on <see cref="Host"/>
    /// alone. Unlike it, each may be framed by its own origin, so the Launcher can show it, such as <c>settings.html</c>.
    /// </summary>
    public IList<string> HubOnlyPages { get; } = [];
}
