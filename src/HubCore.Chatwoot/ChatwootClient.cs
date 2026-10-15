using Microsoft.Extensions.Options;

namespace HubCore.Chatwoot;

/// <summary>
/// The client for Chatwoot's Application, Platform, and Public APIs. Every call that Chatwoot refuses
/// throws <see cref="ChatwootApiException"/>.
/// </summary>
/// <remarks>
/// The Application API groups send <see cref="ChatwootOptions.ApiAccessToken"/>, so they act as that
/// one user or agent bot. To act as someone else, make another client with other options. Each API
/// checks its own token before it sends: an Application call without
/// <see cref="ChatwootOptions.ApiAccessToken"/>, or a Platform call without
/// <see cref="ChatwootOptions.PlatformToken"/>, throws <see cref="InvalidOperationException"/>. The
/// Public API sends no token.
/// </remarks>
public sealed class ChatwootClient
{
    private readonly HttpClient httpClient;
    private readonly ChatwootOptions options;

    /// <summary>Creates the client. <c>AddChatwootClient</c> registers it with a typed <see cref="HttpClient"/>.</summary>
    /// <param name="httpClient">The HTTP client every call goes through.</param>
    /// <param name="options">Where Chatwoot is and the credentials.</param>
    public ChatwootClient(HttpClient httpClient, IOptions<ChatwootOptions> options)
    {
        ArgumentNullException.ThrowIfNull(httpClient);
        ArgumentNullException.ThrowIfNull(options);

        this.httpClient = httpClient;
        this.options = options.Value;

        var connection = new ChatwootConnection(httpClient, options.Value);

        Contacts = new ContactsClient(connection);
        Conversations = new ConversationsClient(connection);
        ConversationLabels = new ConversationLabelsClient(connection);
        ConversationAssignments = new ConversationAssignmentsClient(connection);
        Messages = new MessagesClient(connection);
        CustomAttributeDefinitions = new CustomAttributeDefinitionsClient(connection);
        Teams = new TeamsClient(connection);
        Agents = new AgentsClient(connection);
        InboxMembers = new InboxMembersClient(connection);
        Profile = new ProfileClient(connection);
        NotificationSettings = new NotificationSettingsClient(connection);
        Platform = new PlatformClient(connection);
        Public = new PublicClient(connection);
    }

    /// <summary>Contacts.</summary>
    public ContactsClient Contacts { get; }

    /// <summary>Conversations.</summary>
    public ConversationsClient Conversations { get; }

    /// <summary>A conversation's labels.</summary>
    public ConversationLabelsClient ConversationLabels { get; }

    /// <summary>Who holds a conversation.</summary>
    public ConversationAssignmentsClient ConversationAssignments { get; }

    /// <summary>A conversation's messages, and the message search.</summary>
    public MessagesClient Messages { get; }

    /// <summary>The custom attributes the account defines.</summary>
    public CustomAttributeDefinitionsClient CustomAttributeDefinitions { get; }

    /// <summary>Teams.</summary>
    public TeamsClient Teams { get; }

    /// <summary>The account's members.</summary>
    public AgentsClient Agents { get; }

    /// <summary>Who is a member of an inbox.</summary>
    public InboxMembersClient InboxMembers { get; }

    /// <summary>The user's own profile.</summary>
    public ProfileClient Profile { get; }

    /// <summary>The user's own notification settings in the account.</summary>
    public NotificationSettingsClient NotificationSettings { get; }

    /// <summary>The Platform API, sent with <see cref="ChatwootOptions.PlatformToken"/>.</summary>
    public PlatformClient Platform { get; }

    /// <summary>The Public API, which sends no token.</summary>
    public PublicClient Public { get; }

    /// <summary>
    /// A client for the same Chatwoot that sends another user's token, such as one the Platform API gave for a user it
    /// made. It shares this client's <see cref="HttpClient"/>, so it keeps its handlers.
    /// </summary>
    /// <param name="apiAccessToken">The user's <c>api_access_token</c>.</param>
    /// <returns>The new client.</returns>
    public ChatwootClient ActingAs(string apiAccessToken)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(apiAccessToken);

        return new ChatwootClient(
            httpClient,
            Options.Create(new ChatwootOptions
            {
                BaseUrl = options.BaseUrl,
                AccountId = options.AccountId,
                ApiAccessToken = apiAccessToken,
                PlatformToken = options.PlatformToken,
            }));
    }
}
