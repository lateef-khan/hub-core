namespace HubCore.Calls;

/// <summary>Who puts a transfer through.</summary>
public enum PhoneTransferVia
{
    /// <summary>The host's Phone System does, through <c>IPhoneSystem.TransferAsync</c>.</summary>
    Host,

    /// <summary>The AI session does, with a SIP REFER that the phone bridge passes on. Hub Core registers no transfer handler.</summary>
    Refer,
}

/// <summary>Where the Agent puts a phone call through to when a caller asks for a person, bound from <see cref="SectionName"/>.</summary>
public sealed class PhoneTransferOptions
{
    /// <summary>The configuration section these are bound from.</summary>
    public const string SectionName = "PhoneTransfer";

    /// <summary>
    /// Who puts a transfer through. <see cref="PhoneTransferVia.Host"/>, the default, hands it to the host's Phone System.
    /// <see cref="PhoneTransferVia.Refer"/> leaves it to AgentCore's SIP REFER from the AI session.
    /// </summary>
    public PhoneTransferVia Via { get; set; }

    /// <summary>
    /// With <see cref="PhoneTransferVia.Refer"/>, the SIP domain of the phone system. While set, a transfer target is
    /// <c>sip:&lt;digits&gt;@&lt;ReferDomain&gt;</c>, a SIP URI whose user part is the digits, instead of <c>tel:&lt;digits&gt;</c>.
    /// Ignored with <see cref="PhoneTransferVia.Host"/>.
    /// </summary>
    public string? ReferDomain { get; set; }

    /// <summary>The department a transfer goes to when the Agent names none, or one that is not listed.</summary>
    public const string Fallback = "operator";

    /// <summary>
    /// Each department's extension, keyed as the Agent's <c>transfer_to_staff</c> binding names departments. Empty
    /// transfers nobody: the Agent asks the caller to call again in office hours.
    /// </summary>
    public Dictionary<string, string> Departments { get; } = new(StringComparer.OrdinalIgnoreCase);

    /// <summary>
    /// For testing: while set, every transfer goes to this line whatever department the Agent picked. Bare digits read
    /// as a department's extension does: <c>tel:</c>, or a SIP URI at <see cref="ReferDomain"/> with <see cref="PhoneTransferVia.Refer"/>.
    /// </summary>
    public string? TestTarget { get; set; }

    /// <summary>The department a transfer goes to: the one the Agent named when it is listed, else <see cref="Fallback"/>.</summary>
    /// <param name="department">The department the Agent named, or <see langword="null"/>.</param>
    /// <returns>The department's key, spelled as the list has it.</returns>
    public string DepartmentFor(string? department)
        => department is not null && Departments.Keys.FirstOrDefault(key => string.Equals(key, department, StringComparison.OrdinalIgnoreCase)) is { } listed
            ? listed
            : Fallback;

    /// <summary>The line a department's calls are put through to.</summary>
    /// <param name="department">The department, or <see langword="null"/> for the operator.</param>
    /// <returns>The line, or <see langword="null"/> when none can be dialed.</returns>
    public Uri? LineFor(string? department)
    {
        if (!string.IsNullOrWhiteSpace(TestTarget))
        {
            var test = TestTarget.Trim();
            return IsDialable(test) ? Dial(test) : Uri.TryCreate(test, UriKind.Absolute, out var uri) ? uri : null;
        }

        var extension = (department is not null ? Departments.GetValueOrDefault(department) : null)
            ?? Departments.GetValueOrDefault(Fallback);

        return extension is not null && IsDialable(extension.Trim()) ? Dial(extension.Trim()) : null;
    }

    private Uri Dial(string digits)
        => Via == PhoneTransferVia.Refer && !string.IsNullOrWhiteSpace(ReferDomain)
            ? new Uri($"sip:{digits}@{ReferDomain.Trim()}")
            : new Uri($"tel:{digits}");

    /// <summary>Whether a value is an extension the phone system can dial: digits, <c>*</c>, and <c>#</c>.</summary>
    /// <param name="value">The value.</param>
    /// <returns><see langword="true"/> when it can be dialed.</returns>
    public static bool IsDialable(string value)
        => !string.IsNullOrEmpty(value) && value.All(c => char.IsAsciiDigit(c) || c is '*' or '#');
}
