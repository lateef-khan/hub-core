using System.Text.Json.Nodes;

namespace HubCore.Chatwoot.Models;

/// <summary>The changes to a user's own profile. A property left out is not changed.</summary>
public sealed class UpdateProfileRequest
{
    /// <summary>
    /// The user's dashboard settings. Chatwoot replaces the whole object with this one, so send every key to keep.
    /// </summary>
    public JsonObject? UiSettings { get; init; }
}
