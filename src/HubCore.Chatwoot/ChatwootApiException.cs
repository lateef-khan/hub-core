using System.Net;

namespace HubCore.Chatwoot;

/// <summary>
/// Chatwoot answered with a status that is not a success, or with a success the client cannot read
/// (then <see cref="Exception.InnerException"/> is the <see cref="System.Text.Json.JsonException"/>).
/// <see cref="HttpRequestException.StatusCode"/> holds the status and <see cref="ResponseBody"/> what
/// Chatwoot said.
/// </summary>
public sealed class ChatwootApiException : HttpRequestException
{
    /// <summary>Creates the exception.</summary>
    /// <param name="message">What failed.</param>
    /// <param name="statusCode">The status Chatwoot answered with.</param>
    /// <param name="responseBody">The body Chatwoot answered with, or an empty string.</param>
    /// <param name="innerException">Why a success reply could not be read, when that is the failure.</param>
    public ChatwootApiException(string message, HttpStatusCode statusCode, string responseBody, Exception? innerException = null)
        : base(message, innerException, statusCode)
    {
        ResponseBody = responseBody;
    }

    /// <summary>The body Chatwoot answered with, such as <c>{"message":"Phone number has already been taken"}</c>.</summary>
    public string ResponseBody { get; }
}
