using System.Net;

using Xunit;

namespace HubCore.Tests.ErpSignIn;

/// <summary>A browser with a cookie jar, for tests of the ERP sign-in.</summary>
internal sealed class Browser(HttpClient client)
{
    private readonly Dictionary<string, string> cookies = [];

    private static CancellationToken Cancel => TestContext.Current.CancellationToken;

    public Task<HttpResponseMessage> GetAsync(string path, bool navigate)
        => SendAsync(new HttpRequestMessage(HttpMethod.Get, path), navigate ? "navigate" : "cors", fetchSite: null);

    public Task<HttpResponseMessage> PostAsync(string path, string? fetchSite)
        => SendAsync(new HttpRequestMessage(HttpMethod.Post, path), "cors", fetchSite);

    public async Task<string> TextAsync(string path)
    {
        var response = await GetAsync(path, navigate: false);
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        return await response.Content.ReadAsStringAsync(Cancel);
    }

    public async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, string fetchMode, string? fetchSite)
    {
        request.Headers.Add("Sec-Fetch-Mode", fetchMode);

        if (fetchSite is not null)
        {
            request.Headers.Add("Sec-Fetch-Site", fetchSite);
        }

        if (cookies.Count > 0)
        {
            request.Headers.Add("Cookie", string.Join("; ", cookies.Select(cookie => $"{cookie.Key}={cookie.Value}")));
        }

        var response = await client.SendAsync(request, Cancel);

        if (response.Headers.TryGetValues("Set-Cookie", out var set))
        {
            foreach (var header in set)
            {
                var pair = header.Split(';')[0].Split('=', 2);

                if (pair[1].Length == 0 || header.Contains("expires=Thu, 01 Jan 1970", StringComparison.OrdinalIgnoreCase))
                {
                    cookies.Remove(pair[0]);
                }
                else
                {
                    cookies[pair[0]] = pair[1];
                }
            }
        }

        return response;
    }

    /// <summary>Reads the query string of a redirect into a dictionary.</summary>
    public static Dictionary<string, string> Query(Uri uri)
        => uri.Query.TrimStart('?').Split('&', StringSplitOptions.RemoveEmptyEntries)
            .Select(pair => pair.Split('=', 2))
            .ToDictionary(pair => Uri.UnescapeDataString(pair[0]), pair => Uri.UnescapeDataString(pair[1].Replace('+', ' ')));
}
