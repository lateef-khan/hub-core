using HubCore.Calls;

using Xunit;

namespace HubCore.Tests.Calls;

public sealed class PhoneTransferOptionsTests
{
    [Theory]
    [InlineData("8610", "tel:8610")]
    [InlineData(" tel:8610 ", "tel:8610")]
    [InlineData("sip:desk@pbx.example", "sip:desk@pbx.example")]
    public void ATestTargetIsATelOrSipUriOrBareDigits(string target, string line)
    {
        Assert.Equal(new Uri(line), new PhoneTransferOptions { TestTarget = target }.LineFor("sales"));
    }

    // A department value the phone system cannot dial is never sent: the caller is asked to call again instead.
    [Theory]
    [InlineData("11 01")]
    [InlineData("ext-1101")]
    public void ADepartmentThatIsNoExtensionHasNoLine(string extension)
    {
        var options = new PhoneTransferOptions();
        options.Departments["sales"] = extension;

        Assert.Null(options.LineFor("sales"));
    }

    [Theory]
    [InlineData("sales", "sales")]
    [InlineData("SALES", "sales")]
    [InlineData("warranty", "operator")]
    [InlineData(null, "operator")]
    public void TheDepartmentIsTheListedOneSpelledAsTheListHasItElseTheOperator(string? asked, string department)
    {
        var options = new PhoneTransferOptions();
        options.Departments["sales"] = "1101";
        options.Departments["operator"] = "1107";

        Assert.Equal(department, options.DepartmentFor(asked));
    }
}
