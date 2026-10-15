using System.Globalization;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace HubCore.Chatwoot;

/// <summary>Which credential a call sends.</summary>
internal enum ChatwootCredential
{
    /// <summary><see cref="ChatwootOptions.ApiAccessToken"/>.</summary>
    Application,

    /// <summary><see cref="ChatwootOptions.PlatformToken"/>.</summary>
    Platform,

    /// <summary>No token: the Public API.</summary>
    None,
}

/// <summary>The wire under every resource group: routes, credentials, JSON, and the error check.</summary>
internal sealed class ChatwootConnection(HttpClient http, ChatwootOptions options)
{
    internal const string TokenHeader = "api_access_token";

    internal static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web)
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    };

    private string BaseUrl => options.BaseUrl.TrimEnd('/');

    internal int AccountId => options.AccountId;

    internal string Account(string route) => string.Create(CultureInfo.InvariantCulture, $"{BaseUrl}/api/v1/accounts/{options.AccountId}/{route}");

    internal string Api(string route) => $"{BaseUrl}/api/v1/{route}";

    internal string Platform(string route) => $"{BaseUrl}/platform/api/v1/{route}";

    internal string Public(string route) => $"{BaseUrl}/public/api/v1/{route}";

    internal async Task<T> SendAsync<T>(
        HttpMethod method, string url, object? body, ChatwootCredential credential, CancellationToken cancellationToken)
        where T : class
    {
        using var response = await SendCheckedAsync(method, url, body, credential, cancellationToken).ConfigureAwait(false);
        var said = await response.Content.ReadAsStringAsync(cancellationToken).ConfigureAwait(false);

        try
        {
            var reply = JsonSerializer.Deserialize<T>(said, Json) ?? throw new JsonException("The reply is empty.");
            (reply as IChatwootReply)?.Check();

            return reply;
        }
        catch (JsonException ex)
        {
            throw new ChatwootApiException(
                string.Create(
                    CultureInfo.InvariantCulture,
                    $"Chatwoot answered {(int)response.StatusCode} to {method} {new Uri(url).AbsolutePath} with a reply the client cannot read: {ex.Message}"),
                response.StatusCode,
                said,
                ex);
        }
    }

    internal async Task SendAsync(
        HttpMethod method, string url, object? body, ChatwootCredential credential, CancellationToken cancellationToken)
    {
        using var response = await SendCheckedAsync(method, url, body, credential, cancellationToken).ConfigureAwait(false);
    }

    private async Task<HttpResponseMessage> SendCheckedAsync(
        HttpMethod method, string url, object? body, ChatwootCredential credential, CancellationToken cancellationToken)
    {
        using var request = new HttpRequestMessage(method, url);

        if (TokenFor(credential) is { } token)
        {
            request.Headers.Add(TokenHeader, token);
        }

        if (body is not null)
        {
            request.Content = JsonContent.Create(body, body.GetType(), options: Json);
        }

        var response = await http.SendAsync(request, cancellationToken).ConfigureAwait(false);

        if (response.IsSuccessStatusCode)
        {
            return response;
        }

        using (response)
        {
            var said = await response.Content.ReadAsStringAsync(cancellationToken).ConfigureAwait(false);

            // The path only: a query can carry a phone number or an email.
            throw new ChatwootApiException(
                string.Create(
                    CultureInfo.InvariantCulture,
                    $"Chatwoot answered {(int)response.StatusCode} ({response.StatusCode}) to {method} {request.RequestUri!.AbsolutePath}: {said}"),
                response.StatusCode,
                said);
        }
    }

    private string? TokenFor(ChatwootCredential credential) => credential switch
    {
        ChatwootCredential.Application => string.IsNullOrWhiteSpace(options.ApiAccessToken)
            ? throw new InvalidOperationException(
                $"Set {nameof(ChatwootOptions)}.{nameof(ChatwootOptions.ApiAccessToken)} to call Chatwoot's Application API.")
            : options.ApiAccessToken,
        ChatwootCredential.Platform => string.IsNullOrWhiteSpace(options.PlatformToken)
            ? throw new InvalidOperationException(
                $"Set {nameof(ChatwootOptions)}.{nameof(ChatwootOptions.PlatformToken)} to call Chatwoot's Platform API.")
            : options.PlatformToken,
        _ => null,
    };
}

/// <summary>Reads and writes Chatwoot's Unix-seconds timestamps, which may carry a fraction.</summary>
internal sealed class UnixSecondsConverter : JsonConverter<DateTimeOffset>
{
    public override bool HandleNull => true;

    public override DateTimeOffset Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options)
        => reader.TokenType == JsonTokenType.Null
            ? default
            : DateTimeOffset.FromUnixTimeMilliseconds((long)(reader.GetDouble() * 1000));

    public override void Write(Utf8JsonWriter writer, DateTimeOffset value, JsonSerializerOptions options)
    {
        ArgumentNullException.ThrowIfNull(writer);

        writer.WriteNumberValue(value.ToUnixTimeSeconds());
    }
}

/// <summary>A reply that knows which parts it must carry. The connection calls <c>Check</c> and turns its <see cref="JsonException"/> into <see cref="ChatwootApiException"/>.</summary>
internal interface IChatwootReply
{
    void Check();
}

/// <summary>Chatwoot wraps many answers as <c>{"payload": …}</c>.</summary>
internal sealed class PayloadEnvelope<T> : IChatwootReply
    where T : class
{
    public T? Payload { get; init; }

    /// <summary>The payload. The connection has already checked that it is there.</summary>
    internal T Required() => Payload!;

    void IChatwootReply.Check()
    {
        if (Payload is null)
        {
            throw new JsonException("The reply has no payload.");
        }

        (Payload as IChatwootReply)?.Check();
    }
}

/// <summary>A page of contacts: <c>{"meta": {"count", "current_page", "has_more"}, "payload": […]}</c>.</summary>
internal sealed class ContactPageEnvelope : IChatwootReply
{
    public ContactPageMeta? Meta { get; init; }

    public IReadOnlyList<Models.Contact>? Payload { get; init; }

    void IChatwootReply.Check() => _ = Payload ?? throw new JsonException("The reply has no payload.");

    internal sealed class ContactPageMeta
    {
        public int Count { get; init; }

        public int CurrentPage { get; init; }

        public bool HasMore { get; init; }
    }
}

/// <summary>A page of conversations: <c>{"meta": {"mine_count", "unassigned_count", "all_count"}, "payload": […]}</c>.</summary>
internal sealed class ConversationPageEnvelope : IChatwootReply
{
    public ConversationPageMeta? Meta { get; init; }

    public IReadOnlyList<Models.Conversation>? Payload { get; init; }

    void IChatwootReply.Check() => _ = Payload ?? throw new JsonException("The reply has no payload.");

    internal sealed class ConversationPageMeta
    {
        public int AllCount { get; init; }
    }
}
