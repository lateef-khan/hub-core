using HubCore.Frappe;
using HubCore.Frappe.Models;

using Microsoft.Extensions.Options;

namespace HubCore.Launcher;

/// <summary>
/// One app on a Frappe site, such as ERPNext or Frappe CRM, as a Linked app, through Frappe's REST API and the
/// <c>hub_sign_in</c> Frappe app. Every app on the site shares one Frappe user per Person.
/// </summary>
internal sealed class FrappeApp(string id, string name, string path, FrappeClient frappe, IOptions<FrappeOptions> options) : ILinkedApp
{
    /// <inheritdoc />
    public string App => id;

    /// <inheritdoc />
    public string Name => name;

    /// <inheritdoc />
    public string TileUrl => $"{options.Value.BrowserUrl}{path}";

    /// <inheritdoc />
    public string UserGroup => $"frappe:{options.Value.BaseUrl.TrimEnd('/')}";

    /// <inheritdoc />
    public Task<Uri?> SignInUrlAsync(LinkedUser linkedUser, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(linkedUser);

        return Task.FromResult<Uri?>(new Uri(frappe.SignIn.CreateUrl(linkedUser.ExternalId, id), UriKind.Absolute));
    }

    /// <inheritdoc />
    /// <remarks>
    /// A Frappe user with this email is adopted as it is: its roles stay, and it is turned back on when
    /// <see cref="RemoveUserAsync"/> turned it off. Otherwise a user is made with <see cref="FrappeOptions.NewUserRoles"/>
    /// and no welcome mail. With no role that allows the desk, Frappe saves it as a Website User, who cannot open the
    /// desk until an administrator adds one.
    /// </remarks>
    public async Task<string> CreateUserAsync(string name, string email, CancellationToken cancellationToken)
    {
        var existing = await frappe.Users.FindByEmailAsync(email, cancellationToken).ConfigureAwait(false);

        if (existing is null)
        {
            var (firstName, lastName) = FullName.Split(name);

            var created = await frappe.Users.CreateAsync(
                    new CreateUserRequest { Email = email, FirstName = firstName, LastName = lastName, Roles = options.Value.NewUserRoles },
                    cancellationToken)
                .ConfigureAwait(false);

            return created.Name;
        }

        if (!existing.Enabled)
        {
            await frappe.Users.UpdateAsync(existing.Name, new UpdateUserRequest { Enabled = true }, cancellationToken).ConfigureAwait(false);
        }

        return existing.Name;
    }

    /// <inheritdoc />
    /// <remarks>
    /// Turns the user off; its documents, roles and history stay. A user the site no longer has (a <c>404</c> from
    /// Frappe, <c>DoesNotExistError</c>) counts as removed; any other 404, such as a proxy's, is an error.
    /// </remarks>
    public async Task RemoveUserAsync(string externalId, CancellationToken cancellationToken)
    {
        try
        {
            await frappe.Users.UpdateAsync(externalId, new UpdateUserRequest { Enabled = false }, cancellationToken).ConfigureAwait(false);
        }
        catch (FrappeApiException ex) when (ex.StatusCode == System.Net.HttpStatusCode.NotFound && ex.ExceptionType == "DoesNotExistError")
        {
        }
    }
}
