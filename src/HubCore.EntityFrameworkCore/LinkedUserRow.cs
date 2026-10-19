namespace HubCore.EntityFrameworkCore;

/// <summary>A Linked user as the table keeps it: the row behind <see cref="EfLinkedUserStore{TContext}"/>.</summary>
internal sealed class LinkedUserRow
{
    /// <summary>The Person's id.</summary>
    public Guid UserId { get; set; }

    /// <summary>The outside app, such as <c>desk</c> or a Linked app's id.</summary>
    public required string App { get; set; }

    /// <summary>The user's id inside that app.</summary>
    public required string ExternalId { get; set; }

    /// <summary>Whether every setup step in that app is done.</summary>
    public bool Ready { get; set; }
}
