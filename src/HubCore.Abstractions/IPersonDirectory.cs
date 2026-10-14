namespace HubCore;

/// <summary>Finds Persons. The Implementation fills it from wherever its staff sign in.</summary>
public interface IPersonDirectory
{
    /// <summary>Finds a Person by id.</summary>
    /// <param name="personId">The Person's id.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>The Person, or <see langword="null"/> when no Person has that id.</returns>
    Task<PersonCard?> FindAsync(string personId, CancellationToken cancellationToken);

    /// <summary>Finds a Person by email, ignoring case.</summary>
    /// <param name="email">The email.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>The Person, or <see langword="null"/> when no Person has that email.</returns>
    Task<PersonCard?> FindByEmailAsync(string email, CancellationToken cancellationToken);
}
