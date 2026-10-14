using HubCore.Builder;
using HubCore.Chatwoot;
using HubCore.Desk;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the Desk.</summary>
public static class DeskExtensions
{
    /// <summary>
    /// Adds the Desk: a Chatwoot client for each identity in <see cref="DeskIdentities"/> (configured under
    /// <c>Chatwoot:Bot</c> and <c>Chatwoot:Service</c>, on top of the shared <c>Chatwoot:BaseUrl</c> and
    /// <c>Chatwoot:AccountId</c>), <see cref="DeskOptions"/>, the catch-up of the Agent's copy, and the posting of its
    /// answers. Startup fails when a client's settings or the inbox identifier are missing. The Implementation puts
    /// <c>UseChatwootTurn</c> in its pipeline.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddDesk(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (!builder.TryAddFeature("Desk"))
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
    /// identity's own section only, so a missing token is an error and never another identity's.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="key">The client's key, one of <see cref="DeskIdentities"/>.</param>
    /// <param name="section">The identity's section under <c>Chatwoot</c>.</param>
    /// <param name="bound">Runs on the options once the identity's section is bound.</param>
    internal static void AddIdentity(IHubCoreBuilder builder, string key, string section, Action<ChatwootOptions>? bound = null)
    {
        var shared = builder.Configuration.GetSection(ChatwootOptions.SectionName);

        builder.Services.AddChatwootClient(key, options =>
        {
            options.BaseUrl = shared[nameof(ChatwootOptions.BaseUrl)] ?? string.Empty;
            options.AccountId = shared.GetValue<int>(nameof(ChatwootOptions.AccountId));
            shared.GetSection(section).Bind(options);
            bound?.Invoke(options);
        });
    }
}
