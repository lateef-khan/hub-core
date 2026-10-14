using HubCore.Twenty.SignIn;
using HubCore.Twenty.SignIn.Models;

using Microsoft.Extensions.Options;

namespace HubCore.Launcher;

/// <summary>The CRM as a Linked app, through the CRM sign-in add-on of the Twenty fork.</summary>
internal sealed class TwentyApp(TwentyHubClient crm, IOptions<TwentyHubOptions> options) : ILinkedApp
{
    /// <summary>The CRM's app id.</summary>
    public const string Id = "crm";

    /// <inheritdoc />
    public string App => Id;

    /// <inheritdoc />
    public string Name => "CRM";

    /// <inheritdoc />
    public string TileUrl
        => $"{(string.IsNullOrWhiteSpace(options.Value.PublicUrl) ? options.Value.BaseUrl : options.Value.PublicUrl).TrimEnd('/')}/";

    /// <inheritdoc />
    public Task<Uri?> SignInUrlAsync(LinkedUser linkedUser, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(linkedUser);

        return Task.FromResult<Uri?>(new Uri(crm.SignIn.CreateUrl(linkedUser.ExternalId), UriKind.Absolute));
    }

    /// <inheritdoc />
    /// <remarks>
    /// The add-on adopts a CRM user with this email and leaves its password and role as they are. The CRM has no
    /// turned-off state: a member <see cref="RemoveUserAsync"/> took out of the workspace is added back with the
    /// workspace's default role, or made again if the CRM deleted the user.
    /// </remarks>
    public async Task<string> CreateUserAsync(string name, string email, CancellationToken cancellationToken)
    {
        var (firstName, lastName) = SplitName(name);

        var user = await crm.Users.CreateAsync(
                new CreateUserRequest { Email = email, FirstName = firstName, LastName = lastName },
                cancellationToken)
            .ConfigureAwait(false);

        return user.Id;
    }

    /// <inheritdoc />
    /// <remarks>
    /// Removes the member from the workspace; their records stay, with no owner. The add-on answers a user who is
    /// already gone with success. A <see cref="TwentyApiException"/> with <c>409 Conflict</c> means the member is the
    /// workspace's last admin.
    /// </remarks>
    public Task RemoveUserAsync(string externalId, CancellationToken cancellationToken)
        => crm.Users.DeleteAsync(externalId, cancellationToken);

    /// <summary>Splits a full name at its first space: the first word is the first name, the rest the last name.</summary>
    /// <param name="name">The full name.</param>
    /// <returns>The first and last name; a one-word name has an empty last name.</returns>
    internal static (string FirstName, string LastName) SplitName(string name)
    {
        ArgumentNullException.ThrowIfNull(name);

        var space = name.IndexOf(' ', StringComparison.Ordinal);

        return space < 0 ? (name, string.Empty) : (name[..space], name[(space + 1)..]);
    }
}
