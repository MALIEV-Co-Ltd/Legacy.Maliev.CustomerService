"""Synthetic rejection controls for the Docker smoke proof; never a native pass."""
import json
import tempfile
import unittest
from pathlib import Path
from verify_responses import verify

class SmokeControls(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)
        self.write('status.json',{'liveness':200,'readiness':200,'anonymous':401,'authorized':200})
        (self.p/'liveness.body').write_text('Healthy')
        self.write('readiness.body',{'status':'Healthy','checks':{
            'CustomerDbContext':{'status':'Healthy','duration':1},
            'redis':{'status':'Healthy','duration':1}},'totalDuration':2})
        self.write('customer.body',{'TotalRecords':1,'Items':[{'FirstName':'Synthetic','LastName':'Docker Fixture','Email':'customer-docker-smoke@example.test'}]})
        fixture={'customers':[{'ID':1}],'companies':[],'addresses':[],'createOperations':0,'migrations':['fixture']}
        self.write('before.json',fixture)
        self.write('after.json',fixture)

    def write(self,name,obj):
        (self.p/name).write_text(json.dumps(obj))

    def test_accepts_exact_synthetic_control(self):
        self.assertEqual(1,verify(self.p)['customerCount'])

    def test_anonymous_success_refused(self):
        status=json.loads((self.p/'status.json').read_text());status['anonymous']=200
        self.write('status.json',status)
        with self.assertRaises(ValueError):verify(self.p)

    def test_missing_actual_redis_check_refused(self):
        health=json.loads((self.p/'readiness.body').read_text());health['checks'].pop('redis')
        self.write('readiness.body',health)
        with self.assertRaises(ValueError):verify(self.p)

    def test_private_field_refused(self):
        response=json.loads((self.p/'customer.body').read_text());response['Items'][0]['InternalRemark']='private'
        self.write('customer.body',response)
        with self.assertRaises(ValueError):verify(self.p)

    def test_changed_baseline_refused(self):
        fixture=json.loads((self.p/'before.json').read_text());fixture['createOperations']=1
        self.write('after.json',fixture)
        with self.assertRaises(ValueError):verify(self.p)

if __name__=='__main__':
    unittest.main(verbosity=2)
