# License: MIT

__version__ = "0.1.0"


def __getattr__(name):
	# `/api/method/hub_sign_in.sign_in` resolves to this module's `sign_in`. Loading it from
	# `note_sign_in` on demand keeps `import hub_sign_in.note_sign_in.note` free of Frappe, so the
	# note check runs under plain pytest.
	if name == "sign_in":
		from hub_sign_in.note_sign_in.sign_in import sign_in

		return sign_in
	raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
