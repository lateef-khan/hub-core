namespace HubCore.Desk;

/// <summary>What the Desk did with a change to a contact.</summary>
/// <param name="Refusal">
/// Chatwoot's reason when it refused the change, such as "Email has already been taken"; <see langword="null"/> when
/// it saved it.
/// </param>
internal sealed record DeskContactUpdate(string? Refusal)
{
    /// <summary>A change Chatwoot saved.</summary>
    public static DeskContactUpdate Saved { get; } = new(Refusal: null);

    /// <summary>Whether Chatwoot saved the change.</summary>
    public bool WasSaved => Refusal is null;
}
