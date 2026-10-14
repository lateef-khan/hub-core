namespace HubCore.Handoffs.Model;

/// <summary>How a phone number a Visitor typed is read.</summary>
public sealed class VisitorPhoneOptions
{
    /// <summary>The configuration section these are bound from.</summary>
    public const string SectionName = "VisitorPhone";

    /// <summary>The region a number without a leading <c>+</c> is read in, as an ISO 3166 code such as <c>US</c>.</summary>
    public string DefaultRegion { get; set; } = "US";
}
