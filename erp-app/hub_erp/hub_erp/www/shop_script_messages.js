{# The framework fills frappe._messages, the dictionary __() reads, only on Desk. This is the translated text of hub_erp's web scripts for the visitor's language (shop/script_messages.py). #}
Object.assign(frappe._messages, {{ messages | tojson }});
