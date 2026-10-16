using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace HubCore.ErpSignIn;

/// <summary>One ERP user, as the Hub needs it.</summary>
/// <param name="PersonId">The UUID in the user's <c>frappe</c> Social Logins row: the ID token's <c>sub</c>.</param>
/// <param name="Name">The user's name in the ERP, which is its email.</param>
/// <param name="FullName">The user's display name.</param>
/// <param name="Email">The user's email.</param>
/// <param name="Enabled">Whether the user is turned on.</param>
/// <param name="Roles">The ERP roles the user holds.</param>
public sealed record ErpUser(Guid PersonId, string Name, string FullName, string Email, bool Enabled, IReadOnlyList<string> Roles);

/// <summary>Reads users from the ERP's REST API, as the Hub's API user.</summary>
public sealed class ErpUsers
{
    private readonly HttpClient http;

    /// <summary>Makes the reader. The host gets one from <c>AddErpSignIn</c>.</summary>
    /// <param name="http">A client whose base address is the ERP and which sends the API key.</param>
    public ErpUsers(HttpClient http) => this.http = http;

    /// <summary>Finds the user whose Person id is <paramref name="personId"/>.</summary>
    /// <param name="personId">The Person id: the UUID in the user's <c>frappe</c> Social Logins row.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user, or <see langword="null"/> when none has the id, or the ERP holds two (a broken ERP; none is picked).</returns>
    public async Task<ErpUser?> FindByPersonIdAsync(Guid personId, CancellationToken cancellationToken = default)
    {
        string[][] filters =
        [
            ["User Social Login", "provider", "=", "frappe"],
            ["User Social Login", "userid", "=", personId.ToString()],
        ];
        var url = "api/resource/User?limit_page_length=2&fields=" + Uri.EscapeDataString("[\"name\"]")
            + "&filters=" + Uri.EscapeDataString(JsonSerializer.Serialize(filters));

        var list = await http.GetFromJsonAsync<Envelope<List<NameRow>>>(url, cancellationToken).ConfigureAwait(false);

        return list?.Data is [var only] ? await GetAsync(only.Name, cancellationToken).ConfigureAwait(false) : null;
    }

    /// <summary>Reads the user named <paramref name="name"/>.</summary>
    /// <param name="name">The user's name in the ERP, which is its email.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user, or <see langword="null"/> when there is none or it has no Person id.</returns>
    public async Task<ErpUser?> GetAsync(string name, CancellationToken cancellationToken = default)
    {
        ArgumentException.ThrowIfNullOrEmpty(name);

        using var response = await http.GetAsync("api/resource/User/" + Uri.EscapeDataString(name), cancellationToken).ConfigureAwait(false);

        if (response.StatusCode == HttpStatusCode.NotFound)
        {
            return null;
        }

        response.EnsureSuccessStatusCode();

        var doc = (await response.Content.ReadFromJsonAsync<Envelope<UserDoc>>(cancellationToken).ConfigureAwait(false))?.Data;
        var personId = doc?.SocialLogins.FirstOrDefault(row => row.Provider == "frappe")?.UserId;

        if (doc is null || !Guid.TryParse(personId, out var id))
        {
            return null;
        }

        return new ErpUser(id, doc.Name, doc.FullName ?? doc.Name, doc.Email ?? doc.Name, doc.Enabled == 1, [.. doc.Roles.Select(row => row.Role)]);
    }

    private sealed record Envelope<T>([property: JsonPropertyName("data")] T? Data);

    private sealed record NameRow([property: JsonPropertyName("name")] string Name);

    private sealed record UserDoc(
        [property: JsonPropertyName("name")] string Name,
        [property: JsonPropertyName("full_name")] string? FullName,
        [property: JsonPropertyName("email")] string? Email,
        [property: JsonPropertyName("enabled")] int Enabled,
        [property: JsonPropertyName("roles")] List<RoleRow> Roles,
        [property: JsonPropertyName("social_logins")] List<SocialLoginRow> SocialLogins);

    private sealed record RoleRow([property: JsonPropertyName("role")] string Role);

    private sealed record SocialLoginRow(
        [property: JsonPropertyName("provider")] string Provider,
        [property: JsonPropertyName("userid")] string? UserId);
}
