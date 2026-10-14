using AgentCore.AspNetCore.Endpoints;

namespace HubCore;

/// <summary>The routes Hub Core's features map and match on.</summary>
internal static class HubRoutes
{
    /// <summary>
    /// The Responses route a signed-in Caller reaches. The chat runs on <see cref="ChatAgUiPattern"/>; AgentCore maps
    /// this route too, so it keeps the same entry rule and owner check.
    /// </summary>
    public const string ChatResponsesPattern = "/v1/chat/responses";

    /// <summary>The AG-UI route the signed-in chat runs its turns on. It names no entry: the entry Agent picker picks it.</summary>
    public const string ChatAgUiPattern = "/v1/chat/agui";

    /// <summary>The thread list.</summary>
    public const string ThreadsPattern = "/v1/threads";

    /// <summary>What AgentCore's AG-UI thread routes start with.</summary>
    public const string ThreadRoutePrefix = "/agui/threads/";

    /// <summary>
    /// The one path a route with <c>{entry}</c> answers on for an entry, so a door that matches by path reads the same
    /// route the endpoint is mapped on.
    /// </summary>
    /// <param name="pattern">A route that carries <c>{entry}</c>.</param>
    /// <param name="entry">The AgentCore entry to fill in.</param>
    /// <returns>The pattern, with the entry filled in.</returns>
    public static string RouteOf(string pattern, string entry)
    {
        ArgumentException.ThrowIfNullOrEmpty(pattern);
        ArgumentException.ThrowIfNullOrEmpty(entry);

        return pattern.Replace(
            "{" + ResponsesEndpointRouteBuilderExtensions.EntryRouteParameter + "}", entry, StringComparison.Ordinal);
    }
}
