using System.Text.Json;
using System.Text.Json.Serialization;

using HubCore.ErpNext.Models;

namespace HubCore.ErpNext;

/// <summary>ERPNext users, through <c>/api/resource/User</c>.</summary>
public sealed class UsersClient
{
    private const string Resource = "resource/User";

    private readonly ErpNextConnection connection;

    internal UsersClient(ErpNextConnection connection) => this.connection = connection;

    /// <summary>Finds the user that has this email.</summary>
    /// <param name="email">The email to look for.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user, or <see langword="null"/> when none has the email, whether enabled or not.</returns>
    /// <exception cref="ErpNextApiException">ERPNext refused the call, or answered with a success that is not a list.</exception>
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

    /// <summary>Makes the user.</summary>
    /// <param name="request">The user.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user ERPNext made.</returns>
    /// <exception cref="ErpNextApiException">
    /// ERPNext refused the call, such as <c>409 Conflict</c> for a user with that email, or answered with a success that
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
        };

        return connection.SendAsync<User>(HttpMethod.Post, connection.Url(Resource), body, cancellationToken);
    }

    /// <summary>Changes the user.</summary>
    /// <param name="name">The user's id in ERPNext.</param>
    /// <param name="request">What to change.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user after the change.</returns>
    /// <exception cref="ErpNextApiException">
    /// ERPNext refused the call. Status <c>404 Not Found</c> means no user has this id.
    /// </exception>
    public Task<User> UpdateAsync(string name, UpdateUserRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentException.ThrowIfNullOrEmpty(name);
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync<User>(
            HttpMethod.Put, connection.Url($"{Resource}/{Uri.EscapeDataString(name)}"), request, cancellationToken);
    }

    private sealed class CreateBody
    {
        public required string Email { get; init; }

        public required string FirstName { get; init; }

        public required string LastName { get; init; }

        public int SendWelcomeEmail { get; init; }

        [JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
        public List<RoleRow>? Roles { get; init; }
    }

    private sealed class RoleRow
    {
        public required string Role { get; init; }
    }
}
