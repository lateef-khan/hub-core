using HubCore;
using HubCore.Builder;
using HubCore.Desk;
using HubCore.Frappe;
using HubCore.Launcher;
using HubCore.Resilience;
using HubCore.Twenty.SignIn;

using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Options;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the Launcher, the Linked apps Hub Core ships, and the Implementation's own tiles.</summary>
public static class LauncherExtensions
{
    internal const string Feature = "Launcher";

    /// <summary>
    /// Adds the Launcher: its tiles, sign-in and open routes (<c>/v1/hub</c>, mapped by <c>MapHubCore</c>), the Desk sign-in,
    /// and <see cref="LinkPerson"/>, which makes a Person a user of the Desk or of a Linked app. A Desk user it links gets the handoff alerts turned on, and at every start the Desk users it linked before do too (see <c>DeskAlerts</c>). Reads
    /// <see cref="HubOptions"/> from the <c>Hub</c> section, <c>Desk:InboxId</c> (and <c>Desk:PhoneInboxId</c>, which Desk users join too when set), and two Chatwoot identities:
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
    /// Adds one app on a Frappe site, such as ERPNext or Frappe CRM, as a Linked app, through Frappe's REST API and the
    /// <c>hub_sign_in</c> Frappe app that Hub Core ships in <c>erp-app/</c>: its tile opens <paramref name="path"/> on
    /// the site in the Launcher, signed in, for a Person with a ready Linked user there, and <see cref="LinkPerson"/>
    /// makes, adopts and turns off Frappe users. Call it once per app on the site; the site's settings are one
    /// <see cref="FrappeOptions"/> section, <c>Frappe</c>. The apps share one Frappe user per Person (one
    /// <see cref="ILinkedApp.UserGroup"/>), which is turned off only when the Person loses the last of them. The sign-in
    /// note carries <paramref name="id"/> as its <c>aud</c>; the site's <c>hub_apps</c> config must list it. The tile's
    /// address is <see cref="FrappeOptions.PublicUrl"/>, or <see cref="FrappeOptions.BaseUrl"/> when that is empty,
    /// followed by <paramref name="path"/>. A second call with the same id, name and path adds nothing; the same id with
    /// another name or path stops the host at startup. Adds the Launcher. Its tile comes after those of the Linked apps added
    /// before it.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="id">The app's id, such as <c>erp</c>: <see cref="ILinkedApp.App"/> and the note's <c>aud</c>.</param>
    /// <param name="name">The tile's label, such as <c>ERP</c>.</param>
    /// <param name="path">Where on the site the tile opens, such as <c>/desk</c>. It starts with <c>/</c>.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddFrappeApp(this IHubCoreBuilder builder, string id, string name, string path)
    {
        ArgumentNullException.ThrowIfNull(builder);
        ArgumentException.ThrowIfNullOrWhiteSpace(id);
        ArgumentException.ThrowIfNullOrWhiteSpace(name);
        ArgumentException.ThrowIfNullOrWhiteSpace(path);

        if (!path.StartsWith('/'))
        {
            throw new ArgumentException("The path must start with /.", nameof(path));
        }

        builder.AddLauncher();

        if (builder.TryAddFeature("FrappeClient"))
        {
            builder.Services.AddFrappeClient(builder.Configuration).AddSafeRetries();
        }

        if (!builder.TryAddFeature($"FrappeApp:{id}:{name}:{path}"))
        {
            return builder;
        }

        builder.Services.AddScoped<ILinkedApp>(services => new FrappeApp(
            id,
            name,
            path,
            services.GetRequiredService<FrappeClient>(),
            services.GetRequiredService<IOptions<FrappeOptions>>()));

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
