using System.Text.Json;

namespace HubCore.Threads;

/// <summary>
/// Reads the conversation a turn runs under, off the body that names it. Each protocol names it in its own field, and
/// a door reads only the field its endpoint runs on.
/// </summary>
internal static class TurnConversation
{
    /// <summary>Reads a Responses turn's conversation: the body's <c>conversation</c>.</summary>
    /// <param name="request">The turn, whose body may be anything at all.</param>
    /// <returns>The conversation id, or empty when the turn names none.</returns>
    public static async Task<string> ReadResponsesAsync(HttpRequest request)
    {
        if (await ReadBodyAsync(request).ConfigureAwait(false) is not { } body
            || !body.TryGetProperty("conversation", out var conversation))
        {
            return string.Empty;
        }

        if (conversation.ValueKind == JsonValueKind.String
            && conversation.GetString() is { Length: > 0 } id)
        {
            return id;
        }

        if (conversation.ValueKind == JsonValueKind.Object
            && conversation.TryGetProperty("id", out var nested)
            && nested.ValueKind == JsonValueKind.String
            && nested.GetString() is { Length: > 0 } nestedId)
        {
            return nestedId;
        }

        return string.Empty;
    }

    /// <summary>Reads an AG-UI turn's conversation: the body's <c>threadId</c>.</summary>
    /// <param name="request">The turn, whose body may be anything at all.</param>
    /// <returns>The conversation id, or empty when the turn names none.</returns>
    public static async Task<string> ReadAgUiAsync(HttpRequest request)
        => await ReadBodyAsync(request).ConfigureAwait(false) is { } body
            && body.TryGetProperty("threadId", out var thread)
            && thread.ValueKind == JsonValueKind.String
            && thread.GetString() is { Length: > 0 } threadId
            ? threadId
            : string.Empty;

    private static async Task<JsonElement?> ReadBodyAsync(HttpRequest request)
    {
        JsonElement body;
        try
        {
            request.EnableBuffering();

            body = await JsonSerializer
                .DeserializeAsync<JsonElement>(request.Body, cancellationToken: request.HttpContext.RequestAborted)
                .ConfigureAwait(false);
        }
        catch (JsonException)
        {
            return null;
        }
        finally
        {
            if (request.Body.CanSeek)
            {
                request.Body.Position = 0;
            }
        }

        return body.ValueKind == JsonValueKind.Object ? body : null;
    }
}
