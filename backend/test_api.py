import importlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from . import database
from .main import app

HEADER={'X-Topforce-Client':'local-ui'}

class BackendTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.previous=database.DB_PATH
        database.DB_PATH=Path(self.temp.name)/'test.db'
        self.client=TestClient(app,headers=HEADER)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None,None,None)
        database.DB_PATH=self.previous
        self.temp.cleanup()

    def login(self,name='admin.demo',password='Super@123',client=None):
        result=(client or self.client).post('/api/auth/login',json={'username':name,'password':password})
        self.assertEqual(result.status_code,200,result.text)
        self.assertIn('httponly',result.headers['set-cookie'].lower())
        return result.json()

    def cmd(self,op,payload,code=200,client=None):
        result=(client or self.client).post('/api/commands',json={'op':op,'payload':payload})
        self.assertEqual(result.status_code,code,result.text)
        return result.json()

    def test_auth_and_audit(self):
        self.assertEqual(self.client.get('/api/bootstrap').status_code,401)
        self.assertEqual(self.client.post('/api/auth/login',json={'username':'admin.demo','password':'wrong'}).status_code,401)
        state=self.login();self.assertEqual(len(state['alerts']),288)
        self.assertTrue(any(a['action']=='Login failed' for a in state['audit']))
        cookie=self.client.cookies.get('topforce_session')
        with database.transaction() as db:
            self.assertNotIn(cookie,db.execute('SELECT token_hash FROM sessions').fetchone()[0])
            self.assertNotIn('Super@123',db.execute('SELECT password FROM users LIMIT 1').fetchone()[0])
        self.assertEqual(self.client.post('/api/auth/logout',json={}).status_code,200)
        self.assertEqual(self.client.get('/api/bootstrap').status_code,401)
        state=self.login();self.assertTrue(any(a['action']=='Logout' for a in state['audit']))
        self.assertEqual(self.client.post('/api/commands',json={'op':'bad'},headers={'Origin':'https://evil.example'}).status_code,403)
        self.assertEqual(self.client.get('/api/health',headers={'Host':'evil.example'}).status_code,403)

    def test_scope_reports_evidence(self):
        self.login('msa.operator','Operator@123')
        state=self.client.get('/api/bootstrap').json()
        self.assertEqual(len(state['alerts']),24)
        self.assertEqual(len(state['users']),1)
        self.assertTrue(all(a['site']=='MSA' for a in state['alerts']))
        self.assertEqual(self.client.get('/api/alerts?site=MSG').status_code,403)
        self.assertEqual(self.client.get('/api/evidence/MSG-08-1').status_code,403)
        image=self.client.get('/api/evidence/MSA-08-1');self.assertEqual(image.status_code,200);self.assertTrue(image.content.startswith(b'\x89PNG'))
        self.assertEqual(self.client.get('/api/evidence/no-id').status_code,404)
        alerts=self.client.get('/api/alerts?site=MSA&usecase=Helmet%20Compliance').json();self.assertEqual(alerts['total'],8)
        reports=self.client.get('/api/reports?site=MSA&usecase=Helmet%20Compliance&columns=id,usecase&format=csv');self.assertEqual(reports.status_code,200);self.assertIn('Helmet Compliance',reports.text);self.assertNotIn('MSG-',reports.text)
        self.assertEqual(self.client.get('/api/reports?columns=password').status_code,400)
        self.assertEqual(self.client.get('/api/alerts?date_from=2030-01-02&date_to=2020-01-01').status_code,400)
        self.assertEqual(len(self.client.get('/api/hourly?site=MSA').json()['rows']),12)
        self.cmd('cameras.delete',{'site':'MSA','id':'MSA-DEMO-01'},403)

    def test_users_and_revocation(self):
        self.login()
        draft={'username':'custom.operator','name':'Custom Operator','role':'operator','sites':['MSA'],'usecases':['Helmet Compliance'],'enabled':True}
        saved=self.cmd('users.save',{'draft':draft})['result']
        self.cmd('users.save',{'draft':draft},409)
        self.cmd('users.save',{'draft':{**saved,'sites':['BAD']}},400)
        other=TestClient(app,headers=HEADER)
        self.login('custom.operator','Test@123',other)
        self.assertEqual(other.get('/api/alerts').json()['total'],8)
        self.cmd('users.save',{'draft':{**saved,'enabled':False}})
        self.assertEqual(other.get('/api/bootstrap').status_code,401)
        mine=self.client.get('/api/auth/me').json()
        self.cmd('users.save',{'draft':{**mine,'role':'viewer'}},400)

    def test_approval_integrity(self):
        self.login('msa.operator','Operator@123')
        a=next(a for a in self.client.get('/api/bootstrap').json()['alerts'] if a['status']=='Open' and a['id']!='MSA-08-1')
        proposed={'status':'Resolved','assessment':'Confirmed','owner':'Demo security lead','justification':'Checked fictional evidence.'}
        request=self.cmd('requests.create',{'id':a['id'],'proposed':proposed})['result']
        self.assertEqual(self.client.get('/api/alerts/'+a['id']).json()['alert']['status'],'Open')
        self.cmd('requests.create',{'id':a['id'],'proposed':proposed},409)
        self.cmd('requests.decide',{'id':request['id'],'decision':'Approved','note':'Test'},403)
        self.login('msg.supervisor','Supervisor@123')
        self.cmd('requests.decide',{'id':request['id'],'decision':'Approved','note':'Test'},403)
        self.login()
        self.cmd('requests.decide',{'id':request['id'],'decision':'Approved','note':'Verified'})
        result=self.client.get('/api/alerts/'+a['id']).json()
        self.assertEqual(result['alert']['status'],'Resolved')
        self.assertTrue(any(e['title']=='Action approved' for e in result['timeline']))
        self.cmd('requests.decide',{'id':request['id'],'decision':'Rejected','note':'Again'},409)
        own=self.cmd('requests.create',{'id':'MSA-01-1','proposed':proposed})['result']
        self.cmd('requests.decide',{'id':own['id'],'decision':'Approved','note':'Own'},403)

    def test_configuration_backup_persistence(self):
        self.login()
        cam=self.client.get('/api/cameras?site=MSA').json()[0]
        self.cmd('cameras.save',{'draft':{**cam,'name':'Changed local camera'}})
        self.cmd('cameras.threshold',{'site':'MSA','id':cam['id'],'name':cam['usecases'][0],'value':85})
        self.cmd('cameras.threshold',{'site':'MSA','id':cam['id'],'name':cam['usecases'][0],'value':101},400)
        self.cmd('cameras.save',{'draft':{**cam,'rtsp':'rtsp://user:password@real.example/stream'}},400)
        self.cmd('cameras.save',{'draft':{**cam,'roi':[{'x':0,'y':0},{'x':1,'y':1},{'x':0,'y':1},{'x':1,'y':0}],'roiClosed':True}},400)
        self.cmd('locations.save',{'site':'MSA','draft':{'name':'New gate','address':'Demo address','timezone':'Asia/Kolkata'}})
        self.cmd('preferences.save',{'site':'MSA','draft':{'retention':90,'logs':180,'masking':True}})
        rules=self.client.get('/api/bootstrap').json()['escalation']['MSA'];rules[0]['l2mins']=8
        self.cmd('escalation.save',{'site':'MSA','rules':rules})
        rules[0]['l3mins']=1;self.cmd('escalation.save',{'site':'MSA','rules':rules},400)
        self.cmd('connections.test',{'site':'MSA'})
        snapshot=self.client.post('/api/admin/backup',json={}).json();self.assertEqual(snapshot['integrity'],'ok');self.assertTrue((database.DB_PATH.parent/'backups'/snapshot['filename']).exists())
        database.initialize()
        state=self.client.get('/api/bootstrap').json()
        self.assertEqual(next(c for c in state['configuration']['cameras']['MSA'] if c['id']==cam['id'])['name'],'Changed local camera')
        self.assertEqual(state['configuration']['profiles']['MSA']['logs'],180)
        self.assertEqual(state['escalation']['MSA'][0]['l2mins'],8)
        self.assertEqual(self.client.get('/api/system/health?site=MSA').json()['database'],'ok')

    def test_fixture_plugin_threshold_and_idempotency(self):
        self.login()
        payload={'event_id':'fixture-one','camera_id':'MSA-DEMO-01','usecase':'ANPR – Number Plates','confidence':0.5,'severity':'High','metadata':{'plate':'DEMO-1234'}}
        result=self.client.post('/api/demo/events',json=payload)
        self.assertEqual(result.status_code,200,result.text)
        self.assertFalse(result.json()['accepted'])
        payload['confidence']=0.95
        result=self.client.post('/api/demo/events',json=payload)
        self.assertEqual(result.status_code,200,result.text)
        self.assertTrue(result.json()['accepted'])
        self.assertFalse(result.json()['duplicate'])
        self.assertTrue(self.client.post('/api/demo/events',json=payload).json()['duplicate'])
        payload['event_id']='fixture-two'
        self.assertIn('cooldown',self.client.post('/api/demo/events',json=payload).json()['reason'])
        payload['confidence']=2
        self.assertEqual(self.client.post('/api/demo/events',json=payload).status_code,422)
        self.login('viewer.demo','Viewer@123')
        payload['confidence']=0.95
        self.assertEqual(self.client.post('/api/demo/events',json=payload).status_code,403)

if __name__=='__main__':unittest.main()
