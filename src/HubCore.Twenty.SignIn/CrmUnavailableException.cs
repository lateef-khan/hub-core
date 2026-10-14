namespace HubCore.Twenty.SignIn;

/// <summary>
/// A CRM call failed: connection refused, a timeout, an error status, or a reply that is not the
/// add-on's. <see cref="NotSetUp"/> makes the one case where <see cref="TwentySignInOptions.BaseUrl"/> is empty.
/// </summary>
public sealed class CrmUnavailableException : Exception
{
    /// <summary>Makes the exception for a failed call.</summary>
    /// <param name="inner">What went wrong, when something was thrown.</param>
    public CrmUnavailableException(Exception? inner = null)
        : base("CRM did not answer.", inner)
    {
    }

    private CrmUnavailableException(string message)
        : base(message)
    {
    }

    /// <summary>Makes the exception for an empty <see cref="TwentySignInOptions.BaseUrl"/>.</summary>
    /// <returns>The exception.</returns>
    public static CrmUnavailableException NotSetUp() => new("CRM is not set up yet.");
}
