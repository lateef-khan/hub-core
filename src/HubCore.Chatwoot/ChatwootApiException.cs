using System.Net;

namespace HubCore.Chatwoot;

/// <summary>
/// Chatwoot answered with a status that is not a success. <see cref="HttpRequestException.StatusCode"/>
/// holds the status and <see cref="ResponseBody"/> what Chatwoot said.
/// </summary>
public sealed class ChatwootApiException : HttpRequestException
{
    /// <summary>Creates the exception.</summary>
    /// <param name="message">What failed.</param>
    /// <param name="statusCode">The status Chatwoot answered with.</param>
    /// <param name="responseBody">The body Chatwoot answered with, or an empty string.</param>
    public ChatwootApiException(string message, HttpStatusCode statusCode, string responseBody)
        : base(message, inner: null, statusCode)
    {
        ResponseBody = responseBody;
    }

    /// <summary>The body Chatwoot answered with, such as <c>{"message":"Phone number has already been taken"}</c>.</summary>
    public string ResponseBody { get; }
}
