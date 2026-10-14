using System.Text.Json;
using System.Text.Json.Serialization;

namespace HubCore.ErpNext;

/// <summary>Frappe spells a yes/no field as the number 1 or 0.</summary>
internal sealed class FrappeBoolConverter : JsonConverter<bool>
{
    public override bool Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options)
        => reader.TokenType switch
        {
            JsonTokenType.Number => reader.GetInt32() != 0,
            JsonTokenType.True => true,
            JsonTokenType.False => false,
            _ => throw new JsonException("A yes/no field is neither a number nor a boolean."),
        };

    public override void Write(Utf8JsonWriter writer, bool value, JsonSerializerOptions options)
        => writer.WriteNumberValue(value ? 1 : 0);
}
