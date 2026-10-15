namespace HubCore.TestKit;

/// <summary>A clock the test moves by hand.</summary>
/// <param name="now">The time the clock starts at.</param>
public sealed class TestTimeProvider(DateTimeOffset now) : TimeProvider
{
    /// <summary>The time <see cref="GetUtcNow"/> answers. Set it to move the clock.</summary>
    public DateTimeOffset Now { get; set; } = now;

    /// <inheritdoc />
    public override DateTimeOffset GetUtcNow() => Now;
}
