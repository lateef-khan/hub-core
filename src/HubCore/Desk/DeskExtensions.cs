using HubCore.Builder;
using HubCore.Chatwoot;
using HubCore.Desk;
using HubCore.Resilience;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the Desk.</summary>
public static class DeskExtensions
{
    internal const string Feature = "Desk";

    /// <summary>
    /// Adds the Desk: a Chatwoot client for each identity in <see cref="DeskIdentities"/> (configured under
    /// <c>Chatwoot:Bot</c> and <c>Chatwoot:Service</c>, on top of the shared <c>Chatwoot:BaseUrl</c> and
    /// <c>Chatwoot:AccountId</c>), <see cref="DeskOptions"/>, the catch-up of the Agent's copy, and the posting of its
    /// answers. Startup fails when a client's settings or the inbox identifier are missing. <c>AddPublicChat</c> adds the Desk,
    /// so every public turn goes through it: <c>MapHubCore</c> puts the Desk turn on the public chat's route.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddDesk(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (!builder.TryAddFeature(Feature))
        {
            return builder;
        }

        builder.AddDeskOptions().AddPublicChatOptions();

        builder.Services.AddOptions<DeskOptions>()
            .Validate(options => !string.IsNullOrWhiteSpace(options.InboxIdentifier), $"{DeskOptions.SectionName}:{nameof(DeskOptions.InboxIdentifier)} must be set.")
            .ValidateOnStart();

        AddIdentity(builder, DeskIdentities.Bot, "Bot");
        AddIdentity(builder, DeskIdentities.Service, "Service");

        builder.Services.AddScoped<DeskLines>();
        builder.Services.AddScoped<DeskNotes>();
        builder.Services.AddScoped<DeskConversations>();
        builder.Services.AddScoped<VisitorMessages>();
        builder.Services.AddScoped<VisitorContacts>();
        builder.Services.AddScoped<DeskTeams>();
        builder.Services.AddScoped<DeskContactFields>();
        builder.Services.AddScoped<DeskInbox>();
        builder.Services.AddScoped<DeskTags>();
        builder.Services.AddScoped<DeskContacts>();
        builder.Services.AddScoped<DeskPhoneContacts>();
        builder.Services.AddScoped<ChatwootCatchUp>();
        builder.Services.AddScoped<ChatwootAnswer>();

        return builder;
    }

    /// <summary>
    /// One client: the shared address and account from <c>Chatwoot</c>, and everything else, tokens included, from this
    /// identity's own section only, so a missing token is an error and never another identity's. The host stops at
    /// startup when the token this identity's calls need is missing, with a message naming its setting.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="key">The client's key, one of <see cref="DeskIdentities"/>.</param>
    /// <param name="section">The identity's section under <c>Chatwoot</c>.</param>
    /// <param name="platform">
    /// Whether the identity makes Platform API calls, which need <see cref="ChatwootOptions.PlatformToken"/>, instead of
    /// Application API calls, which need <see cref="ChatwootOptions.ApiAccessToken"/>.
    /// </param>
    internal static void AddIdentity(IHubCoreBuilder builder, string key, string section, bool platform = false)
    {
        var shared = builder.Configuration.GetSection(ChatwootOptions.SectionName);

        var client = builder.Services.AddChatwootClient(key, options =>
        {
            options.BaseUrl = shared[nameof(ChatwootOptions.BaseUrl)] ?? string.Empty;
            options.AccountId = shared.GetValue<int>(nameof(ChatwootOptions.AccountId));
            shared.GetSection(section).Bind(options);
        }).AddSafeRetries();

        var token = platform ? nameof(ChatwootOptions.PlatformToken) : nameof(ChatwootOptions.ApiAccessToken);

        // The SDK names a keyed client's options after its HTTP client.
        builder.Services.AddOptions<ChatwootOptions>(client.Name)
            .Validate(
                options => !string.IsNullOrWhiteSpace(platform ? options.PlatformToken : options.ApiAccessToken),
                $"{ChatwootOptions.SectionName}:{section}:{token} is required.");
    }
}
