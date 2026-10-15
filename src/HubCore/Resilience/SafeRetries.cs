using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Http.Resilience;

namespace HubCore.Resilience;

internal static class SafeRetries
{
    /// <summary>
    /// Adds the standard resilience handler (timeouts, a circuit breaker, retries) to an outgoing client, with retries
    /// for safe calls only. A timeout or an open circuit surfaces as an <see cref="HttpRequestException"/>. A POST that timed out may have reached the server, so a retry could do its work twice.
    /// </summary>
    public static IHttpClientBuilder AddSafeRetries(this IHttpClientBuilder client)
    {
        client.Services.TryAddTransient<ResilienceFailureHandler>();
        client.AddHttpMessageHandler<ResilienceFailureHandler>();
        client.AddStandardResilienceHandler(options => options.Retry.DisableForUnsafeHttpMethods());

        return client;
    }
}
