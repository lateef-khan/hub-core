using Microsoft.Extensions.Logging;

namespace HubCore.TestKit;

/// <summary>Keeps every log entry, level and message included, for a test to read.</summary>
public sealed class CapturingLogger<T> : ILogger<T>
{
    /// <summary>Every entry logged, in order.</summary>
    public List<(LogLevel Level, string Message, Exception? Exception)> Entries { get; } = [];

    /// <inheritdoc />
    public IDisposable? BeginScope<TState>(TState state) where TState : notnull => null;

    /// <inheritdoc />
    public bool IsEnabled(LogLevel logLevel) => true;

    /// <inheritdoc />
    public void Log<TState>(LogLevel logLevel, EventId eventId, TState state, Exception? exception, Func<TState, Exception?, string> formatter)
        => Entries.Add((logLevel, formatter(state, exception), exception));
}
