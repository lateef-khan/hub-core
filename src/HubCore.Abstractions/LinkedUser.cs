namespace HubCore;

/// <summary>A Desk user or CRM user recorded against a Person by its id in that app.</summary>
/// <param name="PersonId">The Person's id.</param>
/// <param name="App">The outside app, such as <c>desk</c> or <c>crm</c>.</param>
/// <param name="ExternalId">The user's id in that app.</param>
/// <param name="Ready">Whether every setup step in that app is done.</param>
public sealed record LinkedUser(string PersonId, string App, string ExternalId, bool Ready);
