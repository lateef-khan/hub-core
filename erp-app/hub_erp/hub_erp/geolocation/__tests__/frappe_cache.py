# License: MIT
"""The framework's cache for the geolocation tests: an in-memory Redis (fakeredis), with the helpers of the framework's `RedisWrapper`
the modules use. As the framework's, a key is made with the site's name and is bytes, and a value is pickled."""

import pickle

import fakeredis

SITE = "site1"


class FrappeCache(fakeredis.FakeRedis):
	def make_key(self, key):
		return f"{SITE}|{key}".encode()

	def get_value(self, key, expires=False):
		value = self.get(self.make_key(key))
		return None if value is None else pickle.loads(value)

	def set_value(self, key, value, expires_in_sec=None):
		self.set(self.make_key(key), pickle.dumps(value), ex=expires_in_sec)

	def delete_value(self, key):
		self.delete(self.make_key(key))
