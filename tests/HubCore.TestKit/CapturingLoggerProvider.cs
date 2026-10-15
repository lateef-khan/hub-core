using Microsoft.Extensions.Logging;

namespace HubCore.TestKit;

/// <summary>Hands every category one <see cref="CapturingLogger{T}"/>, for a logger the test cannot name.</summary>
public sealed class CapturingLoggerProvider : ILoggerProvider
{
    /// <summary>The one logger every category shares.</summary>
    public CapturingLogger<object> Logger { get; } = new();

    /// <inheritdoc />
    public ILogger CreateLogger(string categoryName) => Logger;

    /// <inheritdoc />
    public void Dispose()
    {
    }
}
