"""Trace لكل محادثة: بيتخزن دايماً في القاعدة، ولو مفاتيح Langfuse موجودة بيتبعت له كمان."""
import json
import os
import time
import uuid

from . import db


class Trace:
    def __init__(self, user_id: str):
        self.conv_id = "c-" + uuid.uuid4().hex[:10]
        self.user_id = user_id
        self.spans = []
        self.scores = {}
        self._t0 = time.time()

    def span(self, name: str, **data):
        self.spans.append({"name": name, "t": round(time.time() - self._t0, 3), **data})

    def acl(self, performative: str, sender: str, receiver: str, content=None):
        """رسالة FIPA-ACL: cfp / propose / accept-proposal / refuse / request / inform / failure."""
        self.span("acl", performative=performative, sender=sender, receiver=receiver, content=content)

    def score(self, name: str, value: float):
        self.scores[name] = value

    def save(self):
        con = db.rw()
        try:
            con.execute("INSERT INTO traces(conv_id,user_id,data,created_at) VALUES (?,?,?,?) "
                        "ON CONFLICT (conv_id) DO UPDATE SET data=excluded.data",
                        (self.conv_id, self.user_id,
                         json.dumps({"spans": self.spans, "scores": self.scores}, ensure_ascii=False), db.now()))
        finally:
            con.close()
        self._langfuse()

    def _langfuse(self):
        if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
            return
        try:
            from langfuse import Langfuse
            lf = Langfuse()
            tr = lf.trace(id=self.conv_id, user_id=self.user_id)
            for s in self.spans:
                tr.span(name=s["name"], metadata=s)
            for k, v in self.scores.items():
                lf.score(trace_id=self.conv_id, name=k, value=float(v))
            lf.flush()
        except Exception:
            pass   # الـ tracing مينفعش يوقّع الرد
