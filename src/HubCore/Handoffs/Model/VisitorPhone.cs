using System.Diagnostics.CodeAnalysis;

using Microsoft.Extensions.Options;

using PhoneNumbers;

namespace HubCore.Handoffs.Model;

/// <summary>
/// Reads the phone number a Visitor typed and shows it back to people. Numbers are stored in
/// E.164 form (<c>+12015550123</c>) and shown in international form (<c>+1 201-555-0123</c>).
/// A number without a country code is read in <see cref="VisitorPhoneOptions.DefaultRegion"/>.
/// </summary>
internal sealed class VisitorPhone(IOptions<VisitorPhoneOptions> options)
{
    private static readonly PhoneNumberUtil Numbers = PhoneNumberUtil.GetInstance();

    /// <summary>Reads a number as the Visitor typed it.</summary>
    /// <param name="input">The text, in any common layout.</param>
    /// <param name="e164">The number in E.164 form, when it could be read.</param>
    /// <returns>Whether the text is a valid phone number.</returns>
    public bool TryRead(string? input, [NotNullWhen(true)] out string? e164)
    {
        e164 = null;

        if (string.IsNullOrWhiteSpace(input))
        {
            return false;
        }

        PhoneNumber number;

        try
        {
            number = Numbers.Parse(input, options.Value.DefaultRegion);
        }
        catch (NumberParseException)
        {
            return false;
        }

        if (!Numbers.IsValidNumber(number))
        {
            return false;
        }

        e164 = Numbers.Format(number, PhoneNumberFormat.E164);
        return true;
    }

    /// <summary>The number as people read it.</summary>
    /// <param name="e164">A number <see cref="TryRead"/> gave back.</param>
    /// <returns>The international form, or the text unchanged when it cannot be read.</returns>
    public string Display(string e164)
    {
        ArgumentNullException.ThrowIfNull(e164);

        try
        {
            return Numbers.Format(Numbers.Parse(e164, options.Value.DefaultRegion), PhoneNumberFormat.INTERNATIONAL);
        }
        catch (NumberParseException)
        {
            return e164;
        }
    }
}
