namespace HubCore;

/// <summary>
/// The routes of the signed-in chat and the thread list. <c>MapHubCore</c> maps them when <c>AddThreads</c> is added;
/// the web chat posts to <see cref="ChatAgUiPattern"/>.
/// </summary>
public static class HubRoutes
{
    /// <summary>
    /// The Responses route a signed-in Caller reaches. The chat runs on <see cref="ChatAgUiPattern"/>; this route keeps
    /// the same entry rule, and a turn on it may name only a thread the Caller owns.
    /// </summary>
    public const string ChatResponsesPattern = "/v1/chat/responses";

    /// <summary>The AG-UI route the signed-in chat runs its turns on. It names no entry: the entry Agent picker picks it.</summary>
    public const string ChatAgUiPattern = "/v1/chat/agui";

    /// <summary>The thread list.</summary>
    public const string ThreadsPattern = "/v1/threads";

    /// <summary>What AgentCore's AG-UI thread routes start with.</summary>
    internal const string ThreadRoutePrefix = "/agui/threads/";
}
