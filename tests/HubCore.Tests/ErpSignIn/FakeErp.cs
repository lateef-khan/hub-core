using System.Net;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;

using Microsoft.IdentityModel.JsonWebTokens;
using Microsoft.IdentityModel.Tokens;

namespace HubCore.Tests.ErpSignIn;

/// <summary>
/// A stand-in for a Frappe site: its OpenID Connect discovery, its token endpoint (which signs the ID token HS256 with the
/// client secret, as Frappe does), and the <c>User</c> REST resource. It keeps what it was asked.
/// </summary>
internal sealed class FakeErp(string authority, string clientId, string clientSecret) : HttpMessageHandler
{
    /// <summary>The Person id the next ID token carries as <c>sub</c>.</summary>
    public string Sub { get; set; } = Guid.NewGuid().ToString();

    /// <summary>The email the next ID token carries.</summary>
    public string Email { get; set; } = "bob@example.test";

    /// <summary>The nonce the next ID token carries; the test copies it from the authorize redirect.</summary>
    public string? Nonce { get; set; }

    /// <summary>When set, every call answers 403, which the client does not retry.</summary>
    public bool Down { get; set; }

    /// <summary>The ERP users the REST resource knows, by name.</summary>
    public List<ErpUserDoc> Users { get; } = [];

    /// <summary>The form of each token request.</summary>
    public List<Dictionary<string, string>> TokenRequests { get; } = [];

    /// <summary>The path and query of each User REST call, with its <c>Authorization</c> header.</summary>
    public List<(string Url, string? Authorization)> UserCalls { get; } = [];

    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
    {
        var path = request.RequestUri!.AbsolutePath;

        if (Down)
        {
            return new HttpResponseMessage(HttpStatusCode.Forbidden);
        }

        if (path == "/.well-known/openid-configuration")
        {
            return Json(new Dictionary<string, object>
            {
                ["issuer"] = authority,
                ["authorization_endpoint"] = authority + "/api/method/frappe.integrations.oauth2.authorize",
                ["token_endpoint"] = authority + "/api/method/frappe.integrations.oauth2.get_token",
                ["userinfo_endpoint"] = authority + "/api/method/frappe.integrations.oauth2.openid_profile",
                ["response_types_supported"] = new List<string> { "code" },
                ["subject_types_supported"] = new List<string> { "public" },
                ["id_token_signing_alg_values_supported"] = new List<string> { "HS256" },
            });
        }

        if (path == "/api/method/frappe.integrations.oauth2.get_token")
        {
            var form = (await request.Content!.ReadAsStringAsync(cancellationToken))
                .Split('&', StringSplitOptions.RemoveEmptyEntries)
                .Select(pair => pair.Split('=', 2))
                .ToDictionary(pair => Uri.UnescapeDataString(pair[0]), pair => Uri.UnescapeDataString(pair[1].Replace('+', ' ')));
            TokenRequests.Add(form);

            return Json(new { access_token = "access", token_type = "Bearer", expires_in = 3600, id_token = IdToken() });
        }

        if (path.StartsWith("/api/resource/User", StringComparison.Ordinal))
        {
            UserCalls.Add((request.RequestUri.PathAndQuery, request.Headers.Authorization?.ToString()));

            return path == "/api/resource/User" ? FindByPersonId(request.RequestUri.Query) : GetUser(Uri.UnescapeDataString(path["/api/resource/User/".Length..]));
        }

        return new HttpResponseMessage(HttpStatusCode.NotFound);
    }

    private string IdToken()
    {
        var key = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(clientSecret));

        return new JsonWebTokenHandler().CreateToken(new SecurityTokenDescriptor
        {
            Issuer = authority,
            Audience = clientId,
            Expires = DateTime.UtcNow.AddHours(1),
            Claims = new Dictionary<string, object> { ["sub"] = Sub, ["email"] = Email, ["nonce"] = Nonce! },
            SigningCredentials = new SigningCredentials(key, SecurityAlgorithms.HmacSha256),
        });
    }

    private HttpResponseMessage FindByPersonId(string query)
    {
        var filters = JsonSerializer.Deserialize<string[][]>(Uri.UnescapeDataString(query.Split("filters=")[1].Split('&')[0]))!;
        var personId = filters.Single(filter => filter[1] == "userid")[3];
        var found = Users.Where(user => user.PersonIds.Contains(personId)).Select(user => new { name = user.Name }).ToList();

        return Json(new { data = found.Take(2) });
    }

    private HttpResponseMessage GetUser(string name)
        => Users.FirstOrDefault(user => user.Name == name) is { } user
            ? Json(new
            {
                data = new
                {
                    name = user.Name,
                    full_name = user.FullName,
                    email = user.Name,
                    enabled = user.Enabled ? 1 : 0,
                    roles = user.Roles.Select(role => new { role }),
                    social_logins = user.PersonIds.Select(id => new { provider = "frappe", userid = id }),
                },
            })
            : new HttpResponseMessage(HttpStatusCode.NotFound);

    private static HttpResponseMessage Json(object body) => new(HttpStatusCode.OK) { Content = JsonContent.Create(body) };

    /// <summary>One user of the fake ERP.</summary>
    internal sealed record ErpUserDoc(string Name, string FullName, bool Enabled, string[] Roles, params string[] PersonIds);
}
