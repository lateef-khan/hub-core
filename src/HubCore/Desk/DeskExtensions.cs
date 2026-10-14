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
        builder.Services.AddScoped<ChatwootCatchUp>();
        builder.Services.AddScoped<ChatwootAnswer>();

        return builder;
    }

    /// <summary>One client: the shared Chatwoot settings first, then this identity's own section on top.</summary>
    private static void AddIdentity(IHubCoreBuilder builder, string key, string section)
    {
        var shared = builder.Configuration.GetSection(ChatwootOptions.SectionName);

        builder.Services.AddChatwootClient(key, options =>
        {
            shared.Bind(options);
            shared.GetSection(section).Bind(options);
        });
    }
}
