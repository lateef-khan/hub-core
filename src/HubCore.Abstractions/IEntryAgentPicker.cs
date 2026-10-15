using System.Security.Claims;

namespace HubCore;

/// <summary>Picks the Agent a signed-in Caller's chat runs.</summary>
public interface IEntryAgentPicker
{
    /// <summary>Picks the AgentCore entry for the principal.</summary>
    /// <param name="principal">The principal the host's sign-in produced.</param>
    /// <param name="cancellationToken">Cancels the pick.</param>
    /// <returns>An AgentCore entry name, or <see langword="null"/> when the Caller may run no Agent.</returns>
    ValueTask<string?> PickAsync(ClaimsPrincipal principal, CancellationToken cancellationToken);
}
