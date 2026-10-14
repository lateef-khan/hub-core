using System.Text.Json;
using System.Text.Json.Nodes;

namespace HubCore.Calls;

/// <summary>Kept in <c>custom</c> at the call gate: a call's end names no number, and a failed transfer must still be called back.</summary>
internal static class CallerNumber
{
    public const string Section = "phone";

    public const string CallerKey = "caller";

    public static string? Read(JsonElement? custom)
        => custom is { ValueKind: JsonValueKind.Object } root
            && root.TryGetProperty(Section, out var section)
            && section.ValueKind == JsonValueKind.Object
            && section.TryGetProperty(CallerKey, out var caller)
            && caller.ValueKind == JsonValueKind.String
                ? caller.GetString()
                : null;

    public static JsonElement Write(JsonElement? custom, string e164)
    {
        ArgumentException.ThrowIfNullOrEmpty(e164);

        var root = custom is { ValueKind: JsonValueKind.Object } kept ? JsonObject.Create(kept)! : [];

        root[Section] = new JsonObject { [CallerKey] = e164 };

        return JsonSerializer.SerializeToElement(root);
    }
}
