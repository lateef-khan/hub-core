using System.Security.Claims;
using System.Text.Encodings.Web;

using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;

namespace HubCore.TestKit.Fakes;

/// <summary>
/// A sign-in that only exists in tests: every request is signed in as one fixed principal, a Person or
/// a Visitor, or as nobody.
/// </summary>
public static class FakeAuth
{
    /// <summary>The scheme's name, and the authentication type of a Person it signs in.</summary>
    public const string Scheme = "Fake";

    /// <summary>A signed-in Person's principal.</summary>
    /// <param name="id">The Person's id.</param>
    /// <param name="email">The Person's email, when the sign-in carries one.</param>
    /// <param name="name">The Person's display name, when the sign-in carries one.</param>
    /// <returns>The principal.</returns>
    public static ClaimsPrincipal Person(string id, string? email = null, string? name = null)
    {
        var claims = new List<Claim> { new(ClaimTypes.NameIdentifier, id) };

        if (email is not null)
        {
            claims.Add(new Claim(ClaimTypes.Email, email));
        }

        if (name is not null)
        {
            claims.Add(new Claim(ClaimTypes.Name, name));
        }

        return WithClaims([.. claims]);
    }

    /// <summary>A principal signed in with exactly these claims.</summary>
    /// <param name="claims">The claims.</param>
    /// <returns>The principal.</returns>
    public static ClaimsPrincipal WithClaims(params Claim[] claims)
        => new(new ClaimsIdentity(claims, Scheme, ClaimTypes.Name, ClaimTypes.Role));

    /// <summary>A Visitor's principal.</summary>
    /// <param name="visitorKey">The Visitor's key.</param>
    /// <returns>The principal.</returns>
    public static ClaimsPrincipal Visitor(string visitorKey) => VisitorIdentity.Create(visitorKey);

    /// <summary>Makes the fake scheme the default one, signing every request in as <paramref name="caller"/>.</summary>
    /// <param name="services">The test host's services.</param>
    /// <param name="caller">Who every request is, or <see langword="null"/> for an anonymous request.</param>
    /// <returns>The authentication builder.</returns>
    public static AuthenticationBuilder AddFakeAuth(this IServiceCollection services, ClaimsPrincipal? caller)
        => services
            .AddAuthentication(Scheme)
            .AddScheme<FakeAuthOptions, FakeAuthHandler>(Scheme, options => options.Caller = caller);

    /// <summary>Makes the fake scheme the default one, signing each request in as whoever <paramref name="callerOf"/> says.</summary>
    /// <param name="services">The test host's services.</param>
    /// <param name="callerOf">Reads who a request is, or <see langword="null"/> for an anonymous request.</param>
    /// <returns>The authentication builder.</returns>
    public static AuthenticationBuilder AddFakeAuth(this IServiceCollection services, Func<HttpRequest, ClaimsPrincipal?> callerOf)
        => services
            .AddAuthentication(Scheme)
            .AddScheme<FakeAuthOptions, FakeAuthHandler>(Scheme, options => options.CallerOf = callerOf);
}

/// <summary>The fake scheme's options.</summary>
public sealed class FakeAuthOptions : AuthenticationSchemeOptions
{
    /// <summary>Who every request is, or <see langword="null"/> for an anonymous request.</summary>
    public ClaimsPrincipal? Caller { get; set; }

    /// <summary>Reads who each request is; when set it is used in place of <see cref="Caller"/>.</summary>
    public Func<HttpRequest, ClaimsPrincipal?>? CallerOf { get; set; }
}

/// <summary>Signs every request in as <see cref="FakeAuthOptions.Caller"/>.</summary>
/// <param name="options">The scheme's options.</param>
/// <param name="logger">The logger factory.</param>
/// <param name="encoder">The URL encoder.</param>
public sealed class FakeAuthHandler(IOptionsMonitor<FakeAuthOptions> options, ILoggerFactory logger, UrlEncoder encoder)
    : AuthenticationHandler<FakeAuthOptions>(options, logger, encoder)
{
    /// <inheritdoc />
    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
        => Task.FromResult((Options.CallerOf is { } callerOf ? callerOf(Request) : Options.Caller) is { } caller
            ? AuthenticateResult.Success(new AuthenticationTicket(caller, Scheme.Name))
            : AuthenticateResult.NoResult());
}
