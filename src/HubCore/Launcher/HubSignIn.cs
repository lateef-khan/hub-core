namespace HubCore.Launcher;

/// <summary>A one-time link into another app, made for the caller alone.</summary>
/// <param name="Url">Where the browser is sent. The app's own sign-in page consumes it once.</param>
internal sealed record HubSignIn(string Url);
