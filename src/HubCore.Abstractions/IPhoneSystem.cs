namespace HubCore;

/// <summary>The company's Phone System. Each Implementation plugs in its own.</summary>
public interface IPhoneSystem
{
    /// <summary>Puts a call through to a staff phone.</summary>
    /// <param name="target">Where to put the call, such as <c>tel:1101</c>.</param>
    /// <param name="transfer">The call.</param>
    /// <param name="cancellationToken">Cancels the transfer.</param>
    /// <returns>
    /// <see langword="true"/> when the Phone System took the call, not that a person picks up;
    /// <see langword="false"/> leaves the caller on the Agent's call.
    /// </returns>
    Task<bool> TransferAsync(Uri target, PhoneTransfer transfer, CancellationToken cancellationToken);

    /// <summary>Lists the company's extensions.</summary>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>The extensions, or <see langword="null"/> when the Phone System is not set up.</returns>
    Task<IReadOnlySet<string>?> ListExtensionsAsync(CancellationToken cancellationToken);

    /// <summary>Finds the email of the staff member a phone line belongs to.</summary>
    /// <param name="lineId">The line's id, as <see cref="PhoneLine.LineId"/> carries it.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>The email, or <see langword="null"/> when the line has no owner with an email.</returns>
    Task<string?> FindLineOwnerEmailAsync(string lineId, CancellationToken cancellationToken);
}
