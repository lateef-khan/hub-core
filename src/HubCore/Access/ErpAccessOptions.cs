namespace HubCore.Access;

/// <summary>
/// What a company tells Hub Core about its access: which ERP roles mean which Permissions, which Agent each Permission runs,
/// and the names of its sign-in. Everything else about access is Hub Core's.
/// </summary>
/// <typeparam name="TPermission">
/// The company's Permissions, one enum member each. The order of the members is the order of strength: where a Person holds
/// more than one Permission that runs an Agent, the member declared first wins. So declare the strongest first.
/// </typeparam>
public sealed class ErpAccessOptions<TPermission>
    where TPermission : struct, Enum
{
    /// <summary>
    /// The Permission each ERP role gives, by the role's name (case-sensitive). An ERP role that is not here means nothing to
    /// the Hub.
    /// </summary>
    public Dictionary<string, TPermission> Roles { get; } = new(StringComparer.Ordinal);

    /// <summary>
    /// The AgentCore entry each Permission that runs an Agent runs. A Permission that is not here runs no Agent. The host
    /// stops at startup when AgentCore's document does not declare an entry named here.
    /// </summary>
    public Dictionary<TPermission, string> Entries { get; } = [];

    /// <summary>
    /// The name of the Hub's session cookie. Where the ERP is on https, Hub Core puts <c>__Host-</c> in front of it, so the
    /// browser refuses the cookie from any other host or path. Empty keeps <c>Auth:Erp:CookieName</c>.
    /// </summary>
    public string CookieName { get; set; } = string.Empty;

    /// <summary>
    /// The Hub's OAuth Client id in the ERP. <c>Auth:Erp:ClientId</c> overrides it, such as for a test ERP with another client.
    /// </summary>
    public string ClientId { get; set; } = string.Empty;

    /// <summary>
    /// The Permission that lets a Person open the Desk, which Hub Core's <c>GET /v1/hub/desk/open</c> asks for before it makes
    /// or signs in a Desk user. <see langword="null"/> lets any Person open it.
    /// </summary>
    public TPermission? DeskPermission { get; set; }

    /// <summary>
    /// How long a Person's access is trusted before the ERP is asked again. Turning a user off in the ERP locks them out
    /// within this time. Five minutes unless set.
    /// </summary>
    public TimeSpan CacheLifetime { get; set; } = TimeSpan.FromMinutes(5);

    /// <summary>The Permission that runs the strongest Agent among <paramref name="held"/>, or <see langword="null"/> when none runs one.</summary>
    internal TPermission? AgentOf(IEnumerable<TPermission> held)
    {
        var set = held.ToHashSet();

        return Entries.Keys.Where(set.Contains).Order().Select(permission => (TPermission?)permission).FirstOrDefault();
    }
}
