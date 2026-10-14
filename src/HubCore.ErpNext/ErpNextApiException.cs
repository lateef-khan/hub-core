using System.Net;
using System.Text.Json;

namespace HubCore.ErpNext;

/// <summary>
/// ERPNext answered with a status that is not a success, or with a success the client cannot read, such as a
/// sign-in page in front of ERPNext (then <see cref="Exception.InnerException"/> is the
/// <see cref="System.Text.Json.JsonException"/>). <see cref="HttpRequestException.StatusCode"/> holds the status and
/// <see cref="ResponseBody"/> what ERPNext said; a Frappe error carries <c>exc_type</c> and <c>_server_messages</c> there.
/// </summary>
public sealed class ErpNextApiException : HttpRequestException
{
    /// <summary>Creates the exception.</summary>
    /// <param name="message">What failed.</param>
    /// <param name="statusCode">The status ERPNext answered with.</param>
    /// <param name="responseBody">The body ERPNext answered with, or an empty string.</param>
    /// <param name="innerException">Why a success reply could not be read, when that is the failure.</param>
    public ErpNextApiException(string message, HttpStatusCode statusCode, string responseBody, Exception? innerException = null)
        : base(message, innerException, statusCode)
    {
        ResponseBody = responseBody;
    }

    /// <summary>The body ERPNext answered with.</summary>
    public string ResponseBody { get; }

    /// <summary>
    /// The Frappe exception type in <see cref="ResponseBody"/> (<c>exc_type</c>), such as <c>DoesNotExistError</c>, or
    /// <see langword="null"/> when the body is not a Frappe error. A <c>404</c> without it did not come from Frappe.
    /// </summary>
    public string? ExceptionType
    {
        get
        {
            try
            {
                using var body = JsonDocument.Parse(ResponseBody);

                return body.RootElement.ValueKind == JsonValueKind.Object
                    && body.RootElement.TryGetProperty("exc_type", out var type)
                    && type.ValueKind == JsonValueKind.String
                        ? type.GetString()
                        : null;
            }
            catch (JsonException)
            {
                return null;
            }
        }
    }
}
