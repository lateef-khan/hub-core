using System.Security.Claims;

namespace HubCore.TestKit.Fakes;

/// <summary>A Caller reader that answers the same Caller for every principal.</summary>
/// <param name="caller">The Caller to answer, or <see langword="null"/> for none.</param>
public sealed class FakeCallerReader(Caller? caller) : ICallerReader
{
    /// <summary>The Caller every read answers. Set it to change who calls.</summary>
    public Caller? Caller { get; set; } = caller;

    /// <inheritdoc />
    public Caller? Read(ClaimsPrincipal principal) => Caller;
}
