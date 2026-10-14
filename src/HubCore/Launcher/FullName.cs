namespace HubCore.Launcher;

/// <summary>Splits a Person's full name for apps that keep a first and a last name.</summary>
internal static class FullName
{
    /// <summary>Splits a full name at its first space: the first word is the first name, the rest the last name.</summary>
    /// <param name="name">The full name.</param>
    /// <returns>The first and last name; a one-word name has an empty last name.</returns>
    public static (string FirstName, string LastName) Split(string name)
    {
        ArgumentNullException.ThrowIfNull(name);

        var space = name.IndexOf(' ', StringComparison.Ordinal);

        return space < 0 ? (name, string.Empty) : (name[..space], name[(space + 1)..]);
    }
}
