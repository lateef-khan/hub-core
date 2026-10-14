using HubCore.Twenty.SignIn.Models;

namespace HubCore.Twenty.SignIn;

/// <summary>CRM users, through the sign-in add-on.</summary>
public sealed class UsersClient
{
    private readonly TwentyConnection connection;

    internal UsersClient(TwentyConnection connection) => this.connection = connection;

    /// <summary>
    /// Makes the user, or returns the CRM user that already has this email. The add-on adopts that
    /// user and leaves its password and role as they are.
    /// </summary>
    /// <param name="request">The user.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user.</returns>
    /// <exception cref="TwentyApiException">
    /// The CRM refused the call, or answered with a success that is not the add-on's <c>{"id"}</c>.
    /// </exception>
    public Task<User> CreateAsync(CreateUserRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync<User>(HttpMethod.Post, connection.Url("users"), request, cancellationToken);
    }

    /// <summary>Removes the member from the workspace. Their records keep existing with no owner.</summary>
    /// <param name="userId">The user's id in the CRM.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>A task that ends when the CRM has removed the user.</returns>
    /// <exception cref="TwentyApiException">
    /// The CRM refused the call. Status <c>409 Conflict</c> means the member is the workspace's last admin.
    /// </exception>
    public Task DeleteAsync(string userId, CancellationToken cancellationToken = default)
    {
        ArgumentException.ThrowIfNullOrEmpty(userId);

        return connection.SendAsync(HttpMethod.Delete, connection.Url($"users/{Uri.EscapeDataString(userId)}"), cancellationToken);
    }
}
