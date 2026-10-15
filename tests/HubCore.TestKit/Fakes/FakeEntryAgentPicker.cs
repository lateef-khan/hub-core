using System.Security.Claims;

namespace HubCore.TestKit.Fakes;

/// <summary>An entry Agent picker that picks the same entry for every principal.</summary>
/// <param name="entry">The AgentCore entry to pick, or <see langword="null"/> for none.</param>
public sealed class FakeEntryAgentPicker(string? entry) : IEntryAgentPicker
{
    /// <summary>The entry every pick answers.</summary>
    public string? Entry { get; set; } = entry;

    /// <summary>How many times a pick ran.</summary>
    public int Picks { get; private set; }

    /// <summary>The principal of the latest pick.</summary>
    public ClaimsPrincipal? LastPrincipal { get; private set; }

    /// <inheritdoc />
    public ValueTask<string?> PickAsync(ClaimsPrincipal principal, CancellationToken cancellationToken)
    {
        Picks++;
        LastPrincipal = principal;
        return ValueTask.FromResult(Entry);
    }
}
