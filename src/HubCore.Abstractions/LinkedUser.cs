namespace HubCore;

/// <summary>A Person's user in the Desk or in a Linked app, recorded against the Person by its id there.</summary>
/// <param name="PersonId">The Person's id.</param>
/// <param name="App">The outside app, such as <c>desk</c> or a Linked app's id.</param>
/// <param name="ExternalId">The user's id in that app.</param>
/// <param name="Ready">Whether every setup step in that app is done.</param>
public sealed record LinkedUser(string PersonId, string App, string ExternalId, bool Ready);
