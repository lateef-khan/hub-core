namespace HubCore.Desk;

/// <summary>Where a message in a Desk thread was said.</summary>
internal enum DeskChannel
{
    /// <summary>The web chat. A message with no stamp, such as one typed in the widget, is the web chat's.</summary>
    Web,

    /// <summary>A phone call.</summary>
    Phone,
}
