namespace HubCore.Builder;

/// <summary>One port one feature cannot run without.</summary>
/// <param name="Feature">The feature, as the error names it, such as <c>DeskLinking</c>.</param>
/// <param name="Port">The port's interface, such as <see cref="IPersonDirectory"/>.</param>
/// <param name="WhenFeature">
/// Another feature that must also be added for the port to be needed, or <see langword="null"/> when the feature needs
/// it alone.
/// </param>
internal sealed record RequiredPort(string Feature, Type Port, string? WhenFeature = null)
{
    /// <summary>The builder method that registers the port: <c>IPersonDirectory</c> gives <c>UsePersonDirectory</c>.</summary>
    public string UseMethod => "Use" + (Port.Name.StartsWith('I') ? Port.Name[1..] : Port.Name);

    public string Problem => $"Hub Core: {Feature} needs {Port.Name}. Call builder.{UseMethod}<T>().";
}
