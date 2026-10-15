using System.Text.Json;
using System.Text.Json.Serialization;

using HubCore.Frappe.Models;

namespace HubCore.Frappe;

/// <summary>Frappe users, through <c>/api/resource/User</c>.</summary>
public sealed class UsersClient
{
    private const string Resource = "resource/User";

    private readonly FrappeConnection connection;

    internal UsersClient(FrappeConnection connection) => this.connection = connection;

    /// <summary>Finds the user that has this email.</summary>
    /// <param name="email">The email to look for.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user, or <see langword="null"/> when none has the email, whether enabled or not.</returns>
    /// <exception cref="FrappeApiException">Frappe refused the call, or answered with a success that is not a list.</exception>
    public async Task<User?> FindByEmailAsync(string email, CancellationToken cancellationToken = default)
    {
        ArgumentException.ThrowIfNullOrEmpty(email);

        var filters = Uri.EscapeDataString(JsonSerializer.Serialize(new[] { new[] { "email", "=", email } }));
        var fields = Uri.EscapeDataString("""["name","email","enabled"]""");

        var users = await connection.SendAsync<List<User>>(
                HttpMethod.Get, connection.Url($"{Resource}?filters={filters}&fields={fields}"), body: null, cancellationToken)
            .ConfigureAwait(false);

        return users.FirstOrDefault();
    }

    /// <summary>Reads the whole user, with its Social Logins rows.</summary>
    /// <param name="name">The user's id in Frappe.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user. Fields the API user may not read, such as the roles, come back empty.</returns>
    /// <exception cref="FrappeApiException">
    /// Frappe refused the call. Status <c>404 Not Found</c> means no user has this id.
    /// </exception>
    public Task<User> GetAsync(string name, CancellationToken cancellationToken = default)
    {
        ArgumentException.ThrowIfNullOrEmpty(name);

        return connection.SendAsync<User>(
            HttpMethod.Get, connection.Url($"{Resource}/{Uri.EscapeDataString(name)}"), body: null, cancellationToken);
    }

    /// <summary>Makes the user.</summary>
    /// <param name="request">The user.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user Frappe made.</returns>
    /// <exception cref="FrappeApiException">
    /// Frappe refused the call, such as <c>409 Conflict</c> for a user with that email, or answered with a success that
    /// is not a document.
    /// </exception>
    public Task<User> CreateAsync(CreateUserRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        var body = new CreateBody
        {
            Email = request.Email,
            FirstName = request.FirstName,
            LastName = request.LastName,
            SendWelcomeEmail = request.SendWelcomeEmail,
            Roles = request.Roles.Count == 0 ? null : [.. request.Roles.Select(role => new RoleRow { Role = role })],
            SocialLogins = request.SocialLogins.Count == 0 ? null : request.SocialLogins,
        };

        return connection.SendAsync<User>(HttpMethod.Post, connection.Url(Resource), body, cancellationToken);
    }

    /// <summary>Changes the user.</summary>
    /// <param name="name">The user's id in Frappe.</param>
    /// <param name="request">What to change.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user after the change.</returns>
    /// <exception cref="FrappeApiException">
    /// Frappe refused the call. Status <c>404 Not Found</c> means no user has this id.
    /// </exception>
    public Task<User> UpdateAsync(string name, UpdateUserRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentException.ThrowIfNullOrEmpty(name);
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync<User>(
            HttpMethod.Put, connection.Url($"{Resource}/{Uri.EscapeDataString(name)}"), request, cancellationToken);
    }

    /// <summary>
    /// Adds one row to the user's Social Logins and leaves its other rows, roles and password as they are. It goes
    /// through <c>frappe.client.insert</c>, which appends the row on the site; a <c>PUT</c> with
    /// <c>social_logins</c> would replace the whole table with the rows sent.
    /// </summary>
    /// <param name="name">The user's id in Frappe.</param>
    /// <param name="login">The row to add. Frappe does not stop a second row of the same provider.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user after the change.</returns>
    /// <exception cref="FrappeApiException">
    /// Frappe refused the call. Status <c>404 Not Found</c> means no user has this id.
    /// </exception>
    public Task<User> AddSocialLoginAsync(string name, SocialLogin login, CancellationToken cancellationToken = default)
    {
        ArgumentException.ThrowIfNullOrEmpty(name);
        ArgumentNullException.ThrowIfNull(login);

        var body = new InsertBody
        {
            Doc = new SocialLoginRow { Parent = name, Provider = login.Provider, UserId = login.UserId, Username = login.Username },
        };

        return connection.CallAsync<User>(HttpMethod.Post, connection.Url("method/frappe.client.insert"), body, cancellationToken);
    }

    private sealed class CreateBody
    {
        public required string Email { get; init; }

        public required string FirstName { get; init; }

        public required string LastName { get; init; }

        public int SendWelcomeEmail { get; init; }

        [JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
        public List<RoleRow>? Roles { get; init; }

        [JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
        public IReadOnlyList<SocialLogin>? SocialLogins { get; init; }
    }

    private sealed class RoleRow
    {
        public required string Role { get; init; }
    }

    private sealed class InsertBody
    {
        public required SocialLoginRow Doc { get; init; }
    }

    private sealed class SocialLoginRow
    {
        public string Doctype { get; } = "User Social Login";

        public string Parenttype { get; } = "User";

        public required string Parent { get; init; }

        public string Parentfield { get; } = "social_logins";

        public required string Provider { get; init; }

        [JsonPropertyName("userid")]
        public string? UserId { get; init; }

        [JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
        public string? Username { get; init; }
    }
}
