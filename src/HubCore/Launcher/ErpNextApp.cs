using HubCore.ErpNext;
using HubCore.ErpNext.Models;

using Microsoft.Extensions.Options;

namespace HubCore.Launcher;

/// <summary>The ERP as a Linked app, through ERPNext's REST API and the <c>hub_sign_in</c> Frappe app.</summary>
internal sealed class ErpNextApp(ErpNextClient erp, IOptions<ErpNextOptions> options) : ILinkedApp
{
    /// <summary>The ERP's app id.</summary>
    public const string Id = "erp";

    /// <inheritdoc />
    public string App => Id;

    /// <inheritdoc />
    public string Name => "ERP";

    /// <inheritdoc />
    public string TileUrl
        => $"{(string.IsNullOrWhiteSpace(options.Value.PublicUrl) ? options.Value.BaseUrl : options.Value.PublicUrl).TrimEnd('/')}/app";

    /// <inheritdoc />
    public Task<Uri?> SignInUrlAsync(LinkedUser linkedUser, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(linkedUser);

        return Task.FromResult<Uri?>(new Uri(erp.SignIn.CreateUrl(linkedUser.ExternalId), UriKind.Absolute));
    }

    /// <inheritdoc />
    /// <remarks>
    /// An ERPNext user with this email is adopted as it is: its roles stay, and it is turned back on when
    /// <see cref="RemoveUserAsync"/> turned it off. Otherwise a System User is made with no roles and no welcome mail;
    /// an ERPNext administrator gives the roles.
    /// </remarks>
    public async Task<string> CreateUserAsync(string name, string email, CancellationToken cancellationToken)
    {
        var existing = await erp.Users.FindByEmailAsync(email, cancellationToken).ConfigureAwait(false);

        if (existing is null)
        {
            var (firstName, lastName) = FullName.Split(name);

            var created = await erp.Users.CreateAsync(
                    new CreateUserRequest { Email = email, FirstName = firstName, LastName = lastName },
                    cancellationToken)
                .ConfigureAwait(false);

            return created.Name;
        }

        if (!existing.Enabled)
        {
            await erp.Users.UpdateAsync(existing.Name, new UpdateUserRequest { Enabled = true }, cancellationToken).ConfigureAwait(false);
        }

        return existing.Name;
    }

    /// <inheritdoc />
    /// <remarks>
    /// Turns the user off; its documents, roles and history stay. A user ERPNext no longer has (<c>404</c>) counts as
    /// removed.
    /// </remarks>
    public async Task RemoveUserAsync(string externalId, CancellationToken cancellationToken)
    {
        try
        {
            await erp.Users.UpdateAsync(externalId, new UpdateUserRequest { Enabled = false }, cancellationToken).ConfigureAwait(false);
        }
        catch (ErpNextApiException ex) when (ex.StatusCode == System.Net.HttpStatusCode.NotFound)
        {
        }
    }
}
