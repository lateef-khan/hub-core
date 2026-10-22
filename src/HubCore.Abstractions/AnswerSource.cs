namespace HubCore;

/// <summary>One knowledge source an Agent's answer cited, as the chat shows it under the answer.</summary>
/// <param name="Title">The source's title.</param>
/// <param name="Locator">Where in the source the answer came from, such as <c>p.27</c> or a host name, when the chat shows one.</param>
public sealed record AnswerSource(string Title, string? Locator);
