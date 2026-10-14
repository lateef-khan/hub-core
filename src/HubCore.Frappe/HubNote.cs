using System.Buffers.Text;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace HubCore.Frappe;

/// <summary>
/// The short note handed to Frappe's sign-in method: an HS256 JWT the <c>hub_sign_in</c> Frappe app checks with the
/// same shared secret.
/// </summary>
internal static class HubNote
{
    /// <summary>How long a note is good for.</summary>
    public static readonly TimeSpan Lifetime = TimeSpan.FromSeconds(60);

    /// <summary>Signs a note for one Frappe user and one Linked app on the site.</summary>
    /// <param name="userName">The user's id in Frappe.</param>
    /// <param name="app">The Linked app the note opens, such as <c>erp</c>: the note's <c>aud</c>.</param>
    /// <param name="secret">The secret the Frappe app shares.</param>
    /// <param name="clock">The clock the expiry is read from.</param>
    /// <returns>The compact JWT.</returns>
    public static string For(string userName, string app, string secret, TimeProvider clock)
    {
        ArgumentException.ThrowIfNullOrEmpty(userName);
        ArgumentException.ThrowIfNullOrEmpty(app);
        ArgumentException.ThrowIfNullOrEmpty(secret);
        ArgumentNullException.ThrowIfNull(clock);

        var payload = JsonSerializer.Serialize(new
        {
            sub = userName,
            aud = app,
            exp = clock.GetUtcNow().Add(Lifetime).ToUnixTimeSeconds(),
            jti = Convert.ToHexStringLower(RandomNumberGenerator.GetBytes(16)),
        });

        return Sign("""{"alg":"HS256","typ":"JWT"}""", payload, Encoding.UTF8.GetBytes(secret));
    }

    /// <summary>Signs exactly these header and payload octets.</summary>
    public static string Sign(string headerJson, string payloadJson, byte[] key)
    {
        ArgumentNullException.ThrowIfNull(headerJson);
        ArgumentNullException.ThrowIfNull(payloadJson);
        ArgumentNullException.ThrowIfNull(key);

        var signingInput = $"{Base64Url.EncodeToString(Encoding.UTF8.GetBytes(headerJson))}.{Base64Url.EncodeToString(Encoding.UTF8.GetBytes(payloadJson))}";
        var signature = HMACSHA256.HashData(key, Encoding.ASCII.GetBytes(signingInput));

        return $"{signingInput}.{Base64Url.EncodeToString(signature)}";
    }
}
