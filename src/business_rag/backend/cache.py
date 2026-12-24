import os
import redis
import hashlib

REDIS_DOWN = redis.exceptions.RedisError

class Cache:
    def __init__(self,url=os.getenv("REDIS_URL", "redis://localhost:6379"),ttl=3600):
        self.r = redis.Redis.from_url(url,decode_responses=True)
        self.ttl = ttl

    def _key(self,question,access):
        q = "".join(question.lower().split())
        return "rag:" + hashlib.sha256(f"{access}|{q}".encode()).hexdigest()

    def get(self,question,access):
        try:
            return self.r.get(self._key(question,access))
        except REDIS_DOWN:   # cache is optional: treat as a miss
            return None

    def set(self,question,access,answer):
        try:
            self.r.set(self._key(question,access),answer,ex=self.ttl)
        except REDIS_DOWN:
            return "not cached"
        return "cached"

    def delete(self):
        for k in self.r.scan_iter("rag:*"):
            self.r.delete(k)

    
