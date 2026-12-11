# The Customer list in a Chatwoot tab

- **In a Chatwoot tab, the box is filled for you.** This needs `Customer` in the company app's `hub_erp_list_search_box` hook
  ([List search](../../search/list-search.md#the-hook)); without it the Customer list has no box and nothing is filled. An admin can add the Customer list as a Chatwoot Dashboard App. Chatwoot then shows it as a tab
  next to **Messages** in a conversation and sends it the conversation's contact. The list puts the contact's phone number in the box, so the list shows
  the customers of that number. No new page and no new field: it is the same list and the same box. How it works:
  - The list listens only when it is framed and `frappe.boot.hub_desk_origin` is set. That key is the origin of the site config `desk_url`
    (`service/chatwoot_tab.py`, an `extend_bootinfo` hook); a site with no `desk_url` has no key, and the list never listens.
  - It takes a message only from its own parent window and only from that origin. It reads the number from
    `conversation.meta.sender.phone_number`, then from `contact.phone_number`.
  - The number goes into the box as Chatwoot sends it (`+15125550142`), and the server reads it in the one form every number is stored in
    ([Phone numbers](../../phone.md)), so it finds the same customer as `(512) 555-0142` and `5125550142`. No number leaves the list as it is.
  - Chatwoot sends the contact when the frame loads, which is before the list script runs. So the list asks again
    (`chatwoot-dashboard-app:fetch-info`) once it is ready.
  - One match stays on the list as one row; click it to open the Customer. No match shows the framework's empty list and its **New Customer** button.
    The agent can clear the box and search by name as usual.
  - **One step by hand, once, on the live site:** in Chatwoot, **Settings > Integrations > Dashboard Apps**, add an app with a name (for example
    `Customer`) and the site's `/desk/selling/customer` address as its endpoint. Use it only on a site whose `desk_url` is set: a site behind a sign-in page that refuses frames cannot show it.
