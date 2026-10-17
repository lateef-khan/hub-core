namespace HubCore.Launcher;

/// <summary>Where the Desk lives.</summary>
public sealed class HubOptions
{
    /// <summary>The configuration section these options bind from.</summary>
    public const string SectionName = "Hub";

    /// <summary>The Desk's address, such as <c>https://desk.example.com</c>.</summary>
    public string DeskUrl { get; set; } = string.Empty;
}
