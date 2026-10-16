using System.Security.Cryptography;

using HubCore.Chatwoot;
using HubCore.Chatwoot.Models;

using Microsoft.Extensions.Options;

namespace HubCore.Desk;

/// <summary>
/// Desk users: made and put in the account and the inbox by the Platform App and an administrator, each with its own
/// token.
/// </summary>
internal sealed class DeskUsers(
    [FromKeyedServices(DeskIdentities.Admin)] ChatwootClient admin,
    [FromKeyedServices(DeskIdentities.Platform)] ChatwootClient platform,
    IOptions<DeskOptions> desk)
{
    /// <summary>Whether the user is a member of the account, as an agent or an administrator.</summary>
    /// <param name="userId">The Desk user's id.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    public async Task<bool> IsInAccountAsync(int userId, CancellationToken cancellationToken)
        => (await MembersAsync(cancellationToken).ConfigureAwait(false)).Contains(userId);

    /// <summary>The ids of the account's members, agents and administrators.</summary>
    /// <param name="cancellationToken">Cancels the read.</param>
    public async Task<IReadOnlyList<int>> MembersAsync(CancellationToken cancellationToken)
        => [.. (await admin.Agents.ListAsync(cancellationToken).ConfigureAwait(false)).Select(agent => agent.Id)];

    /// <summary>
    /// Makes the user, or returns the Desk user that already has this email: Chatwoot adopts that user and leaves its
    /// password as it is.
    /// </summary>
    /// <param name="name">The Person's name.</param>
    /// <param name="email">The Person's email.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The Desk user's id.</returns>
    public async Task<int> CreateUserAsync(string name, string email, CancellationToken cancellationToken)
    {
        var user = await platform.Platform.Users.CreateAsync(
                new CreateUserRequest
                {
                    Name = name,
                    Email = email,

                    // Nobody keeps it: the Person only ever signs in through the one-time link.
                    Password = Convert.ToBase64String(RandomNumberGenerator.GetBytes(32)) + "aA1!",
                },
                cancellationToken)
            .ConfigureAwait(false);

        return user.Id;
    }

    /// <summary>
    /// Puts the user in the account as an agent. Chatwoot sets the role on every call, so calling it on a member turns
    /// an administrator into an agent: call it only for a user that is not in the account.
    /// </summary>
    /// <param name="userId">The Desk user's id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    public Task JoinAccountAsync(int userId, CancellationToken cancellationToken)
        => platform.Platform.AccountUsers.CreateAsync(new CreateAccountUserRequest { UserId = userId, Role = AccountRole.Agent }, cancellationToken);

    /// <summary>
    /// Takes the user out of the account. Chatwoot unassigns their conversations and drops their inbox memberships. The user
    /// itself stays in the Desk, and <see cref="JoinAccountAsync"/> puts them back.
    /// </summary>
    /// <param name="userId">The Desk user's id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    public Task LeaveAccountAsync(int userId, CancellationToken cancellationToken)
        => platform.Platform.AccountUsers.DeleteAsync(new DeleteAccountUserRequest { UserId = userId }, cancellationToken);

    /// <summary>
    /// Adds the user to the Hub's Chat inbox and its Phone inbox, and keeps their other members. A Phone inbox that is
    /// not set is left out.
    /// </summary>
    /// <param name="userId">The Desk user's id.</param>
    /// <param name="cancellationToken">Cancels the calls.</param>
    public async Task JoinInboxAsync(int userId, CancellationToken cancellationToken)
    {
        await admin.InboxMembers.AddAsync(new AddInboxMembersRequest { InboxId = desk.Value.InboxId, UserIds = [userId] }, cancellationToken)
            .ConfigureAwait(false);

        if (desk.Value.PhoneInboxId > 0)
        {
            await admin.InboxMembers.AddAsync(new AddInboxMembersRequest { InboxId = desk.Value.PhoneInboxId, UserIds = [userId] }, cancellationToken)
                .ConfigureAwait(false);
        }
    }

    /// <summary>A one-time link that signs the user in to the Desk.</summary>
    /// <param name="userId">The Desk user's id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The link.</returns>
    public async Task<Uri> SignInLinkAsync(int userId, CancellationToken cancellationToken)
    {
        var link = await platform.Platform.Users.LoginAsync(userId, cancellationToken).ConfigureAwait(false);

        return Uri.TryCreate(link.Url, UriKind.Absolute, out var url)
            ? url
            : throw new InvalidOperationException($"The Desk gave no sign-in link for user {userId}.");
    }
}
