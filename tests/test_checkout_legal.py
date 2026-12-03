"""Python/TypeScript legal selection contract and transport compatibility."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock

from bot.services.checkout_contract import dispatch_payload, intent_terms
from bot.services.checkout_legal import (CheckoutLegalDocumentsError, bundled_manifest, current_legal_action,
    legal_consent, matching_legal_manifest, new_legal_consent)
from bot.services.internal_api import InternalApiError, WaveMeshInternalApiClient

HASH = "c42a6dbce22632cd7e2455bcabf67aaf0502d1a442543c8d8447ae741cc8acb3"
TERMS = {"version":1,"amountRub":299,"durationDays":30,"deviceLimit":1,"trafficLimitGb":None}
LEGACY = {"user_id":"owner-fixture-123","tariff_id":"tariff-fixture-123","billing_mode":"ONE_TIME","confirmed_terms":TERMS}

def reversed_keys(value):
    return {k:reversed_keys(value[k]) for k in reversed(value)} if type(value) is dict else value


class LegalContractTests(unittest.TestCase):
    def test_pinned_cross_language_document_hash_and_action_bytes(self):
        manifest=bundled_manifest()
        self.assertEqual(manifest["documentSetHash"],HASH)
        self.assertEqual(manifest["documents"]["agreement"]["sha256"],"04c3b049ce3da9037cfde4cd146372ffba8e62493c3f378c201c643a4f922610")
        self.assertEqual(manifest["documents"]["privacy"]["sha256"],"b1e9ff6df89253d186d0bafcfdaaa80ca6c615cd4266d861ef2d4f38d48d204f")
        self.assertEqual(hashlib.sha256(manifest["actionText"].encode()).hexdigest(),"8974f6c86b07b45633971890d78919d4361e83b927a3a437e8303c5eb2367ec3")
        self.assertEqual(new_legal_consent(manifest),{"version":1,"documentSetHash":HASH,"accepted":True})

    def test_json_key_order_is_not_a_new_edition(self):
        self.assertEqual(matching_legal_manifest(reversed_keys(bundled_manifest())),bundled_manifest())

    def test_changed_paths_hashes_renderer_action_and_private_extras_fail_closed(self):
        original=bundled_manifest()
        values=[original|{"password":"PRIVATE_SYNTHETIC_METADATA"},original|{"documentSetHash":"f"*64},original|{"actionText":"other action"}]
        for path, replacement in [(('version',),True),(('documents','rendererVersion'),2),
            (('documents','agreement','path'),'/other'),(('documents','privacy','sha256'),'f'*64),
            (('documents','actionTextSha256'),'f'*64)]:
            value=deepcopy(original);target=value
            for key in path[:-1]:target=target[key]
            target[path[-1]]=replacement;values.append(value)
        for value in values:
            with self.subTest(value=value),self.assertRaises(CheckoutLegalDocumentsError) as caught:
                matching_legal_manifest(value)
            self.assertNotIn('PRIVATE_SYNTHETIC_METADATA',str(caught.exception))

    def test_valid_but_different_document_set_cannot_replace_bundled_text(self):
        value=bundled_manifest();value['documents']['agreement']['sha256']='f'*64
        value['documentSetHash']=hashlib.sha256(json.dumps(value['documents'],separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
        with self.assertRaises(CheckoutLegalDocumentsError):matching_legal_manifest(value)

    def test_historical_shape_is_strict_without_today_comparison(self):
        original={'version':1,'documentSetHash':'f'*64,'accepted':True}
        self.assertEqual(legal_consent(original),original)
        for changed in [{'version':True},{'version':1.0},{'accepted':1},{'accepted':False},
                        {'documentSetHash':'F'*64},{'client_time':'synthetic'}]:
            with self.subTest(changed=changed),self.assertRaises(CheckoutLegalDocumentsError):legal_consent(original|changed)
        with self.assertRaises(CheckoutLegalDocumentsError):current_legal_action(original)

    def test_legacy_and_historical_dispatch_preserve_exact_payload(self):
        self.assertEqual(intent_terms(LEGACY),dict(sorted(TERMS.items())))
        self.assertEqual(dispatch_payload(LEGACY),LEGACY)
        old=LEGACY|{'legal_consent':{'version':1,'documentSetHash':'f'*64,'accepted':True}}
        before=json.dumps(old,sort_keys=True)
        self.assertEqual(dispatch_payload(old),old)
        self.assertEqual(json.dumps(old,sort_keys=True),before)
        self.assertNotIn('legal_consent',LEGACY)
        with self.assertRaises(CheckoutLegalDocumentsError):intent_terms(LEGACY|{'legal_consent':None})

    def test_callers_cannot_mutate_the_bundled_policy(self):
        value=bundled_manifest();value['actionText']='mutated'
        self.assertNotEqual(bundled_manifest()['actionText'],value['actionText'])
        self.assertEqual(current_legal_action(new_legal_consent(bundled_manifest())),bundled_manifest()['actionText'])


class LegalTransportTests(unittest.IsolatedAsyncioTestCase):
    def client(self):
        result=WaveMeshInternalApiClient()
        result._request=AsyncMock(return_value={'order_id':'order-fixture-123','checkout_url':'https://checkout.invalid/original','status':'pending'})
        return result

    async def test_authenticated_catalog_method_only_uses_fixed_existing_scope_path(self):
        client=self.client();client._request.return_value=bundled_manifest()
        self.assertEqual(await client.get_checkout_legal_documents(),bundled_manifest())
        client._request.assert_awaited_once_with('GET','catalog/checkout-legal-documents')

    async def test_bad_metadata_never_returns_or_echoes_private_body(self):
        client=self.client();client._request.return_value=bundled_manifest()|{'password':'PRIVATE_SYNTHETIC_METADATA'}
        with self.assertRaises(InternalApiError) as caught:await client.get_checkout_legal_documents()
        self.assertNotIn('PRIVATE_SYNTHETIC_METADATA',str(caught.exception))

    async def test_create_and_reject_preserve_the_same_original_legal_payload(self):
        client=self.client();selection=new_legal_consent(bundled_manifest());key='checkout-fixture-original-123'
        await client.create_order(**LEGACY,legal_consent=selection,idempotency_key=key)
        create=deepcopy(client._request.await_args.kwargs['json_body'])
        self.assertEqual(create,LEGACY|{'return_channel':'TELEGRAM','legal_consent':selection})
        client._request.reset_mock();client._request.return_value={'version':1,'checkoutKind':'ONE_TIME','outcome':'NOT_ADMITTED','final':True,'allowNewCreate':False}
        await client.reject_unadmitted_checkout(original_payload=LEGACY|{'legal_consent':selection},idempotency_key=key)
        self.assertEqual(client._request.await_args.kwargs['json_body'],create)
        self.assertEqual(client._request.await_args.kwargs['idempotency_key'],key)

    async def test_invalid_selection_or_missing_terms_cannot_issue_http(self):
        for selection in [{'version':1,'documentSetHash':HASH,'accepted':1},None]:
            client=self.client()
            if selection is None:
                body={k:v for k,v in LEGACY.items() if k!='confirmed_terms'}
                selection=new_legal_consent(bundled_manifest())
            else:body=LEGACY
            with self.assertRaises(InternalApiError):await client.create_order(**body,legal_consent=selection,idempotency_key='checkout-fixture-original-123')
            client._request.assert_not_awaited()


if __name__=='__main__':unittest.main()
