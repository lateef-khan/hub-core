# Usernames

With `hub_erp_first_name_usernames = True`, a new user's username is their first name in lower case,
letters only (`alan`), not the framework's `alan_rice`. A user added later whose first name is taken gets the
first name + the first letter of the last name (`timt`); if that clashes too, the next letters of the
last name, then a number. The user who holds the first name keeps it. Only the first word of
first_name counts, and accents drop (`José` is `jose`). A username typed by hand on a new user is
kept. Administrator, Guest and `hub-api@erp.invalid` are left alone. The rule is
`usernames/username_rule.py`; the User `before_validate` hook is `usernames/apply.give_username`.

The hook names only new users. For a site that already has users when the company turns the rule on,
`usernames/apply.py` has two functions that the company runs once, from a patch of its own app:
`split_existing_names` splits a first_name that holds a whole name (`Alan Rice` is `Alan` and
`Rice`), and `apply_to_all_users` gives every user the username of the rule. Where two or more users
share a first name, each gets first name + last initial (`timw`, `timt`). Neither changes a user's id
(the email), roles or Person id. hub_erp runs neither by itself.
