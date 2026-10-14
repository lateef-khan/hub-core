using HubCore.Desk;

using Xunit;

namespace HubCore.Tests.Desk;

/// <summary>
/// The name a member of staff goes by in front of a Visitor. Chatwoot's <c>available_name</c> is
/// the display name when one is set and the account name when not
/// (<c>UserAttributeHelpers#available_name</c>, 4.18.0).
/// </summary>
public sealed class StaffNameTests
{
    [Theory]
    [InlineData("Matthew Hsu", "Matthew Hsu", "Matthew")]
    [InlineData("Matthew Hsu", "Matt", "Matt")]
    [InlineData("Matthew Hsu", null, "Matthew")]
    [InlineData("  Matthew   Hsu ", "  Matthew   Hsu ", "Matthew")]
    [InlineData("Dana", "Dana", "Dana")]
    [InlineData("", "", null)]
    [InlineData(null, null, null)]
    public void ADisplayNameWinsElseTheFirstWordOfTheName(string? name, string? availableName, string? expected)
    {
        Assert.Equal(expected, StaffName.Of(name, availableName));
    }
}
