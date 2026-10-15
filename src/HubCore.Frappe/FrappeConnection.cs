using System.Globalization;
using System.Text.Json;

namespace HubCore.Frappe;

/// <summary>The wire under every group: routes, the API key, JSON, and the error check.</summary>
internal sealed class FrappeConnection(HttpClient http, FrappeOptions options)
{
    internal static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web)
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        RespectNullableAnnotations = true,
    };

    internal string Url(string route) => $"{options.BaseUrl.TrimEnd('/')}/api/{route}";

    internal string SignInPage => $"{options.BrowserUrl}/api/method/hub_sign_in.sign_in";

    internal string Secret => options.HubSecret;

    /// <summary>Sends the call and reads Frappe's <c>{"data": ...}</c> reply, as <c>/api/resource</c> answers.</summary>
    internal async Task<T> SendAsync<T>(HttpMethod method, string url, object? body, CancellationToken cancellationToken)
        => (await ReadAsync<Envelope<T>>(method, url, body, cancellationToken).ConfigureAwait(false)).Data;

    /// <summary>Sends the call and reads Frappe's <c>{"message": ...}</c> reply, as <c>/api/method</c> answers.</summary>
    internal async Task<T> CallAsync<T>(HttpMethod method, string url, object? body, CancellationToken cancellationToken)
        => (await ReadAsync<MessageEnvelope<T>>(method, url, body, cancellationToken).ConfigureAwait(false)).Message;

    private async Task<TReply> ReadAsync<TReply>(HttpMethod method, string url, object? body, CancellationToken cancellationToken)
    {
        using var response = await SendCheckedAsync(method, url, body, cancellationToken).ConfigureAwait(false);
        var said = await response.Content.ReadAsStringAsync(cancellationToken).ConfigureAwait(false);

        try
        {
            return JsonSerializer.Deserialize<TReply>(said, Json) ?? throw new JsonException("The reply is empty.");
        }
        catch (JsonException ex)
        {
            throw new FrappeApiException(
                string.Create(
                    CultureInfo.InvariantCulture,
                    $"Frappe answered {(int)response.StatusCode} to {method} {new Uri(url).AbsolutePath} with a reply the client cannot read: {ex.Message}"),
                response.StatusCode,
                said,
                ex);
        }
    }

    private async Task<HttpResponseMessage> SendCheckedAsync(HttpMethod method, string url, object? body, CancellationToken cancellationToken)
    {
        using var request = new HttpRequestMessage(method, url);
        request.Headers.Authorization = new("token", $"{options.ApiKey}:{options.ApiSecret}");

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

            throw new FrappeApiException(
                string.Create(
                    CultureInfo.InvariantCulture,
                    $"Frappe answered {(int)response.StatusCode} ({response.StatusCode}) to {method} {request.RequestUri!.AbsolutePath}: {said}"),
                response.StatusCode,
                said);
        }
    }

    private sealed class Envelope<T>
    {
        public required T Data { get; init; }
    }

    private sealed class MessageEnvelope<T>
    {
        public required T Message { get; init; }
    }
}
