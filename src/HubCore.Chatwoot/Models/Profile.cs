using System.Text.Json.Nodes;

namespace HubCore.Chatwoot.Models;

/// <summary>A user's own profile.</summary>
public sealed class Profile
{
    /// <summary>The user's id.</summary>
    public int Id { get; init; }

    /// <summary>
    /// The user's dashboard settings, such as <c>enable_audio_alerts</c>. Chatwoot keeps any key written here.
    /// <see langword="null"/> when the user has none.
    /// </summary>
    public JsonObject? UiSettings { get; init; }
}
