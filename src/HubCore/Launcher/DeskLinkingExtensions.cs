using HubCore;
using HubCore.Builder;
using HubCore.Desk;
using HubCore.Launcher;

using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Hosting;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the Desk users and the Linked users, and the route that opens an app signed in.</summary>
public static class DeskLinkingExtensions
{
    internal const string Feature = "DeskLinking";

    /// <summary>
    /// Adds Desk linking: <see cref="LinkPerson"/>, which makes a Person a user of the Desk or of a Linked app, the Desk
    /// sign-in, and the route that opens an app signed in (<c>GET /v1/hub/{app}/open</c>, mapped by <c>MapHubCore</c>). A
    /// Desk user it links gets the handoff alerts turned on, and at every start the Desk users it linked before do too
    /// (see <c>DeskAlerts</c>). Reads <see cref="HubOptions"/> from the <c>Hub</c> section, <c>Desk:InboxId</c> (and
    /// <c>Desk:PhoneInboxId</c>, which Desk users join too when set), and two Chatwoot identities:
    /// <c>Chatwoot:Admin:ApiAccessToken</c> and <c>Chatwoot:Platform:PlatformToken</c>, on top of the shared
    /// <c>Chatwoot:BaseUrl</c> and <c>Chatwoot:AccountId</c>. Needs a Caller reader, an entry Agent picker, a Linked
    /// user store and a Person directory. A Visitor and an anonymous request are refused with 401. Linked apps are
    /// <see cref="ILinkedApp"/>s registered in the services. The host stops at startup when two Linked apps share an id
    /// or one uses <c>desk</c>.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddDeskLinking(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (!builder.TryAddFeature(Feature))
        {
            return builder;
        }

        builder.RequirePort<ICallerReader>(Feature)
            .RequirePort<IEntryAgentPicker>(Feature)
            .RequirePort<ILinkedUserStore>(Feature)
            .RequirePort<IPersonDirectory>(Feature);

        builder.Services.AddOptions<HubOptions>().Bind(builder.Configuration.GetSection(HubOptions.SectionName));

        builder.AddDeskOptions();
        builder.Services.AddOptions<DeskOptions>()
            .Validate(options => options.InboxId > 0, $"{DeskOptions.SectionName}:{nameof(DeskOptions.InboxId)} must be set for Desk users.")
            .ValidateOnStart();

        DeskExtensions.AddIdentity(builder, DeskIdentities.Admin, "Admin");
        DeskExtensions.AddIdentity(builder, DeskIdentities.Platform, "Platform", platform: true);

        builder.Services.AddScoped<DeskUsers>();
        builder.Services.AddScoped<DeskAlerts>();
        builder.Services.TryAddEnumerable(ServiceDescriptor.Singleton<IHostedService, DeskAlertsBackfill>());
        builder.Services.AddScoped<DeskAppSignIn>();
        builder.AddCache();
        builder.Services.TryAddSingleton(TimeProvider.System);
        builder.Services.AddSingleton<OpenGuard>();
        builder.Services.TryAddEnumerable(ServiceDescriptor.Singleton<IHostedService, LinkedAppCheck>());
        builder.Services.AddScoped(services => new LinkPerson(
            services.GetRequiredService<ILinkedUserStore>(),
            services.GetRequiredService<IPersonDirectory>(),
            services.GetRequiredService<DeskUsers>(),
            services.GetRequiredService<DeskAlerts>(),
            services.GetServices<ILinkedApp>()));

        return builder.MapRoutes(endpoints => endpoints.MapOpenRoute());
    }
}
