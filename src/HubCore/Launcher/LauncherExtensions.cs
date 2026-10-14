using HubCore;
using HubCore.Builder;
using HubCore.Desk;
using HubCore.ErpNext;
using HubCore.Launcher;
using HubCore.Resilience;
using HubCore.Twenty.SignIn;

using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Hosting;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the Launcher, the Linked apps Hub Core ships, and the Implementation's own tiles.</summary>
public static class LauncherExtensions
{
    internal const string Feature = "Launcher";

    /// <summary>
    /// Adds the Launcher: its tiles and sign-in routes (<c>/v1/hub</c>, mapped by <c>MapHubCore</c>), the Desk sign-in,
    /// and <see cref="LinkPerson"/>, which makes a Person a user of the Desk or of a Linked app. Reads
    /// <see cref="HubOptions"/> from the <c>Hub</c> section, <c>Desk:InboxId</c>, and two Chatwoot identities:
    /// <c>Chatwoot:Admin:ApiAccessToken</c> and <c>Chatwoot:Platform:PlatformToken</c>, on top of the shared
    /// <c>Chatwoot:BaseUrl</c> and <c>Chatwoot:AccountId</c>. Needs a Caller reader, an entry Agent picker, a Linked
    /// user store and a Person directory. A Visitor and an anonymous request are refused with 401. The Implementation
    /// puts <c>UseHubHost</c> in its pipeline and maps <c>MapHubPage</c> last. Linked apps are added with their own
    /// calls, such as <see cref="AddTwentyApp"/>, or as an <see cref="ILinkedApp"/> registered in the services. The host stops at startup when two
    /// Linked apps share an id or one uses <c>desk</c>.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddLauncher(this IHubCoreBuilder builder)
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
        builder.Services.AddScoped<DeskAppSignIn>();
        builder.Services.TryAddEnumerable(ServiceDescriptor.Singleton<IHostedService, LinkedAppCheck>());
        builder.Services.AddScoped(services => new LinkPerson(
            services.GetRequiredService<ILinkedUserStore>(),
            services.GetRequiredService<IPersonDirectory>(),
            services.GetRequiredService<DeskUsers>(),
            services.GetServices<ILinkedApp>()));

        return builder.MapRoutes(endpoints => endpoints.MapLauncher());
    }

    /// <summary>
    /// Adds the CRM as a Linked app (<c>crm</c>, named CRM), through the CRM sign-in add-on of the Twenty fork: its tile
    /// opens the CRM in the Launcher, signed in, for a Person with a ready CRM Linked user, and <see cref="LinkPerson"/>
    /// makes and removes CRM users. Reads <see cref="TwentyHubOptions"/> from the <c>Twenty</c> section; the tile's
    /// address is its <see cref="TwentyHubOptions.PublicUrl"/>, or <see cref="TwentyHubOptions.BaseUrl"/> when that is
    /// empty. Adds the Launcher. Its tile comes after those of the Linked apps added before it.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddTwentyApp(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        builder.AddLauncher();

        if (!builder.TryAddFeature("TwentyApp"))
        {
            return builder;
        }

        builder.Services.AddTwentyHubClient(builder.Configuration).AddSafeRetries();
        builder.Services.TryAddEnumerable(ServiceDescriptor.Scoped<ILinkedApp, TwentyApp>());

        return builder;
    }

    /// <summary>
    /// Adds the ERP as a Linked app (<c>erp</c>, named ERP), through ERPNext's REST API and the <c>hub_sign_in</c> Frappe
    /// app that Hub Core ships in <c>erp-app/</c>: its tile opens ERPNext in the Launcher, signed in, for a Person with a
    /// ready ERP Linked user, and <see cref="LinkPerson"/> makes, adopts and turns off ERPNext users. Reads
    /// <see cref="ErpNextOptions"/> from the <c>ErpNext</c> section; the tile's address is its
    /// <see cref="ErpNextOptions.PublicUrl"/>, or <see cref="ErpNextOptions.BaseUrl"/> when that is empty, followed by
    /// <c>/desk</c>. Adds the Launcher. Its tile comes after those of the Linked apps added before it.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddErpNextApp(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        builder.AddLauncher();

        if (!builder.TryAddFeature("ErpNextApp"))
        {
            return builder;
        }

        builder.Services.AddErpNextClient(builder.Configuration).AddSafeRetries();
        builder.Services.TryAddEnumerable(ServiceDescriptor.Scoped<ILinkedApp, ErpNextApp>());

        return builder;
    }

    /// <summary>Registers the Implementation's own Launcher tiles, drawn after Hub Core's.</summary>
    /// <typeparam name="T">The tiles.</typeparam>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="lifetime">The tiles' lifetime.</param>
    /// <returns>The builder.</returns>
    public static IHubCoreBuilder UseLauncherTiles<T>(this IHubCoreBuilder builder, ServiceLifetime lifetime = ServiceLifetime.Scoped)
        where T : class, ILauncherTiles
    {
        ArgumentNullException.ThrowIfNull(builder);

        builder.Services.RemoveAll<ILauncherTiles>();
        builder.Services.Add(ServiceDescriptor.Describe(typeof(ILauncherTiles), typeof(T), lifetime));
        return builder;
    }
}
