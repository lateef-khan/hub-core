using System.Text.Json.Nodes;

using HubCore.Chatwoot;
using HubCore.Chatwoot.Models;

namespace HubCore.Desk;

/// <summary>
/// Turns on, for a Desk user, what tells staff of a handoff: the push for a new conversation, a mention, and an
/// assignment, and the sound for a conversation nobody holds. A new Desk user gets none of these, so a handoff would
/// reach nobody. The user's browser still asks for its own permission, and the user may turn any of it off again:
/// the Hub marks a user it did this for and never does it twice.
/// </summary>
/// <remarks>
/// Both Chatwoot calls that set these replace the whole value, so each reads what the user has and keeps it. The calls
/// are made as the user, with the token the Platform App asks for, since Chatwoot has no call to change another
/// user's settings.
/// </remarks>
internal sealed partial class DeskAlerts(
    [FromKeyedServices(DeskIdentities.Platform)] ChatwootClient platform,
    [FromKeyedServices(DeskIdentities.Admin)] ChatwootClient admin,
    ILogger<DeskAlerts> logger)
{
    /// <summary>The push flags a handoff needs: a new conversation, a mention, and an assignment.</summary>
    public static readonly IReadOnlyList<string> PushFlags = ["push_conversation_creation", "push_conversation_mention", "push_conversation_assignment"];

    /// <summary>The user setting that holds the kinds of conversation the dashboard plays a sound for, joined by <c>+</c>.</summary>
    public const string AudioSetting = "enable_audio_alerts";

    /// <summary>The kind of conversation a handoff makes: open, and held by nobody.</summary>
    public const string Unassigned = "unassigned";

    /// <summary>The user setting that marks a user the Hub has turned alerts on for.</summary>
    public const string AppliedSetting = "hub_alerts_applied";

    /// <summary>
    /// The audio setting with <see cref="Unassigned"/> in it. A sound for every conversation already covers it, and the
    /// kinds the user chose stay.
    /// </summary>
    /// <param name="current">The user's setting, or <see langword="null"/> when there is none.</param>
    /// <returns>The setting to save.</returns>
    public static string AudioWith(string? current)
    {
        var kinds = (current ?? string.Empty)
            .Split('+', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
            .Where(kind => kind != "none")
            .Distinct(StringComparer.Ordinal)
            .ToList();

        if (!kinds.Contains("all") && !kinds.Contains(Unassigned))
        {
            kinds.Add(Unassigned);
        }

        return string.Join('+', kinds);
    }

    /// <summary>Turns the alerts on for one user, once.</summary>
    /// <param name="userId">The Desk user's id. The Platform App must have made the user.</param>
    /// <param name="cancellationToken">Cancels the calls.</param>
    /// <returns><see langword="true"/> when it turned them on; <see langword="false"/> when the Hub had done it before, or the Desk gave no token.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused a call, such as for a user the Platform App did not make.</exception>
    public async Task<bool> TurnOnAsync(int userId, CancellationToken cancellationToken)
    {
        if ((await platform.Platform.Users.TokenAsync(userId, cancellationToken).ConfigureAwait(false)).AccessToken is not { Length: > 0 } token)
        {
            LogNoToken(userId);
            return false;
        }

        var user = platform.ActingAs(token);

        var profile = await user.Profile.GetAsync(cancellationToken).ConfigureAwait(false);
        var settings = profile.UiSettings is { } kept ? (JsonObject)kept.DeepClone() : [];

        if (settings[AppliedSetting] is JsonValue applied && applied.TryGetValue<bool>(out var done) && done)
        {
            return false;
        }

        var notifications = await user.NotificationSettings.GetAsync(cancellationToken).ConfigureAwait(false);
        var missing = PushFlags.Except(notifications.SelectedPushFlags, StringComparer.Ordinal).ToList();

        if (missing.Count > 0)
        {
            await user.NotificationSettings
                .UpdateAsync(
                    new UpdateNotificationSettingsRequest
                    {
                        SelectedEmailFlags = notifications.SelectedEmailFlags,
                        SelectedPushFlags = [.. notifications.SelectedPushFlags, .. missing],
                    },
                    cancellationToken)
                .ConfigureAwait(false);
        }

        settings[AudioSetting] = AudioWith(settings[AudioSetting] is JsonValue audio && audio.TryGetValue<string>(out var current) ? current : null);
        settings[AppliedSetting] = true;

        await user.Profile.UpdateAsync(new UpdateProfileRequest { UiSettings = settings }, cancellationToken).ConfigureAwait(false);

        return true;
    }

    /// <summary>
    /// Turns the alerts on for one user, and goes on when Chatwoot refuses: a user's alerts are not worth stopping a
    /// sign-in for.
    /// </summary>
    /// <param name="userId">The Desk user's id.</param>
    /// <param name="cancellationToken">Cancels the calls.</param>
    /// <returns>A task that completes when the attempt is over.</returns>
    public async Task TryTurnOnAsync(int userId, CancellationToken cancellationToken)
    {
        try
        {
            if (await TurnOnAsync(userId, cancellationToken).ConfigureAwait(false))
            {
                LogTurnedOn(userId);
            }
        }
        catch (HttpRequestException refused)
        {
            LogSkipped(refused, userId);
        }
    }

    /// <summary>Turns the alerts on for every member of the account, so a user linked before this existed gets them too.</summary>
    /// <param name="cancellationToken">Cancels the calls.</param>
    /// <returns>A task that completes when every member was tried.</returns>
    public async Task TryTurnOnForAccountAsync(CancellationToken cancellationToken)
    {
        foreach (var member in await admin.Agents.ListAsync(cancellationToken).ConfigureAwait(false))
        {
            await TryTurnOnAsync(member.Id, cancellationToken).ConfigureAwait(false);
        }
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Turned on the handoff alerts for Desk user {UserId}.")]
    private partial void LogTurnedOn(int userId);

    [LoggerMessage(Level = LogLevel.Warning, Message = "The Desk gave no access token for user {UserId}, so the handoff alerts were not turned on.")]
    private partial void LogNoToken(int userId);

    [LoggerMessage(Level = LogLevel.Warning, Message = "Could not turn on the handoff alerts for Desk user {UserId}. A user the Platform App did not make cannot be changed this way.")]
    private partial void LogSkipped(Exception failure, int userId);
}
