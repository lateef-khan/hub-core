namespace HubCore;

/// <summary>
/// Hears call events. The Implementation's Phone System client calls every registered handler for
/// each call event.
/// </summary>
public interface IPhoneCallHandler
{
    /// <summary>Handles one call event. The same call arrives on several events.</summary>
    /// <param name="phoneCall">The call, as this event shows it.</param>
    /// <param name="cancellationToken">Cancels the handling.</param>
    /// <returns>A task that completes when the event is handled.</returns>
    Task OnCallAsync(PhoneCall phoneCall, CancellationToken cancellationToken);
}
