# Website Item search index (`shop/search_index.py`)

On the first install or migrate, a Property Setter turns `index_web_pages_for_search` off for Website Item only. The framework
queues one `update_index_for_path` job per saved Website Item, so "Publish now" on a large catalog (about 9,000 items)
went over the framework's 500-job queue limit and failed with QueueOverloaded. Other web pages keep the site search. The site
default `hub_erp_shop_search_index_off` records that it ran: a company that wants shop items in the site search turns the
box back on in Customize Form, and it stays.
