namespace HubCore;

/// <summary>What <see cref="ILinkedUserStore.SaveAsync"/> did.</summary>
public enum LinkResult
{
    /// <summary>The Linked user is stored.</summary>
    Saved,

    /// <summary>Nothing stored: another Person already holds that app's user id.</summary>
    TakenByAnotherPerson,
}
