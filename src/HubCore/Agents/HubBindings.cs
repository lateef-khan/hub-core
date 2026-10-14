namespace HubCore.Agents;

/// <summary>
/// The <c>binds:</c> names an Agent's document gives the tools <c>UseHubTools</c> binds. A document names only the
/// bindings its Agents use.
/// </summary>
public static class HubBindings
{
    /// <summary>The Agent's door into the handoff to staff.</summary>
    public const string RequestHuman = "RequestHuman";

    /// <summary>The check of the office hours.</summary>
    public const string BusinessHours = "BusinessHours";

    /// <summary>The read of the phone and email the Visitor gave before.</summary>
    public const string KnownContact = "KnownContact";

    /// <summary>The check of a phone and email.</summary>
    public const string CheckContact = "CheckContact";

    /// <summary>The list of Desk teams.</summary>
    public const string ListTeams = "ListTeams";

    /// <summary>The list of Desk contact fields.</summary>
    public const string ListContactFields = "ListContactFields";

    /// <summary>The phone Agent's end of a call.</summary>
    public const string EndCall = "EndCall";

    /// <summary>The phone Agent's transfer of a call to staff.</summary>
    public const string TransferToStaff = "TransferToStaff";
}
