using HubCore.Twenty.SignIn;
using HubCore.Twenty.SignIn.Models;

namespace HubCore.Launcher;

/// <summary>CRM users, made through the CRM sign-in add-on.</summary>
internal sealed class CrmUsers(TwentyHubClient crm)
{
    /// <summary>
    /// Makes the user, or returns the CRM user that already has this email: the add-on adopts that user and leaves its
    /// password and role as they are.
    /// </summary>
    /// <param name="name">The Person's full name.</param>
    /// <param name="email">The Person's email.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The CRM user's id.</returns>
    /// <exception cref="TwentyApiException">The CRM refused the call or answered with something that is not a user.</exception>
    public async Task<string> CreateUserAsync(string name, string email, CancellationToken cancellationToken)
    {
        var (firstName, lastName) = SplitName(name);

        var user = await crm.Users.CreateAsync(
                new CreateUserRequest { Email = email, FirstName = firstName, LastName = lastName },
                cancellationToken)
            .ConfigureAwait(false);

        return user.Id;
    }

    /// <summary>Splits a full name at its first space: the first word is the first name, the rest the last name.</summary>
    /// <param name="name">The full name.</param>
    /// <returns>The first and last name; a one-word name has an empty last name.</returns>
    public static (string FirstName, string LastName) SplitName(string name)
    {
        ArgumentNullException.ThrowIfNull(name);

        var space = name.IndexOf(' ', StringComparison.Ordinal);

        return space < 0 ? (name, string.Empty) : (name[..space], name[(space + 1)..]);
    }
}
