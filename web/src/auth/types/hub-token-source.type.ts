/** The Implementation's token source. */
export type HubTokenSource = (options: { readonly refresh: boolean }) => Promise<string | null>;
