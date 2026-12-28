"""Independent TOPFORCE application services; only fictional fixtures are shared with the UI."""
import json
import math
import re
import uuid
from urllib.parse import urlparse
from fastapi import HTTPException
from .database import ROOT, FIXTURE, all_rows, get, now, password_hash, put

FIX = json.loads(FIXTURE.read_text(encoding='utf-8'))
CASES = FIX['usecases']
ROLES={'super_admin':'Super Admin','site_admin':'Site Admin','supervisor':'Supervisor','operator':'Operator','auditor':'Auditor','viewer':'Viewer'}
SCOPES={'MSA':[209,24,26,41,0,24,1,40,47,0,7,43,4,4,4,0,7,12,27,15,12,0], 'MSG':[71,0,59,10,0,33,19,17,13,5,10,3,0,1,1,1,0,40,15,13,9,1]}

def fail(message, status=400):
    raise HTTPException(status, message)

def can_see(user, site, case=None):
    return bool(user and site in SCOPES and (user['role']=='super_admin' or site in user['sites']) and (not case or case in CASES and (user['role']=='super_admin' or case in user['usecases'])))

def scope(user, site, case=None):
    if not can_see(user,site,case): fail('Access denied for this campus or use case.',403)

def role(user, roles):
    if user['role'] not in roles: fail('Your role cannot perform this action.',403)

def config_access(user, site):
    role(user, ['super_admin','site_admin'])
    scope(user,site)

def text(value, name, limit=500, required=True):
    if not isinstance(value,str) or (required and not value.strip()) or len(value)>limit: fail(f'Invalid {name}.')
    return value.strip()

def audit(db, user, action, detail, site=None, result='Success'):
    row={'id':str(uuid.uuid4()),'actorId':user['id'] if user else None,'time':now(),'site':site,'user':f"{user['name']} ({user['username']})" if user else 'Signed out','role':ROLES.get(user['role'],'Guest') if user else 'Guest','action':action,'detail':str(detail)[:500],'result':result,'ip':'Local backend session'}
    db.execute('INSERT INTO audit VALUES(?,?,?,?,?,?)',(row['id'],row['time'],site,row['actorId'],action,json.dumps(row)))
    return row

def visible_cameras(db,user):
    visible=[]
    for cam in all_rows(db,'cameras'):
        if not can_see(user,cam['site']): continue
        assigned=[c for c in cam['usecases'] if can_see(user,cam['site'],c)]
        if not assigned: continue
        visible.append({**cam,'usecases':assigned,'thresholds':{c:cam['thresholds'].get(c,75) for c in assigned},'roi':cam.get('roi',[]) if 'ANPR – Number Plates' in assigned else [],'roiClosed':cam.get('roiClosed',False) if 'ANPR – Number Plates' in assigned else False})
    return visible

def visible_audit(db,user):
    rows=[json.loads(r['data']) for r in db.execute('SELECT data FROM audit ORDER BY time DESC LIMIT 3000')]
    return [r for r in rows if (r['site'] is None or can_see(user,r['site'])) and (user['role'] in ['super_admin','site_admin','auditor'] or r['actorId']==user['id'])][:1000]

def bootstrap(db,user):
    alerts=[a for a in all_rows(db,'alerts') if can_see(user,a['site'],a['usecase'])]
    cameras=visible_cameras(db,user)
    requests=[r for r in all_rows(db,'requests') if can_see(user,r['site'],r['usecase']) and (user['role'] in ['super_admin','site_admin','supervisor'] or r['actorId']==user['id'])]
    events=[e for e in all_rows(db,'events') if can_see(user,e['site'],e['usecase'])]
    users=[json.loads(r['data']) for r in db.execute('SELECT data FROM users')] if user['role']=='super_admin' else [user]
    locations=all_rows(db,'locations')
    settings=all_rows(db,'settings')
    sites=[s for s in SCOPES if can_see(user,s)]
    rules={s:(get(db,'settings','escalation:'+s) or {}).get('rules',[]) for s in sites}
    return {'user':user,'users':users,'alerts':alerts,'audit':visible_audit(db,user),'workflow':{'changes':{},'events':events,'requests':requests},'configuration':{'cameras':{s:[c for c in cameras if c['site']==s] for s in sites},'locations':{s:[l for l in locations if l['site']==s] for s in sites},'profiles':{s:(get(db,'settings','profile:'+s) or {}) for s in sites}},'escalation':rules,'connections':{s:(get(db,'settings','connection:'+s) or {'site':s,'status':'Not connected','lastTest':None}) for s in sites},'sites':[s for s in all_rows(db,'sites') if can_see(user,s['id'])],'serverTime':now(),'mode':'local_backend'}

