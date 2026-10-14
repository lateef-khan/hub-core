namespace HubCore.Builder;

/// <summary>One port one feature cannot run without.</summary>
/// <param name="Feature">The feature, as the error names it, such as <c>Launcher</c>.</param>
/// <param name="Port">The port's interface, such as <see cref="IPersonDirectory"/>.</param>
internal sealed record RequiredPort(string Feature, Type Port)
{
    /// <summary>The builder method that registers the port: <c>IPersonDirectory</c> gives <c>UsePersonDirectory</c>.</summary>
    public string UseMethod => "Use" + (Port.Name.StartsWith('I') ? Port.Name[1..] : Port.Name);

    public string Problem => $"Hub Core: {Feature} needs {Port.Name}. Call builder.{UseMethod}<T>().";
}
