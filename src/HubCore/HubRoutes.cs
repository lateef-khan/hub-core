namespace HubCore;

/// <summary>
/// The routes of the signed-in chat, the thread list, and the phone call. <c>MapHubCore</c> maps them when
/// <c>AddThreads</c> or <c>AddPhone</c> is added; the web chat posts to <see cref="ChatAgUiPattern"/>.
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

    /// <summary>
    /// <c>GET /v1/me</c>: who the signed-in Caller is and what they hold. <c>AddErpAccess</c> adds it, and a banned Caller
    /// may still call it, so the web app can tell them why they get nothing.
    /// </summary>
    public const string MePattern = "/v1/me";

    /// <summary>The thread list.</summary>
    public const string ThreadsPattern = "/v1/threads";

    /// <summary>
    /// <c>GET /v1/feedback</c>: what a vote may carry. <c>MapHubCore</c> maps it, and the thumbs routes under each
    /// thread, when <c>AddThreads</c> is added and an answer feedback store is registered; the chat shows its thumbs only
    /// when it answers.
    /// </summary>
    public const string FeedbackPattern = "/v1/feedback";

    /// <summary>
    /// The route the Phone System's call webhook and call socket answer on, with the entry named in the URL
    /// (<c>/v1/phone/call</c> for the entry <c>phone</c>). <c>MapHubCore</c> maps it when <c>AddPhone</c> is added. It
    /// checks its caller with AgentCore's own call scheme, not the host's sign-in, so a host's guard on <c>/v1</c> must
    /// leave it to that scheme.
    /// </summary>
    public const string PhoneCallPattern = "/v1/{entry}/call";

    /// <summary>What AgentCore's AG-UI thread routes start with.</summary>
    internal const string ThreadRoutePrefix = "/agui/threads/";
}
