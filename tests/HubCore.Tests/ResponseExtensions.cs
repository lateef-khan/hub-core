using System.Text.Json;

using Xunit;

namespace HubCore.Tests;

internal static class ResponseExtensions
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    public static async Task<T> ReadAsync<T>(this HttpResponseMessage response)
    {
        var body = await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken);
        return JsonSerializer.Deserialize<T>(body, Json)
            ?? throw new InvalidOperationException($"The response body was JSON null: {body}");
    }
}
