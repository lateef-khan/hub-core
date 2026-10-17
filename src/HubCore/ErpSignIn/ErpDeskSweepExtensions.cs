using HubCore.Builder;
using HubCore.ErpSignIn;

using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Hosting;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the Desk sweep.</summary>
public static class ErpDeskSweepExtensions
{
    internal const string Feature = "ErpDeskSweep";

    /// <summary>
    /// Adds the Desk sweep, a hosted service that every <see cref="DeskSweepOptions.Interval"/> (five minutes unless the
    /// <c>Desk:Sweep:Interval</c> setting or <paramref name="configure"/> says otherwise) takes the Desk user of every Person
    /// whose ERP user is off, missing, or without <paramref name="deskRole"/> out of the Chatwoot account, and marks their
    /// Desk Linked user not ready. A Person who gets the role back is put in the account again on their next Desk open.
    /// Needs <c>AddErpSignIn</c>, which reads the ERP's users, and adds Desk linking, which links Desk users.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="deskRole">The ERP role that gives Desk access, such as <c>Support Team</c>.</param>
    /// <param name="configure">Sets or overrides the options in code.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddErpDeskSweep(this IHubCoreBuilder builder, string deskRole, Action<DeskSweepOptions>? configure = null)
    {
        ArgumentNullException.ThrowIfNull(builder);
        ArgumentException.ThrowIfNullOrWhiteSpace(deskRole);

        builder.AddDeskLinking();

        if (!builder.TryAddFeature(Feature))
        {
            return builder;
        }

        var options = builder.Services.AddOptions<DeskSweepOptions>()
            .Bind(builder.Configuration.GetSection(DeskSweepOptions.SectionName))
            .Configure(sweep => sweep.Role = deskRole);

        if (configure is not null)
        {
            options.Configure(configure);
        }

        options
            .Validate(sweep => sweep.Role.Length > 0, $"{DeskSweepOptions.SectionName}:Role must name the ERP role that gives Desk access.")
            .Validate(sweep => sweep.Interval > TimeSpan.Zero, $"{DeskSweepOptions.SectionName}:Interval must be more than zero.")
            .ValidateOnStart();

        builder.Services.TryAddSingleton(TimeProvider.System);
        builder.Services.AddScoped<DeskSweep>();
        builder.Services.TryAddEnumerable(ServiceDescriptor.Singleton<IHostedService, DeskSweepService>());

        return builder;
    }
}