def user_save(db,actor,draft):
    role(actor,['super_admin'])
    uid=draft.get('id') or str(uuid.uuid4())
    existing_row=db.execute('SELECT * FROM users WHERE id=?',(uid,)).fetchone()
    existing=json.loads(existing_row['data']) if existing_row else None
    username=text(draft.get('username'),'username',40)
    if not re.fullmatch(r'[a-zA-Z0-9._-]{3,40}',username): fail('Username must be 3–40 letters, digits, dots, underscores or dashes.')
    name=text(draft.get('name'),'name',80)
    if draft.get('role') not in ROLES: fail('Invalid role.')
    sites=draft.get('sites');cases=draft.get('usecases')
    if not isinstance(sites,list) or not sites or any(s not in SCOPES for s in sites): fail('Assign valid campuses.')
    if not isinstance(cases,list) or not cases or any(c not in CASES for c in cases): fail('Assign valid use cases.')
    if draft.get('enabled') not in [True,False]: fail('Invalid account state.')
    duplicate=db.execute('SELECT id FROM users WHERE username=? COLLATE NOCASE',(username,)).fetchone()
    if duplicate and duplicate['id']!=uid: fail('Username already exists.',409)
    if uid==actor['id'] and (draft['role']!='super_admin' or not draft['enabled']): fail('You cannot remove your own Super Admin access.')
    admins=[json.loads(r['data']) for r in db.execute('SELECT data FROM users')]
    if existing and existing['role']=='super_admin' and (not draft['enabled'] or draft['role']!='super_admin') and len([u for u in admins if u['role']=='super_admin' and u['enabled']])<=1: fail('Keep one active Super Admin.')
    user={'id':uid,'username':username,'name':name,'role':draft['role'],'sites':list(dict.fromkeys(sites)),'usecases':list(dict.fromkeys(cases)),'enabled':draft['enabled'],'createdAt':existing['createdAt'] if existing else now(),'lastLogin':existing.get('lastLogin') if existing else None}
    password=existing_row['password'] if existing else password_hash('Test@123')
    db.execute('INSERT INTO users VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET username=excluded.username,data=excluded.data',(uid,username,password,json.dumps(user)))
    if existing and any(existing[k]!=user[k] for k in ['enabled','role','sites','usecases']): db.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
    audit(db,actor,'User updated' if existing else 'User created',username,actor['sites'][0])
    return user

def polygon_valid(points):
    if not isinstance(points,list) or not 3<=len(points)<=12: return False
    if any(not isinstance(p,dict) or any(not isinstance(p.get(k),(int,float)) or not math.isfinite(p[k]) or not 0<=p[k]<=1 for k in ['x','y']) for p in points): return False
    if len({(p['x'],p['y']) for p in points})!=len(points): return False
    def cross(a,b,c):return(b['x']-a['x'])*(c['y']-a['y'])-(b['y']-a['y'])*(c['x']-a['x'])
    def between(a,b,c):return min(a['x'],b['x'])-1e-8<=c['x']<=max(a['x'],b['x'])+1e-8 and min(a['y'],b['y'])-1e-8<=c['y']<=max(a['y'],b['y'])+1e-8
    for i,a in enumerate(points):
        b=points[(i+1)%len(points)]
        for j in range(i+1,len(points)):
            if j==i+1 or (i==0 and j==len(points)-1):continue
            c,d=points[j],points[(j+1)%len(points)]
            c1,c2,c3,c4=cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
            if c1*c2<0 and c3*c4<0 or any(abs(v)<1e-8 and between(*args) for v,args in [(c1,(a,b,c)),(c2,(a,b,d)),(c3,(c,d,a)),(c4,(c,d,b))]): return False
    return abs(sum(a['x']*points[(i+1)%len(points)]['y']-points[(i+1)%len(points)]['x']*a['y'] for i,a in enumerate(points)))>.0001

