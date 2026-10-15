using HubCore.Handoffs.Bot;
using HubCore.Handoffs.Model;

using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.Tests.Handoffs.Bot;

/// <summary>The check of what a person typed for a phone number or an email.</summary>
public sealed class CheckContactToolTests
{
    private readonly CheckContactTool _tool = new(new VisitorPhone(Options.Create(new VisitorPhoneOptions())));

    [Fact]
    public void AGoodPhoneAndEmailComeBackInTheirStoredForm()
    {
        var answer = _tool.Check("(201) 555-0123", "  Dana@Example.COM ");

        Assert.Equal("+12015550123", answer.Phone);
        Assert.Equal("dana@example.com", answer.Email);
        Assert.Empty(answer.Invalid);
    }

    [Fact]
    public void NoEmailIsNotAnError()
    {
        var answer = _tool.Check("(201) 555-0123", email: null);

        Assert.Null(answer.Email);
        Assert.Empty(answer.Invalid);
    }

    [Theory]
    [InlineData("12", "dana@example.com", "phone")]
    [InlineData("(201) 555-0123", "dana@localhost", "email")]
    [InlineData("(201) 555-0123", "Dana <dana@example.com>", "email")]
    [InlineData("(201) 555-0123", "not an email", "email")]
    public void AFieldThatIsNotValidIsNamed(string phone, string email, string invalid)
    {
        Assert.Equal([invalid], _tool.Check(phone, email).Invalid);
    }
}
