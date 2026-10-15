using System.Security.Claims;

using HubCore.TestKit.Fakes;

using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

using Xunit;

namespace HubCore.Tests.Threads;

/// <summary>
/// The test server both thread suites run against: the fake sign-in, which signs each request in as whoever its
/// <see cref="CallerHeader"/> names, and nothing else.
/// </summary>
internal static class ThreadTestHost
{
    /// <summary>The header a test names its caller in: <c>person:{id}</c>, <c>visitor:{key}</c>, or none for nobody.</summary>
    public const string CallerHeader = "X-Test-Caller";

    private const string PersonPrefix = "person:";
    private const string VisitorPrefix = "visitor:";

    /// <summary>Starts a test server with the fake sign-in in front of it.</summary>
    /// <param name="services">What the suite under test needs registering.</param>
    /// <param name="pipeline">The suite's own middleware and routes; call <c>UseAuthentication</c> in it.</param>
    /// <returns>The started host.</returns>
    public static Task<IHost> StartAsync(Action<IServiceCollection> services, Action<IApplicationBuilder> pipeline)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(pipeline);

        return new HostBuilder()
            .ConfigureWebHost(web => web
                .UseTestServer()
                .ConfigureServices(collection =>
                {
                    collection.AddFakeAuth(CallerOf);
                    collection.AddRouting();

                    services(collection);
                })
                .Configure(pipeline))
            .StartAsync(TestContext.Current.CancellationToken);
    }

    /// <summary>Names a Person in the header.</summary>
    public static string PersonHeader(string id) => PersonPrefix + id;

    /// <summary>Names a Visitor in the header.</summary>
    public static string VisitorHeader(string key) => VisitorPrefix + key;

    /// <summary>Signs a request in as whoever its <see cref="CallerHeader"/> names.</summary>
    public static ClaimsPrincipal? CallerOf(HttpRequest request)
    {
        var who = request.Headers[CallerHeader].ToString();

        if (who.StartsWith(PersonPrefix, StringComparison.Ordinal))
        {
            return FakeAuth.Person(who[PersonPrefix.Length..]);
        }

        return who.StartsWith(VisitorPrefix, StringComparison.Ordinal)
            ? FakeAuth.Visitor(who[VisitorPrefix.Length..])
            : null;
    }
}
