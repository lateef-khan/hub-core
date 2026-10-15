namespace HubCore.TestKit.Fakes;

/// <summary>A Person directory over a fixed list of Persons.</summary>
/// <param name="persons">The Persons the directory knows.</param>
public sealed class FakePersonDirectory(params PersonCard[] persons) : IPersonDirectory
{
    /// <summary>The Persons the directory knows. Add to it to add a Person.</summary>
    public List<PersonCard> Persons { get; } = [.. persons];

    /// <inheritdoc />
    public Task<PersonCard?> FindAsync(string personId, CancellationToken cancellationToken)
        => Task.FromResult(Persons.FirstOrDefault(p => p.Id == personId));

    /// <inheritdoc />
    public Task<PersonCard?> FindByEmailAsync(string email, CancellationToken cancellationToken)
        => Task.FromResult(Persons.FirstOrDefault(p => string.Equals(p.Email, email, StringComparison.OrdinalIgnoreCase)));
}
