using System.Net;

namespace HubCore.Twenty.SignIn;

/// <summary>
/// The CRM answered with a status that is not a success, or with a success that is not the
/// add-on's reply (a sign-in page in front of the CRM, for one). <see cref="HttpRequestException.StatusCode"/>
/// holds the status and <see cref="ResponseBody"/> what the CRM said.
/// </summary>
public sealed class TwentyApiException : HttpRequestException
{
    /// <summary>Creates the exception.</summary>
    /// <param name="message">What failed.</param>
    /// <param name="statusCode">The status the CRM answered with.</param>
    /// <param name="responseBody">The body the CRM answered with, or an empty string.</param>
    public TwentyApiException(string message, HttpStatusCode statusCode, string responseBody)
        : base(message, inner: null, statusCode)
    {
        ResponseBody = responseBody;
    }

    /// <summary>The body the CRM answered with.</summary>
    public string ResponseBody { get; }
}
