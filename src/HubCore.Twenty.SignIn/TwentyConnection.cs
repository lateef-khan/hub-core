using System.Globalization;
using System.Text.Json;

namespace HubCore.Twenty.SignIn;

/// <summary>The wire under every group: routes, the bearer secret, JSON, and the error check.</summary>
internal sealed class TwentyConnection(HttpClient http, TwentyHubOptions options)
{
    internal static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web)
    {
        RespectNullableAnnotations = true,
    };

    internal string Url(string route) => $"{options.BaseUrl.TrimEnd('/')}/auth/hub/{route}";

    internal string SignInPage
        => $"{(string.IsNullOrWhiteSpace(options.PublicUrl) ? options.BaseUrl : options.PublicUrl).TrimEnd('/')}/auth/hub";

    internal string Secret => options.HubSecret;

    internal async Task<T> SendAsync<T>(HttpMethod method, string url, object? body, CancellationToken cancellationToken)
        where T : class
    {
        using var response = await SendCheckedAsync(method, url, body, cancellationToken).ConfigureAwait(false);
        var said = await response.Content.ReadAsStringAsync(cancellationToken).ConfigureAwait(false);

        try
        {
            return JsonSerializer.Deserialize<T>(said, Json)
                ?? throw new JsonException("The reply is empty.");
        }
        catch (JsonException ex)
        {
            throw new TwentyApiException(
                string.Create(
                    CultureInfo.InvariantCulture,
                    $"The CRM answered {(int)response.StatusCode} to {method} {new Uri(url).AbsolutePath} with a reply the client cannot read: {ex.Message}"),
                response.StatusCode,
                said,
                ex);
        }
    }

    internal async Task SendAsync(HttpMethod method, string url, CancellationToken cancellationToken)
    {
        using var response = await SendCheckedAsync(method, url, body: null, cancellationToken).ConfigureAwait(false);
    }

    private async Task<HttpResponseMessage> SendCheckedAsync(HttpMethod method, string url, object? body, CancellationToken cancellationToken)
    {
        using var request = new HttpRequestMessage(method, url);
        request.Headers.Authorization = new("Bearer", options.HubSecret);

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

            throw new TwentyApiException(
                string.Create(
                    CultureInfo.InvariantCulture,
                    $"The CRM answered {(int)response.StatusCode} ({response.StatusCode}) to {method} {request.RequestUri!.AbsolutePath}: {said}"),
                response.StatusCode,
                said);
        }
    }
}
