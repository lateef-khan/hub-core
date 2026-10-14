using System.Net.Http.Json;
using System.Text.Json;

using HubCore.PublicChat;

using Xunit;

namespace HubCore.Tests.PublicChat;

/// <summary>One widget, sending the key it keeps in the browser, or one sending none at all.</summary>
internal sealed class VisitorCaller(HttpClient client, string? visitorKey, string? header = null)
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    public Task<HttpResponseMessage> GetAsync(string url) => SendAsync(HttpMethod.Get, url, body: null);

    public Task<HttpResponseMessage> PostAsync(string url, object? body = null) => SendAsync(HttpMethod.Post, url, body);

    public Task<HttpResponseMessage> PatchAsync(string url, object body) => SendAsync(HttpMethod.Patch, url, body);

    /// <summary>Reads a route that must succeed, as the record it answers with.</summary>
    public async Task<T> ReadAsync<T>(string url)
    {
        var response = await GetAsync(url);
        response.EnsureSuccessStatusCode();
        return await response.ReadAsync<T>();
    }

    private Task<HttpResponseMessage> SendAsync(HttpMethod method, string url, object? body)
    {
        var request = new HttpRequestMessage(method, url);

        if (visitorKey is not null)
        {
            request.Headers.TryAddWithoutValidation(header ?? new PublicChatOptions().VisitorHeader, visitorKey);
        }

        if (body is not null)
        {
            request.Content = JsonContent.Create(body, options: Json);
        }

        return client.SendAsync(request, TestContext.Current.CancellationToken);
    }
}
