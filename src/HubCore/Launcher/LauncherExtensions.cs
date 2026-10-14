using HubCore;
using HubCore.Builder;
using HubCore.Desk;
using HubCore.Launcher;
using HubCore.Twenty.SignIn;

using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Options;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the Launcher, its CRM sign-in add-on, and the Implementation's own tiles.</summary>
public static class LauncherExtensions
{
    internal const string Feature = "Launcher";

    /// <summary>
    /// Adds the Launcher: its tiles and sign-in routes (<c>/v1/hub</c>, mapped by <c>MapHubCore</c>), the Desk sign-in,
    /// and <see cref="LinkPerson"/>, which makes a Person a Desk user or a CRM user. Reads <see cref="HubOptions"/> from
    /// the <c>Hub</c> section, <c>Desk:InboxId</c>, and two Chatwoot identities: <c>Chatwoot:Admin:ApiAccessToken</c>
    /// and <c>Chatwoot:Platform:PlatformToken</c>, on top of the shared <c>Chatwoot:BaseUrl</c> and
    /// <c>Chatwoot:AccountId</c>. Needs a Caller reader, an entry Agent picker, a Linked user store and a Person
    /// directory. A Visitor and an anonymous request are refused with 401. The Implementation puts
    /// <c>UseHubHost</c> in its pipeline and maps <c>MapHubPage</c> last.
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

        // The Platform identity makes Platform calls only; its token also fills the Application token the client requires.
        DeskExtensions.AddIdentity(builder, DeskIdentities.Platform, "Platform", options => options.ApiAccessToken = options.PlatformToken ?? string.Empty);

        builder.Services.AddScoped<DeskUsers>();
        builder.Services.TryAddEnumerable(ServiceDescriptor.Scoped<IHubAppSignIn, DeskAppSignIn>());
        builder.Services.AddScoped(services => new LinkPerson(
            services.GetRequiredService<ILinkedUserStore>(),
            services.GetRequiredService<IPersonDirectory>(),
            services.GetRequiredService<DeskUsers>(),
            services.GetService<CrmUsers>()));

        return builder.MapRoutes(endpoints => endpoints.MapLauncher());
    }

    /// <summary>
    /// Adds the CRM sign-in add-on, which needs the CRM fork's sign-in endpoints: the CRM tile then opens the CRM in the
    /// Launcher, signed in, for a Person with a ready CRM Linked user, and <see cref="LinkPerson"/> can make CRM users.
    /// Reads <see cref="TwentyHubOptions"/> from the <c>Twenty</c> section; the tile's address is its
    /// <see cref="TwentyHubOptions.PublicUrl"/>, or <see cref="TwentyHubOptions.BaseUrl"/> when that is empty. Adds the
    /// Launcher. Without this call, the CRM tile is a new-tab link to <see cref="HubOptions.CrmUrl"/>.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddCrmSignIn(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        builder.AddLauncher();

        if (!builder.TryAddFeature("CrmSignIn"))
        {
            return builder;
        }

        builder.Services.AddTwentyHubClient(builder.Configuration);
        builder.Services.AddScoped<CrmUsers>();
        builder.Services.TryAddEnumerable(ServiceDescriptor.Scoped<IHubAppSignIn, CrmAppSignIn>());
        builder.Services.AddOptions<HubOptions>().PostConfigure<IOptions<TwentyHubOptions>>((hub, twenty) =>
            hub.CrmUrl = string.IsNullOrWhiteSpace(twenty.Value.PublicUrl) ? twenty.Value.BaseUrl : twenty.Value.PublicUrl);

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
