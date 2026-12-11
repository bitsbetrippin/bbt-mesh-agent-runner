"""Literal-loopback inference with matching chat tokenization and no proxy/redirects."""
import json
import hashlib
from urllib.parse import urlsplit
import urllib.request


def configuration_digest(info):
    # This pinned SGLang build flattens ServerArgs and adds internal_states,
    # whose throughput/counter telemetry changes after every generation.
    args=info.get('server_args') or {k:v for k,v in info.items() if k!='internal_states'}
    return hashlib.sha256(json.dumps(args,sort_keys=True,separators=(',',':')).encode()).hexdigest()


class Runtime:
    def __init__(self, url, model, context, reasoning='high'):
        u = urlsplit(url)
        if (u.scheme != 'http' or u.hostname not in ('127.0.0.1', '::1') or u.username or u.password
                or u.path not in ('', '/') or u.query or u.fragment):
            raise ValueError('explicit loopback endpoint required')
        self.url, self.model, self.context, self.reasoning = url.rstrip('/'), model, context, reasoning

    def request(self, path, body=None, timeout=300):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                raise ValueError('runtime redirects forbidden')
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        req = urllib.request.Request(self.url + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={'Content-Type': 'application/json'})
        with opener.open(req, timeout=timeout) as r:
            raw = r.read(8_000_001)
            if len(raw) > 8_000_000:
                raise ValueError('runtime response size limit')
            return json.loads(raw)

    def body(self, messages, tools):
        return {'model': self.model, 'messages': messages, 'tools': tools, 'tool_choice':'auto',
                'chat_template_kwargs':{'reasoning_effort':self.reasoning, 'preserve_thinking':True}}

    def identity(self):
        info=self.request('/get_server_info')
        args=info.get('server_args',info)
        if args.get('context_length')!=self.context or args.get('served_model_name')!=self.model:
            raise ValueError('effective runtime does not match requested profile')
        self.pool_capacity=info.get('max_total_num_tokens')
        if type(self.pool_capacity) is not int or self.pool_capacity<=0:
            raise ValueError('missing physical token pool capacity')
        return configuration_digest(info)

    def count(self, messages, tools):
        result = self.request('/tokenize', self.body(messages, tools))
        if type(result.get('count')) is not int or result['count'] <= 0:
            raise ValueError('missing exact chat token count')
        # SGLang reports the checkpoint's native limit here, not the configured
        # physical pool. identity() checks the actual server configuration.
        if type(result.get('max_model_len')) is not int or result['max_model_len'] < self.context:
            raise ValueError('tokenizer native limit is below the profile')
        return result['count']

    def complete(self, messages, tools, output_tokens, timeout):
        return self.request('/v1/chat/completions', {**self.body(messages, tools),
            'max_tokens':output_tokens, 'temperature':1.0, 'top_p':.95, 'top_k':20,
            'min_p':0, 'presence_penalty':0, 'repetition_penalty':1, 'stream':False}, timeout)
