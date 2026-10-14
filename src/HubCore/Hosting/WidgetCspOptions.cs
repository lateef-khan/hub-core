namespace HubCore.Hosting;

/// <summary>Which pages may put the chat UI in a frame, and where the chat UI is served.</summary>
public sealed class WidgetCspOptions
{
    /// <summary>The configuration section these are bound from.</summary>
    public const string SectionName = "Widget";

    /// <summary>The origins that may frame the chat UI, besides the host itself.</summary>
    public string[] AllowedOrigins { get; set; } = [];

    /// <summary>The path the chat UI is served under; every response below it gets the policy.</summary>
    public string Path { get; set; } = "/chat";
}