def camera_save(db,actor,draft):
    site=draft.get('site');config_access(actor,site)
    existing=get(db,'cameras',draft.get('id',''))
    if existing and existing['site']!=site: fail('Camera campus cannot be changed.',409)
    if existing and not any(can_see(actor,site,c) for c in existing['usecases']):fail('Camera unavailable.',403)
    name=text(draft.get('name'),'camera name',80);building=text(draft.get('building'),'building',80)
    rtsp=text(draft.get('rtsp'),'demo RTSP URL',300);url=urlparse(rtsp)
    if url.scheme not in ['rtsp','rtsps'] or not url.hostname or not url.hostname.endswith('.invalid') or url.username or url.password:fail('Use a reserved .invalid RTSP hostname without credentials.')
    cases=draft.get('usecases')
    if not isinstance(cases,list) or not cases or any(c not in CASES or not SCOPES[site][CASES.index(c)] or not can_see(actor,site,c) for c in cases):fail('Choose assigned in-scope use cases.')
    if draft.get('direction') not in ['IN','OUT','BOTH']:fail('Invalid gate direction.')
    cooldown=draft.get('cooldown',120)
    if not isinstance(cooldown,(int,float)) or not math.isfinite(cooldown) or not 0<=cooldown<=3600:fail('Invalid cooldown.')
    anpr='ANPR – Number Plates';helmet='Helmet Compliance';points=draft.get('roi',[])
    if anpr in cases and points and (not draft.get('roiClosed') or not polygon_valid(points)):fail('Finish a valid ROI polygon.')
    hidden=[c for c in existing['usecases'] if not can_see(actor,site,c)] if existing else []
    selected=list(dict.fromkeys(cases+hidden));prior=existing or {}
    cam={**prior,'id':prior.get('id') or site+'-DEMO-'+uuid.uuid4().hex[:8],'site':site,'name':name,'building':building,'zone':text(draft.get('zone','Demo zone'),'zone',80,False),'rtsp':rtsp,'usecases':selected,'thresholds':{c:prior.get('thresholds',{}).get(c,75) for c in selected},'direction':draft['direction'] if can_see(actor,site,anpr) else prior.get('direction','BOTH'),'cooldown':cooldown if can_see(actor,site,helmet) else prior.get('cooldown',120),'enabled':bool(draft.get('enabled',True)),'roi':(points if anpr in cases else []) if can_see(actor,site,anpr) else prior.get('roi',[]),'roiClosed':bool(draft.get('roiClosed') and anpr in cases) if can_see(actor,site,anpr) else prior.get('roiClosed',False),'status':prior.get('status','Online'),'fps':prior.get('fps',25),'latency':prior.get('latency',95),'resolution':'1920 × 1080'}
    put(db,'cameras',cam['id'],cam,site)
    audit(db,actor,'Camera configuration updated' if existing else 'Demo camera created',name,site)
    return next(c for c in visible_cameras(db,actor) if c['id']==cam['id'])

def event(db,alert,actor,title,detail):
    row={'id':str(uuid.uuid4()),'alertId':alert['id'],'site':alert['site'],'usecase':alert['usecase'],'time':now(),'actor':actor['name'],'title':title,'detail':detail}
    put(db,'events',row['id'],row,alert['site'],alert['usecase'])

def alert_for(db,user,aid):
    row=get(db,'alerts',aid)
    if not row:fail('Incident not found.',404)
    scope(user,row['site'],row['usecase'])
    return row

