namespace HubCore.Desk;

/// <summary>A Desk contact met by phone number.</summary>
/// <param name="Id">The contact's id in the account.</param>
/// <param name="SourceId">Its key in the inbox, or <see langword="null"/> when it has no place there yet.</param>
internal sealed record DeskPhoneContact(int Id, string? SourceId);
