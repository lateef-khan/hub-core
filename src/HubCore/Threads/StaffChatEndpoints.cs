using AgentCore.AspNetCore.Endpoints;

namespace HubCore.Threads;

/// <summary>Maps the signed-in chat on Hub Core's own routes, which name no entry.</summary>
internal static class StaffChatEndpoints
{
    /// <summary>
    /// Maps AgentCore's Responses route on <see cref="HubRoutes.ChatResponsesPattern"/>, behind the thread-owner check,
    /// and its AG-UI route on <see cref="HubRoutes.ChatAgUiPattern"/>, whose turns and thread routes the thread owner
    /// hook guards. Neither names an entry, so the entry Agent picker picks it for each Caller.
    /// </summary>
    /// <param name="endpoints">The host's endpoints.</param>
    /// <returns>The same endpoints.</returns>
    public static IEndpointRouteBuilder MapStaffChat(this IEndpointRouteBuilder endpoints)
    {
        endpoints.MapResponses(HubRoutes.ChatResponsesPattern).AddEndpointFilter(new ThreadSessionFilter());
        endpoints.MapAgUi(HubRoutes.ChatAgUiPattern);

        return endpoints;
    }
}
