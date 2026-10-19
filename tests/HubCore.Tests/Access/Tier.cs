using HubCore.Access;

namespace HubCore.Tests.Access;

/// <summary>
/// A made-up company's Permissions, strongest first. The first three run an Agent; the last opens the Desk. The roles and
/// entries below are made up too: nothing here is any real company's.
/// </summary>
public enum Tier
{
    Gold,
    Silver,
    Bronze,
    Billing,
}

/// <summary>What the made-up company tells Hub Core.</summary>
internal static class TierAccess
{
    public const string ClientId = "acme-hub";

    public const string CookieName = "acme_session";

    /// <summary>The roles, the Agents, the cookie, the client and the Desk Permission.</summary>
    public static void Configure(ErpAccessOptions<Tier> options)
    {
        options.Roles["Role-Gold"] = Tier.Gold;
        options.Roles["Role-Silver"] = Tier.Silver;
        options.Roles["Role-Bronze"] = Tier.Bronze;
        options.Roles["Billing Team"] = Tier.Billing;

        options.Entries[Tier.Gold] = "alpha";
        options.Entries[Tier.Silver] = "beta";
        options.Entries[Tier.Bronze] = "gamma";

        options.CookieName = CookieName;
        options.ClientId = ClientId;
        options.DeskPermission = Tier.Billing;
    }
}
