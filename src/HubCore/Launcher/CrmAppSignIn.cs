using HubCore.Twenty.SignIn;

namespace HubCore.Launcher;

/// <summary>Signs a Person in to the CRM through the CRM sign-in add-on's one-time note.</summary>
internal sealed class CrmAppSignIn(TwentyHubClient crm) : IHubAppSignIn
{
    /// <inheritdoc />
    public string App => HubApps.Crm;

    /// <inheritdoc />
    public Task<Uri?> SignInUrlAsync(LinkedUser linkedUser, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(linkedUser);

        return Task.FromResult<Uri?>(new Uri(crm.SignIn.CreateUrl(linkedUser.ExternalId), UriKind.Absolute));
    }
}
