using AgentCore.AspNetCore.Voice.Routing;

namespace HubCore.Calls;

/// <summary>Maps the phone call route on AgentCore's own address, so the Phone System's webhook does not change.</summary>
internal static class PhoneCallEndpoints
{
    /// <summary>
    /// Maps AgentCore's call route on <see cref="HubRoutes.PhoneCallPattern"/>. The route checks its caller itself, so an
    /// unsigned request is refused there.
    /// </summary>
    /// <param name="endpoints">The host's endpoints.</param>
    /// <returns>The same endpoints.</returns>
    public static IEndpointRouteBuilder MapPhoneCall(this IEndpointRouteBuilder endpoints)
    {
        endpoints.MapCall(HubRoutes.PhoneCallPattern);

        return endpoints;
    }
}
