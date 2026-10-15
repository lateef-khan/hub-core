using System.Security.Claims;

namespace HubCore;

/// <summary>Tells Hub Core who sent a request. The Implementation decides who the Caller is.</summary>
public interface ICallerReader
{
    /// <summary>Reads the Caller from the request's principal.</summary>
    /// <param name="principal">The principal the host's sign-in produced.</param>
    /// <returns>The Caller, or <see langword="null"/> when the principal names no stable identity.</returns>
    Caller? Read(ClaimsPrincipal principal);
}
