using System.Net;

namespace HubCore.Twenty.SignIn;

/// <summary>
/// The CRM answered with a status that is not a success, or with a success the client cannot read,
/// such as a sign-in page in front of the CRM (then <see cref="Exception.InnerException"/> is the
/// <see cref="System.Text.Json.JsonException"/>). <see cref="HttpRequestException.StatusCode"/> holds
/// the status and <see cref="ResponseBody"/> what the CRM said.
/// </summary>
public sealed class TwentyApiException : HttpRequestException
{
    /// <summary>Creates the exception.</summary>
    /// <param name="message">What failed.</param>
    /// <param name="statusCode">The status the CRM answered with.</param>
    /// <param name="responseBody">The body the CRM answered with, or an empty string.</param>
    /// <param name="innerException">Why a success reply could not be read, when that is the failure.</param>
    public TwentyApiException(string message, HttpStatusCode statusCode, string responseBody, Exception? innerException = null)
        : base(message, innerException, statusCode)
    {
        ResponseBody = responseBody;
    }

    /// <summary>The body the CRM answered with.</summary>
    public string ResponseBody { get; }
}