def command(db,user,op,p):
    if op=='users.save':return user_save(db,user,p['draft'])
    if op=='cameras.save':return camera_save(db,user,p['draft'])
    if op=='cameras.delete':
        site=p.get('site');config_access(user,site);cam=get(db,'cameras',p.get('id'))
        if not cam or cam['site']!=site:fail('Camera not found.',404)
        if not all(can_see(user,site,c) for c in cam['usecases']):fail('All camera capabilities must be assigned before deletion.',403)
        db.execute('DELETE FROM cameras WHERE id=?',(cam['id'],));audit(db,user,'Demo camera deleted',cam['name'],site);return {'deleted':cam['id']}
    if op=='cameras.cases':
        site=p.get('site');config_access(user,site)
        cam=next((c for c in visible_cameras(db,user) if c['id']==p.get('id') and c['site']==site),None)
        if not cam:fail('Camera unavailable.',404)
        return camera_save(db,user,{**cam,'usecases':p.get('names')})
    if op in ['cameras.threshold','cameras.batch']:
        site=p.get('site');config_access(user,site);value=p.get('value')
        if not isinstance(value,int) or not 1<=value<=99:fail('Threshold must be an integer from 1 to 99.')
        cameras=visible_cameras(db,user);changed=0
        for visible in cameras:
            if visible['site']!=site or (op=='cameras.threshold' and visible['id']!=p.get('id')) or (op=='cameras.batch' and visible['id'] not in p.get('ids',[])):continue
            names=[p.get('name')] if op=='cameras.threshold' else visible['usecases']
            cam=get(db,'cameras',visible['id'])
            for name in names:
                if name not in visible['usecases']:fail('Use case unavailable for calibration.',403)
                cam['thresholds'][name]=value;changed+=1
            put(db,'cameras',cam['id'],cam,site)
        if not changed:fail('No matching assigned camera use cases.',404)
        audit(db,user,'Sensitivity saved',f'{changed} settings · {value}%',site);return changed
    if op=='locations.save':
        site=p.get('site');config_access(user,site);d=p['draft'];uid=d.get('id') or str(uuid.uuid4());previous=get(db,'locations',uid)
        if previous and previous['site']!=site:fail('Location belongs to another campus.',403)
        if d.get('timezone') not in ['Asia/Kolkata','UTC']:fail('Invalid timezone.')
        result={'id':uid,'site':site,'name':text(d.get('name'),'location name',80),'address':text(d.get('address'),'address',160),'timezone':d['timezone']};put(db,'locations',uid,result,site);audit(db,user,'Site location saved',result['name'],site);return result
    if op=='preferences.save':
        site=p.get('site');config_access(user,site);d=p['draft']
        if any(not isinstance(d.get(k),int) or not low<=d[k]<=3650 for k,low in [('retention',1),('logs',180)]):fail('Invalid retention settings.')
        result={'site':site,'retention':d['retention'],'logs':d['logs'],'masking':bool(d.get('masking')),'timezone':'Asia/Kolkata'};put(db,'settings','profile:'+site,result,site);audit(db,user,'Campus preferences saved','Local configuration',site);return result
    if op=='escalation.save':
        site=p.get('site');config_access(user,site);rules=p.get('rules')
        if not isinstance(rules,list) or len(rules)!=3 or {r.get('severity') for r in rules}!={'High','Medium','Low'}:fail('Provide High, Medium and Low rules.')
        for r in rules:
            for level in ['l1','l2','l3']:text(r.get(level),'escalation recipient',80)
            if any(not isinstance(r.get(k),int) for k in ['l1mins','l2mins','l3mins']) or not 0<=r['l1mins']<=r['l2mins']<=r['l3mins']<=10080:fail('Escalation timings must satisfy L1 ≤ L2 ≤ L3.')
            if r.get('report') not in ['Hourly summary','Daily summary','Weekly summary']:fail('Invalid report frequency.')
        put(db,'settings','escalation:'+site,{'site':site,'rules':rules},site);audit(db,user,'Escalation matrix saved','Alert/report routing preferences',site);return rules
    if op=='connections.test':
        site=p.get('site');config_access(user,site);result={'site':site,'status':'Demo reachable','lastTest':now(),'mode':'simulation'};put(db,'settings','connection:'+site,result,site);audit(db,user,'Connection simulated','No external host contacted',site);return result
    if op=='alerts.acknowledge':
        role(user,['super_admin','site_admin','supervisor','operator']);a=alert_for(db,user,p.get('id'))
        if a['status']!='Open':fail('Only open incidents can be acknowledged.',409)
        a.update(status='Acknowledged',actedBy=user['name']);put(db,'alerts',a['id'],a,a['site'],a['usecase']);event(db,a,user,'Alert acknowledged','Initial response recorded.');audit(db,user,'Alert acknowledged',a['id'],a['site']);return a
    if op=='requests.create':
        role(user,['super_admin','site_admin','supervisor','operator']);a=alert_for(db,user,p.get('id'));d=p.get('proposed',{});note=text(d.get('justification'),'justification')
        if d.get('status') not in ['Open','Acknowledged','Resolved'] or d.get('assessment') not in ['Pending','Confirmed','False alarm']:fail('Invalid proposed status or assessment.')
        owner=text(d.get('owner'),'owner',80)
        if any(r['alertId']==a['id'] and r['status']=='Pending' for r in all_rows(db,'requests')):fail('This incident already has a pending action.',409)
        r={'id':str(uuid.uuid4()),'alertId':a['id'],'site':a['site'],'usecase':a['usecase'],'actorId':user['id'],'actor':user['name'],'createdAt':now(),'status':'Pending','note':note,'proposed':{'status':d['status'],'assessment':d['assessment'],'owner':owner,'justification':note}}
        put(db,'requests',r['id'],r,a['site'],a['usecase']);event(db,a,user,'Action submitted for approval',note);audit(db,user,'Approval requested',a['id'],a['site']);return r
    if op=='requests.decide':
        role(user,['super_admin','site_admin','supervisor']);r=get(db,'requests',p.get('id'))
        if not r:fail('Request not found.',404)
        scope(user,r['site'],r['usecase'])
        if r['status']!='Pending':fail('Request already decided.',409)
        if r['actorId']==user['id']:fail('A different approver must review this request.',403)
        decision=p.get('decision');note=text(p.get('note'),'decision reason')
        if decision not in ['Approved','Rejected']:fail('Invalid decision.')
        r.update(status=decision,decidedAt=now(),decidedBy=user['name'],decisionNote=note);put(db,'requests',r['id'],r,r['site'],r['usecase']);a=alert_for(db,user,r['alertId'])
        if decision=='Approved':a.update(**r['proposed'],actedBy=r['actor'],approvedBy=user['name']);put(db,'alerts',a['id'],a,a['site'],a['usecase'])
        event(db,a,user,'Action '+decision.lower(),note);audit(db,user,'Action '+decision.lower(),a['id']+' · '+note,r['site']);return r
    fail('Unknown operation.',404)
