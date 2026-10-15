using System.Text.Json.Serialization;

namespace HubCore.Launcher;

/// <summary>Whether a Person has a working sign-in to an outside app.</summary>
[JsonConverter(typeof(JsonStringEnumConverter<LinkState>))]
public enum LinkState
{
    /// <summary>No Linked user has ever been made.</summary>
    [JsonStringEnumMemberName("none")]
    None,

    /// <summary>The app's user was made, but a setup step after that has not finished.</summary>
    [JsonStringEnumMemberName("unfinished")]
    Unfinished,

    /// <summary>The Person can sign in.</summary>
    [JsonStringEnumMemberName("ready")]
    Ready,
}
