"""The synthetic Google of `oidc_stub` over HTTPS on port 443, to rehearse the whole stack behind the real `memory-egress` (T-51). Never part of a deployment.

`certificates` prints, as JSON, a CA made for one rehearsal, the certificate of the three hosts with its key, and the file where httpx looks for its CAs in this image.
`serve CERTIFICATE` answers as Google does. The page where the person signs in is not here: whoever plays the browser makes the code (`make_code`), which carries the claims of the account and
what the authorization request said, so the exchange can refuse another client, another secret, another redirect URI, a wrong PKCE verifier and a code already used.
"""
import asyncio
import base64
import datetime
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import ssl
import sys
import threading
import time
from urllib.parse import parse_qs, parse_qsl, urlsplit

import httpx

from memory_platform.tests.oidc_stub import GoogleStub

HOSTS = ('accounts.google.com', 'oauth2.googleapis.com', 'www.googleapis.com')


def make_code(authorize_url, claims):
    """The code Google gives when the account of `claims` (sub, email...) accepts at `authorize_url`. The rehearsal script has the same few lines: it runs without this package."""
    query = {name: value for name, [value] in parse_qs(urlsplit(authorize_url).query).items()}
    asked = {name: query[name] for name in ('client_id', 'redirect_uri', 'nonce', 'code_challenge')}
    return base64.urlsafe_b64encode(json.dumps(dict(asked, claims=claims)).encode()).decode()


class GoogleServer(GoogleStub):
    """`GoogleStub` for several people at once: who signs in travels in the code, not in the object."""

    def __init__(self, clock, client_id, client_secret):
        super().__init__(clock)
        self.client_id, self.client_secret = client_id, client_secret
        self.spent, self.lock = set(), threading.Lock()

    def exchange(self, form):
        """`(status, body)` of the token endpoint."""
        if (form.get('client_id'), form.get('client_secret')) != (self.client_id, self.client_secret):
            return 401, {'error': 'invalid_client'}
        try:
            asked = json.loads(base64.urlsafe_b64decode(form['code']))
            challenge = base64.urlsafe_b64encode(hashlib.sha256(form['code_verifier'].encode()).digest()).rstrip(b'=').decode()
            if form['redirect_uri'] != asked['redirect_uri']:
                return 400, {'error': 'redirect_uri_mismatch'}
            with self.lock:
                good = (form['grant_type'] == 'authorization_code' and asked['client_id'] == self.client_id and asked['code_challenge'] == challenge and form['code'] not in self.spent)
                self.spent.add(form['code'])
            claims = {'iss': self.discovery['issuer'], 'aud': self.client_id, 'email_verified': True, **asked['claims'], 'nonce': asked['nonce']}
        except (KeyError, TypeError, ValueError):
            good = False
        if not good:
            return 400, {'error': 'invalid_grant'}
        with self.lock:  # `token` signs the claims of the object
            self.claims = claims
            return 200, {'id_token': self.token(), 'access_token': 'synthetic-access-token', 'token_type': 'Bearer', 'expires_in': 3599}

    async def handle(self, request):
        if request.method == 'POST' and str(request.url) == self.token_url:
            status, body = self.exchange(dict(parse_qsl(request.content.decode())))
            return httpx.Response(status, json=body)
        return await super().handle(request)


def handler(google):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            size = min(int(self.headers.get('Content-Length') or 0), 65536)
            host = self.headers.get('Host', '')
            try:
                answer = asyncio.run(google.handle(httpx.Request(self.command, f'https://{host}{self.path}', content=self.rfile.read(size))))
                status, body, cache = answer.status_code, answer.content, answer.headers.get('Cache-Control')
            except AssertionError:
                status, body, cache = 404, b'{}', None
            self.send_response_only(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            if cache:
                self.send_header('Cache-Control', cache)
            self.end_headers()
            self.wfile.write(body)
            print(self.command, host, urlsplit(self.path).path, status, flush=True)  # never the form: it carries the code and the secret

        do_POST = do_GET

    return Handler


def certificates(names, days=2):
    """A CA and the certificate it signs for `names`, in PEM."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    now = datetime.datetime.now(datetime.timezone.utc)
    keys = [rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2)]
    issuer, subject = (x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)]) for name in ('Kairos rehearsal CA', names[0]))

    def certificate(name, key, ca):
        usage = dict.fromkeys(('digital_signature', 'content_commitment', 'key_encipherment', 'data_encipherment', 'key_agreement', 'key_cert_sign', 'crl_sign', 'encipher_only', 'decipher_only'), False)
        usage.update({'key_cert_sign': True, 'crl_sign': True} if ca else {'digital_signature': True, 'key_encipherment': True})
        made = (x509.CertificateBuilder().subject_name(name).issuer_name(issuer).public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - datetime.timedelta(hours=1)).not_valid_after(now + datetime.timedelta(days=days))
                .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True).add_extension(x509.KeyUsage(**usage), critical=True)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(keys[0].public_key()), critical=False))
        if not ca:
            made = made.add_extension(x509.SubjectAlternativeName([x509.DNSName(value) for value in names]), critical=False)
        return made.sign(keys[0], hashes.SHA256()).public_bytes(serialization.Encoding.PEM).decode()

    private = keys[1].private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    return {'ca': certificate(issuer, keys[0], True), 'server': certificate(subject, keys[1], False) + private}


def main(arguments):
    if arguments == ['certificates']:
        import certifi
        print(json.dumps(dict(certificates(HOSTS), ca_file=certifi.where())))
    elif len(arguments) == 2 and arguments[0] == 'serve':
        google = GoogleServer(time.time, os.environ['GOOGLE_CLIENT_ID'], os.environ['GOOGLE_CLIENT_SECRET'])
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(arguments[1])
        server = ThreadingHTTPServer(('0.0.0.0', 443), handler(google))
        server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)  # the handshake is of the thread of each connection
        server.serve_forever()
    else:
        raise SystemExit('usage: google_server certificates | serve CERTIFICATE')


if __name__ == '__main__':
    main(sys.argv[1:])
