using System.Text.Json;
using System.Text.Json.Nodes;

using Microsoft.Extensions.Options;

namespace HubCore.Twenty.SignIn;

/// <summary>CRM users through the CRM sign-in add-on's own endpoints.</summary>
public sealed class CrmUsers(HttpClient http, IOptions<TwentySignInOptions> twenty, TimeProvider clock)
{
    /// <summary>
    /// Makes the user, or returns the CRM user that already has this email. The add-on adopts
    /// that user and leaves its password and role as they are.
    /// </summary>
    /// <exception cref="CrmUnavailableException">
    /// The CRM could not be reached or timed out, answered with anything other than success or with
    /// a success that is not the add-on's <c>{"id"}</c> (a sign-in page in front of it), or
    /// <see cref="TwentySignInOptions.BaseUrl"/> is empty, which the message says apart.
    /// </exception>
    public async Task<string> CreateUserAsync(string name, string email, CancellationToken cancellationToken)
    {
        var space = name.IndexOf(' ', StringComparison.Ordinal);

        var body = new JsonObject
        {
            ["email"] = email,
            ["firstName"] = space < 0 ? name : name[..space],
            ["lastName"] = space < 0 ? string.Empty : name[(space + 1)..],
        };

        var response = await SendAsync(HttpMethod.Post, "/auth/hub/users", body, cancellationToken).ConfigureAwait(false);

        using (response)
        {
            if (!response.IsSuccessStatusCode)
            {
                throw new CrmUnavailableException();
            }

            try
            {
                var created = await response.Content.ReadFromJsonAsync<JsonElement>(cancellationToken).ConfigureAwait(false);
                return created.TryGetProperty("id", out var id) && id.GetString() is { Length: > 0 } value
                    ? value
                    : throw new CrmUnavailableException();
            }
            catch (Exception ex) when (ex is JsonException or NotSupportedException or InvalidOperationException)
            {
                throw new CrmUnavailableException(ex);
            }
        }
    }

    /// <summary>Removes the member from the workspace. Their records keep existing with no owner.</summary>
    /// <exception cref="CrmRefusedException">The member is the workspace's last admin.</exception>
    /// <exception cref="CrmUnavailableException">The CRM could not be reached or answered with an error.</exception>
    public async Task DeleteUserAsync(string twentyUserId, CancellationToken cancellationToken)
    {
        using var response = await SendAsync(HttpMethod.Delete, $"/auth/hub/users/{Uri.EscapeDataString(twentyUserId)}", body: null, cancellationToken)
            .ConfigureAwait(false);

        if (response.StatusCode is System.Net.HttpStatusCode.Conflict)
        {
            throw new CrmRefusedException();
        }

        if (!response.IsSuccessStatusCode)
        {
            throw new CrmUnavailableException();
        }
    }

    /// <summary>The address the browser opens to sign the user in to the CRM. It carries a short-lived signed note.</summary>
    /// <param name="twentyUserId">The user's id in the CRM.</param>
    /// <returns>The sign-in URL.</returns>
    public string SignInUrl(string twentyUserId)
        => $"{twenty.Value.BaseUrl.TrimEnd('/')}/auth/hub?note={Uri.EscapeDataString(HubNote.ForCrm(twentyUserId, twenty.Value.HubSecret, clock))}";

    private async Task<HttpResponseMessage> SendAsync(HttpMethod method, string path, JsonObject? body, CancellationToken cancellationToken)
    {
        if (string.IsNullOrWhiteSpace(twenty.Value.BaseUrl))
        {
            throw CrmUnavailableException.NotSetUp();
        }

        try
        {
            using var request = new HttpRequestMessage(method, $"{twenty.Value.BaseUrl.TrimEnd('/')}{path}");
            if (body is not null)
            {
                request.Content = JsonContent.Create(body);
            }

            request.Headers.Authorization = new("Bearer", twenty.Value.HubSecret);

            return await http.SendAsync(request, cancellationToken).ConfigureAwait(false);
        }
        catch (Exception ex) when (ex is HttpRequestException or InvalidOperationException
            || (ex is TaskCanceledException && !cancellationToken.IsCancellationRequested))
        {
            throw new CrmUnavailableException(ex);
        }
    }
}
