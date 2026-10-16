namespace HubCore.Calls;

/// <summary>
/// Turns on WebSockets for the call socket, ahead of the host's own pipeline. A startup filter and not a line in
/// <c>MapHubCore</c>, so it holds wherever the host calls <c>MapHubCore</c>: the middleware is in place before any
/// endpoint runs, also when the host maps inside <c>UseEndpoints</c> or a route group. Turning it on twice is harmless,
/// so a host that still calls <c>app.UseWebSockets()</c> itself breaks nothing.
/// </summary>
internal sealed class PhoneWebSocketsFilter : IStartupFilter
{
    public Action<IApplicationBuilder> Configure(Action<IApplicationBuilder> next)
        => app =>
        {
            app.UseWebSockets();
            next(app);
        };
}
