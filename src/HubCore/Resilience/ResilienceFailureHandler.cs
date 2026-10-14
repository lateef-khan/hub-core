using Polly;
using Polly.CircuitBreaker;
using Polly.Timeout;

namespace HubCore.Resilience;

/// <summary>
/// Sits outside the resilience handler and turns its timeout and open-circuit exceptions into
/// <see cref="HttpRequestException"/>, which is what callers of an outgoing client already catch.
/// </summary>
internal sealed class ResilienceFailureHandler : DelegatingHandler
{
    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
    {
        try
        {
            return await base.SendAsync(request, cancellationToken);
        }
        catch (ExecutionRejectedException rejected) when (!cancellationToken.IsCancellationRequested)
        {
            throw new HttpRequestException(Describe(request, rejected), rejected);
        }
    }

    private static string Describe(HttpRequestMessage request, ExecutionRejectedException rejected)
    {
        var call = $"{request.Method} {request.RequestUri?.GetLeftPart(UriPartial.Path)}";

        return rejected switch
        {
            TimeoutRejectedException => $"{call} timed out.",
            BrokenCircuitException => $"{call} was not sent: the circuit is open after repeated failures.",
            _ => $"{call} was rejected by the resilience policy.",
        };
    }
}
