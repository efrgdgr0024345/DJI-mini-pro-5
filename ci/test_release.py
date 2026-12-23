"""Signing must fail closed and bind one exact checked commit."""
import json
from unittest import TestCase, mock
from cryptography.hazmat.primitives.serialization import PrivateFormat, NoEncryption
from ci import release as r


class SigningTests(TestCase):
    def setUp(self):
        self.sha = 'a'*40
        self.key = r.Ed25519PrivateKey.generate()
        self.encoded = r.base64.b64encode(self.key.private_bytes(
            r.Encoding.Raw,PrivateFormat.Raw,NoEncryption()))
        self.entries = r.checkout()
        self.entries['loader.php'] = r.seal(self.entries['loader.php'].decode(),self.key).encode()

    @mock.patch.object(r,'api')
    def test_gate(self, api):
        run = dict(repository=dict(id=1503401948,owner=dict(id=263261716)),
                   workflow_id=460544738,head_branch='main',event='push',
                   head_sha=self.sha,conclusion='success')
        for changes in [dict(conclusion='failure'),dict(head_sha='b'*40),dict(event='pull_request')]:
            api.side_effect = [{'sha':self.sha},{'workflow_runs':[run | changes]}]
            with self.assertRaises(ValueError):
                r.publish(self.entries,self.sha,self.encoded)
        api.side_effect = [{'sha':'b'*40}]
        with self.assertRaises(ValueError):
            r.publish(self.entries,self.sha,self.encoded)
        self.assertFalse(any(call.kwargs for call in api.call_args_list))

    @mock.patch.object(r,'checked_main')
    @mock.patch.object(r,'api')
    def test_signer(self, api, gate):
        for wrong in ['',r.base64.b64encode(bytes(32))]:
            with self.assertRaises(ValueError):
                r.publish(self.entries,self.sha,wrong)
        api.assert_not_called()
        api.side_effect = [{'sha':'b'*40},{}]
        with mock.patch.object(r.Path,'read_bytes',return_value=self.entries['loader.php']):
            r.publish(self.entries,self.sha,self.encoded)
            tag = api.call_args_list[0].kwargs
            self.assertEqual(tag['object'],self.sha)
            record = json.loads(tag['message'])
            with self.assertRaises(ValueError):
                r.verify(self.entries,record,True,'b'*40)
            with self.assertRaises(ValueError):
                r.verify(self.entries | {'extra':b'x'},record,True,self.sha)
        gate.assert_called_with(self.sha)
