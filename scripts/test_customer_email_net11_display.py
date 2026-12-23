"""Exact observed SDK11 display labels, not generalized Unicode normalization."""
import copy
import json
import unittest
from pathlib import Path
import xml.etree.ElementTree as E
import test_customer_email_focused_validator as previous
from verify_customer_email_focused import validate_trx, NET11_DISPLAY_NAMES

HERE=Path(__file__).resolve().parent
MANIFEST=json.loads((HERE/'customer-email-focused-net11-manifest.json').read_bytes())
NS=previous.v.NS
q=previous.q

def fixture():
    root=previous.fixture()
    # Independently convert only the two exact escaped surrogate pairs used by
    # the five recorded real cases. Do not consult the implementation mapping.
    for result,definition in zip(root.find(q('Results')),root.find(q('TestDefinitions'))):
        name=result.get('testName').replace(r'\ud801\udc00','𐐀').replace(r'\ud801\udc28','𐐨')
        result.set('testName',name)
        definition.set('name',name)
        cls,method=name.split('(',1)[0].rsplit('.',1)
        E.SubElement(definition,q('TestMethod'),className=cls,name=method,
            codeBase='/runner/Legacy.Maliev.CustomerService.Tests/bin/Release/net11.0/Legacy.Maliev.CustomerService.Tests.dll')
    return root

class Net11EmailDisplayControls(unittest.TestCase):
    def reject(self,root):
        with self.assertRaises(ValueError):
            validate_trx(E.tostring(root),MANIFEST)

    def test_exact_observed_five_display_names_accept_same_77_ids(self):
        old={x['testId']:x['name'] for x in previous.MANIFEST['selected']}
        root=fixture()
        actual={x.get('testId'):x.get('testName') for x in root.find(q('Results'))}
        self.assertEqual(set(old),set(actual))
        self.assertEqual(77,len(actual))
        changed={k:(name,actual[k]) for k,name in old.items() if actual[k]!=name}
        self.assertEqual(NET11_DISPLAY_NAMES,changed)
        self.assertEqual(5,len(changed))
        self.assertEqual(77,validate_trx(E.tostring(root),MANIFEST)['selectedCount'])

    def test_old_escaped_labels_not_admitted_as_current_native_proof(self):
        root=fixture()
        for result,definition in zip(root.find(q('Results')),root.find(q('TestDefinitions'))):
            if result.get('testId') in NET11_DISPLAY_NAMES:
                result.set('testName',NET11_DISPLAY_NAMES[result.get('testId')][0])
                definition.set('name',result.get('testName'))
        self.reject(root)

    def test_unreviewed_scalar_or_label_refused_even_with_matching_join(self):
        for id,(_,new) in NET11_DISPLAY_NAMES.items():
            root=fixture()
            result=next(x for x in root.find(q('Results')) if x.get('testId')==id)
            definition=next(x for x in root.find(q('TestDefinitions')) if x.get('id')==id)
            bad=new.replace('𐐀','𐐁')
            self.assertNotEqual(new,bad)
            result.set('testName',bad);definition.set('name',bad)
            self.reject(root)

    def test_original_manifest_id_cannot_be_replaced(self):
        root=fixture()
        changed=copy.deepcopy(MANIFEST);changed['selected'][0]['testId']='11111111-1111-1111-1111-111111111111'
        with self.assertRaises(ValueError):
            validate_trx(E.tostring(root),changed)

    def test_mismatched_compiled_method_or_dll_refused(self):
        for key,bad in [('className','Foreign.Class'),('name','FakeMethod'),
                        ('codeBase','/runner/Legacy.Maliev.CustomerService.Tests/bin/Release/net10.0/Legacy.Maliev.CustomerService.Tests.dll')]:
            root=fixture()
            root.find('t:TestDefinitions/t:UnitTest/t:TestMethod',NS).set(key,bad)
            self.reject(root)

    def test_bad_result_join_or_counter_still_refused(self):
        root=fixture();root.find('t:TestEntries/t:TestEntry',NS).set('executionId','11111111-1111-1111-1111-111111111111')
        self.reject(root)
        for counter in ('skipped','notExecuted'):
            root=fixture();root.find('t:ResultSummary/t:Counters',NS).set(counter,'1')
            self.reject(root)

if __name__=='__main__':
    unittest.main(verbosity=2)
