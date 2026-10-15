using HubCore.Chatwoot;
using Microsoft.Extensions.Options;

namespace HubCore.Desk;

/// <summary>Reads the Desk inbox through its public route.</summary>
internal sealed class DeskInbox([FromKeyedServices(DeskIdentities.Bot)] ChatwootClient bot, IOptions<DeskOptions> options)
{
    /// <summary>Reads the inbox's working hours.</summary>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The time zone, which is UTC when Chatwoot names none, and the hours of each day.</returns>
    public async Task<DeskInboxHours> HoursAsync(CancellationToken cancellationToken)
    {
        var inbox = await bot.Public.Inboxes.GetAsync(options.Value.InboxIdentifier, cancellationToken).ConfigureAwait(false);

        return new DeskInboxHours(
            inbox.Timezone ?? "UTC",
            inbox.WorkingHoursEnabled,
            [.. inbox.WorkingHours.Select(DeskWorkingDay.Of)]);
    }
}
