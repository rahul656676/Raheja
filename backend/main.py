import csv
import hashlib
import io
import json
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from fastapi import FastAPI, Depends, HTTPException, Request, Response, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from . import database as database
from .database import ROOT, all_rows, get, initialize, now, password_matches, transaction
from .service import audit, bootstrap, can_see, command, config_access, fail, role, scope, visible_audit, visible_cameras, alert_for, CASES, ROLES

COOKIE='topforce_session'

@asynccontextmanager
async def lifespan(app):
    initialize()
    yield

app=FastAPI(title='TOPFORCE Local API',version='1.0.0',lifespan=lifespan,description='Independent local-only dummy-data backend. No live inference, NVR, federation or external delivery is enabled.')

@app.exception_handler(RequestValidationError)
async def validation_error(request, error):
    # Do not echo raw request bodies, especially passwords, in validation responses.
    return JSONResponse({'detail':'Invalid request fields. Check the API schema.'},status_code=422)

@app.middleware('http')
async def local_boundary(request:Request,call_next):
    if request.url.path.startswith('/api/'):
        host=request.headers.get('host','').split(':')[0]
        if host not in ['127.0.0.1','localhost','testserver']:return JSONResponse({'detail':'Local host required.'},status_code=403)
        if request.method not in ['GET','HEAD','OPTIONS']:
            origin=request.headers.get('origin')
            if origin and origin.rstrip('/')!=str(request.base_url).rstrip('/'):return JSONResponse({'detail':'Same-origin request required.'},status_code=403)
            if request.headers.get('x-topforce-client')!='local-ui':return JSONResponse({'detail':'Application request header required.'},status_code=403)
            if not request.headers.get('content-length','0').isdigit():return JSONResponse({'detail':'Invalid request length.'},status_code=400)
            if int(request.headers.get('content-length','0') or '0')>131072:return JSONResponse({'detail':'Request too large.'},status_code=413)
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='same-origin'
    if request.url.path.startswith('/api/'):response.headers['Cache-Control']='no-store'
    return response

def actor(request:Request):
    token=request.cookies.get(COOKIE)
    if not token:fail('Sign in to the local backend.',401)
    key=hashlib.sha256(token.encode()).hexdigest()
    with transaction() as db:
        row=db.execute('SELECT s.*,u.data FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?',(key,)).fetchone()
        if not row or row['expires_at']<now():fail('Session expired. Sign in again.',401)
        user=json.loads(row['data'])
        if not user['enabled']:fail('Account disabled.',401)
        db.execute('UPDATE sessions SET last_seen=?,expires_at=? WHERE token_hash=?',(now(),(datetime.now(timezone.utc)+timedelta(minutes=15)).isoformat().replace('+00:00','Z'),key))
        return user

class Login(BaseModel):
    username:str=Field(min_length=1,max_length=40)
    password:str=Field(min_length=1,max_length=128)

class Command(BaseModel):
    op:str=Field(min_length=1,max_length=60)
    payload:dict[str,Any]=Field(default_factory=dict)

@app.get('/api/health')
def health():
    return {'status':'ok','backend':True,'mode':'local','app':'topforce','version':'1.0.0','inference':'not_connected','delivery':'simulation','serverTime':now()}

@app.get('/api/demo-accounts')
def accounts():
    # These are intentionally public synthetic test credentials, never real accounts.
    return [{'id':u['id'],'username':u['username'],'name':u['name'],'role':u['role'],'sites':u['sites'],'enabled':True} for u in database.json.loads(database.FIXTURE.read_text())['users']]

@app.post('/api/auth/login')
def login(body:Login,response:Response):
    username=body.username.strip().lower();failure=None;user=None
    with transaction() as db:
        attempt=db.execute('SELECT * FROM login_attempts WHERE username=?',(username,)).fetchone()
        if attempt and attempt['blocked_until'] and attempt['blocked_until']>now():failure=('Too many attempts. Try again in one minute.',429)
        else:
            row=db.execute('SELECT * FROM users WHERE username=? COLLATE NOCASE',(username,)).fetchone()
            user=json.loads(row['data']) if row else None
            valid=bool(row and user['enabled'] and password_matches(body.password,row['password']))
            if not valid:
                # Do an equivalent password check for missing users to avoid a trivial timing difference.
                if not row:password_matches(body.password, DUMMY_HASH)
                failures=(attempt['failures'] if attempt else 0)+1
                blocked=(datetime.now(timezone.utc)+timedelta(minutes=1)).isoformat().replace('+00:00','Z') if failures>=5 else None
                db.execute('INSERT INTO login_attempts VALUES(?,?,?) ON CONFLICT(username) DO UPDATE SET failures=excluded.failures,blocked_until=excluded.blocked_until',(username,failures if failures<5 else 0,blocked))
                audit(db,user,'Login failed','Invalid credentials or disabled account',user['sites'][0] if user else None,'Failed')
                failure=('Incorrect username/password or account disabled.',401)
            else:
                db.execute('DELETE FROM login_attempts WHERE username=?',(username,))
                token=secrets.token_urlsafe(32);key=hashlib.sha256(token.encode()).hexdigest();stamp=now()
                db.execute('DELETE FROM sessions WHERE expires_at<?',(stamp,))
                db.execute('INSERT INTO sessions VALUES(?,?,?,?)',(key,user['id'],(datetime.now(timezone.utc)+timedelta(minutes=15)).isoformat().replace('+00:00','Z'),stamp))
                user['lastLogin']=stamp;db.execute('UPDATE users SET data=? WHERE id=?',(json.dumps(user),user['id']))
                audit(db,user,'Login success','Local backend session started',user['sites'][0]);snapshot=bootstrap(db,user)
    if failure:fail(*failure)
    response.set_cookie(COOKIE,token,httponly=True,samesite='strict',max_age=900,path='/api')
    return snapshot

DUMMY_HASH=database.password_hash('non-account-password')

@app.get('/api/auth/me')
def me(user=Depends(actor)):
    return user

@app.get('/api/bootstrap')
def boot(response:Response,request:Request,user=Depends(actor)):
    response.set_cookie(COOKIE,request.cookies[COOKIE],httponly=True,samesite='strict',max_age=900,path='/api')
    with transaction() as db:return bootstrap(db,user)

@app.post('/api/auth/logout')
def logout(request:Request,response:Response,user=Depends(actor)):
    with transaction() as db:
        audit(db,user,'Logout','Local backend session ended',user['sites'][0])
        db.execute('DELETE FROM sessions WHERE token_hash=?',(hashlib.sha256(request.cookies[COOKIE].encode()).hexdigest(),))
    response.delete_cookie(COOKIE,path='/api')
    return {'ok':True}

@app.post('/api/commands')
def commands(body:Command,user=Depends(actor)):
    try:
        with transaction() as db:
            result=command(db,user,body.op,body.payload)
            # User edits can change scope immediately, so re-read before constructing the response.
            current=json.loads(db.execute('SELECT data FROM users WHERE id=?',(user['id'],)).fetchone()['data'])
            return {'result':result,'state':bootstrap(db,current)}
    except HTTPException as error:
        draft=body.payload.get('draft')
        denied_site=body.payload.get('site') or (draft.get('site') if isinstance(draft,dict) else None)
        with transaction() as db:
            audit(db,user,'Action rejected',body.op,denied_site if can_see(user,denied_site) else None,'Failed')
        raise error
    except (KeyError,TypeError,ValueError) as e:fail('Invalid command payload.',422)
    except sqlite3.IntegrityError:fail('Conflict with an existing record.',409)

class Activity(BaseModel):
    action:str=Field(min_length=1,max_length=80)
    detail:str=Field(default='',max_length=500)
    site:str|None=None

@app.post('/api/audit/activity')
def record_activity(body:Activity,user=Depends(actor)):
    if body.site:scope(user,body.site)
    # Domain writes are logged in their transactions. Client activity is labelled and cannot impersonate another actor.
    with transaction() as db:return audit(db,user,'UI · '+body.action,body.detail,body.site)

@app.get('/api/audit')
def audit_list(site:str|None=None,action:str|None=None,user=Depends(actor)):
    if site:scope(user,site)
    with transaction() as db:return [r for r in visible_audit(db,user) if (not site or r['site']==site) and (not action or r['action']==action)]

@app.get('/api/sites')
def sites(user=Depends(actor)):
    with transaction() as db:return [s for s in all_rows(db,'sites') if can_see(user,s['id'])]

@app.get('/api/cameras')
def cameras(site:str|None=None,user=Depends(actor)):
    if site:scope(user,site)
    with transaction() as db:return [c for c in visible_cameras(db,user) if not site or c['site']==site]

@app.get('/api/usecases')
def usecases(site:str,user=Depends(actor)):
    from .service import SCOPES
    scope(user,site)
    return [{'id':str(i+1),'name':c,'plannedStreams':SCOPES[site][i],'pluginStatus':'demo_only'} for i,c in enumerate(CASES) if can_see(user,site,c) and SCOPES[site][i]]

def filtered(db,user,site,usecase,camera,period,date_from,date_to,status,severity,q,sort):
    if site:scope(user,site)
    if usecase and usecase not in CASES:fail('Unknown use case.')
    if sort not in ['newest','oldest','severity','unresolved']:fail('Invalid sort order.')
    def parse(v):
        if not v:return None
        try:
            dt=datetime.fromisoformat(v.replace('Z','+00:00'))
            return dt.replace(tzinfo=timezone(timedelta(hours=5,minutes=30))) if dt.tzinfo is None else dt
        except ValueError:fail('Invalid date/time.')
    lower,upper=parse(date_from),parse(date_to)
    if lower and upper and lower>upper:fail('From must be earlier than To.')
    if period not in ['all','1h','24h','7d','today','custom']:fail('Invalid time range.')
    clock=datetime.now(timezone.utc);window={'1h':3600,'24h':86400,'7d':604800}.get(period)
    records=[]
    for a in all_rows(db,'alerts'):
        if not can_see(user,a['site'],a['usecase']) or site and a['site']!=site or usecase and a['usecase']!=usecase or camera and a['camera']!=camera or status and a['status']!=status or severity and a['severity']!=severity:continue
        stamp=parse(a['timestamp'])
        if window and (clock-stamp).total_seconds()>window or period=='today' and stamp.astimezone(timezone(timedelta(hours=5,minutes=30))).date()!=clock.astimezone(timezone(timedelta(hours=5,minutes=30))).date() or lower and stamp<lower or upper and stamp>upper:continue
        if q and q.lower() not in ' '.join(str(a.get(k,'')) for k in ['id','usecase','camera','building','owner']).lower():continue
        records.append(a)
    if sort=='severity':records.sort(key=lambda a:({'High':3,'Medium':2,'Low':1}[a['severity']],a['timestamp']),reverse=True)
    elif sort=='unresolved':records.sort(key=lambda a:(a['status']=='Resolved',a['timestamp']))
    else:records.sort(key=lambda a:a['timestamp'],reverse=sort=='newest')
    return records

@app.get('/api/alerts')
@app.get('/api/images')
def alerts(site:str|None=None,usecase:str|None=None,camera:str|None=None,period:str='all',date_from:str|None=None,date_to:str|None=None,status:str|None=None,severity:str|None=None,q:str='',sort:str='newest',offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=1000),user=Depends(actor)):
    with transaction() as db:
        records=filtered(db,user,site,usecase,camera,period,date_from,date_to,status,severity,q,sort)
        return {'total':len(records),'records':records[offset:offset+limit]}

@app.get('/api/alerts/{alert_id}')
def alert_details(alert_id:str,user=Depends(actor)):
    with transaction() as db:
        a=alert_for(db,user,alert_id)
        return {'alert':a,'timeline':[e for e in all_rows(db,'events') if e['alertId']==alert_id]}

@app.get('/api/evidence/{alert_id}')
def evidence(alert_id:str,user=Depends(actor)):
    with transaction() as db:alert_for(db,user,alert_id)
    # Exact known sample only: no user-supplied path or basename fallback.
    path=ROOT/'public/assets/demo-evidence.png'
    if not path.is_file():fail('Evidence unavailable.',404)
    return FileResponse(path,media_type='image/png',headers={'Cache-Control':'private, no-store'})

@app.get('/api/reports')
def reports(site:str|None=None,usecase:str|None=None,camera:str|None=None,period:str='all',date_from:str|None=None,date_to:str|None=None,status:str|None=None,severity:str|None=None,q:str='',sort:str='newest',format:str='json',columns:str='id,timestamp,site,usecase,camera,severity,status,owner',user=Depends(actor)):
    fields=columns.split(',');allowed={'id','timestamp','site','usecase','building','camera','severity','status','assessment','owner'}
    if not fields or len(set(fields))!=len(fields) or any(f not in allowed for f in fields):fail('Invalid report columns.')
    with transaction() as db:
        rows=filtered(db,user,site,usecase,camera,period,date_from,date_to,status,severity,q,sort)
        audit(db,user,'Report export',f'{len(rows)} records · {format}',site)
    records=[{f:r.get(f) for f in fields} for r in rows]
    if format=='json':return {'demo':True,'timezone':'Asia/Kolkata','columns':fields,'total':len(records),'records':records}
    if format!='csv':fail('Use CSV or JSON.')
    stream=io.StringIO();writer=csv.writer(stream);writer.writerow(fields)
    writer.writerows([("'"+str(r.get(f,''))) if str(r.get(f,'')).startswith(('=','+','-','@')) else r.get(f,'') for f in fields] for r in records)
    return Response('\ufeff'+stream.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="TOPFORCE-report.csv"'})

@app.get('/api/hourly')
def hourly(site:str,user=Depends(actor)):
    scope(user,site);clock=datetime.now(timezone.utc)
    with transaction() as db:rows=[a for a in all_rows(db,'alerts') if a['site']==site and can_see(user,site,a['usecase'])]
    result=[]
    for i in range(12):
        end=clock-timedelta(hours=11-i);start=end-timedelta(hours=1)
        group=[a for a in rows if start<=datetime.fromisoformat(a['timestamp'].replace('Z','+00:00'))<end]
        result.append({'start':start.isoformat(),'end':end.isoformat(),'total':len(group),'high':sum(a['severity']=='High' for a in group),'open':sum(a['status']=='Open' for a in group)})
    return {'timezone':'Asia/Kolkata','rows':result,'generatedAt':now()}

@app.get('/api/system/health')
def system_health(site:str,user=Depends(actor)):
    scope(user,site)
    with transaction() as db:
        cams=[c for c in visible_cameras(db,user) if c['site']==site];integrity=db.execute('PRAGMA quick_check').fetchone()[0]
    return {'site':site,'database':integrity,'backend':'operational','cameraReadings':'simulated','camerasTotal':len(cams),'camerasOnline':sum(c['enabled'] and c['status']=='Online' for c in cams),'inference':'not_connected','nvr':'not_connected','federation':'not_configured','reportDelivery':'simulation'}

@app.get('/api/plugins')
def plugins(user=Depends(actor)):
    from .plugins import REGISTRY
    return [{'name':c,'version':p.version,'enabled':False,'mode':'fixture_adapter','requires':'live model and camera integration'} for c,p in REGISTRY.items() if user['role']=='super_admin' or c in user['usecases']]

class DemoEvent(BaseModel):
    event_id:str=Field(min_length=1,max_length=60,pattern=r'^[A-Za-z0-9_-]+$')
    camera_id:str=Field(min_length=1,max_length=80)
    usecase:str=Field(min_length=1,max_length=80)
    confidence:float=Field(ge=0,le=1,allow_inf_nan=False)
    severity:str='Medium'
    metadata:dict[str,Any]=Field(default_factory=dict)

@app.post('/api/demo/events')
def fixture_event(body:DemoEvent,user=Depends(actor)):
    from .plugins import REGISTRY,Detection
    role(user,['super_admin','site_admin'])
    if body.severity not in ['High','Medium','Low']:fail('Invalid severity.')
    if len(json.dumps(body.metadata))>4000:fail('Demo metadata is too large.')
    with transaction() as db:
        cam=get(db,'cameras',body.camera_id)
        if not cam:fail('Camera not found.',404)
        scope(user,cam['site'],body.usecase)
        if body.usecase not in cam['usecases'] or not cam['enabled']:fail('Camera capability is not enabled.',409)
        aid=cam['site']+'-EVENT-'+body.event_id
        previous=get(db,'alerts',aid)
        if previous:
            if previous.get('cameraId')!=cam['id'] or previous['usecase']!=body.usecase:fail('Event ID already used for another source.',409)
            return {'accepted':True,'duplicate':True,'alert':previous}
        detection=REGISTRY[body.usecase].evaluate(Detection(body.usecase,body.confidence,body.metadata),cam['thresholds'].get(body.usecase,75))
        if detection is None:return {'accepted':False,'reason':'Below configured confidence threshold.'}
        recent=[a for a in all_rows(db,'alerts') if a.get('cameraId')==cam['id'] and a['usecase']==body.usecase]
        if recent and (datetime.now(timezone.utc)-max(datetime.fromisoformat(a['timestamp'].replace('Z','+00:00')) for a in recent)).total_seconds()<cam.get('cooldown',120):return {'accepted':False,'reason':'Camera use-case cooldown active.'}
        row={'id':aid,'site':cam['site'],'cameraId':cam['id'],'camera':cam['name'],'building':cam['building'],'usecase':body.usecase,'timestamp':now(),'severity':body.severity,'status':'Open','initialStatus':'Open','assessment':'Pending','owner':'Demo · Shift operator','initialOwner':'Demo · Shift operator','note':'Synthetic fixture event. No actual model or camera inference.','snapshot_path':'demo-evidence.png',**detection}
        database.put(db,'alerts',aid,row,cam['site'],body.usecase)
        audit(db,user,'Demo event ingested',aid,cam['site'])
        return {'accepted':True,'duplicate':False,'alert':row}

@app.post('/api/admin/backup')
def backup(user=Depends(actor)):
    role(user,['super_admin']);directory=database.DB_PATH.parent/'backups';directory.mkdir(exist_ok=True)
    filename='topforce-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-')+secrets.token_hex(3)+'.db'
    with sqlite3.connect(database.DB_PATH) as source,sqlite3.connect(directory/filename) as dest:
        source.backup(dest);result=dest.execute('PRAGMA integrity_check').fetchone()[0]
    with transaction() as db:audit(db,user,'Database backup','Created '+filename,user['sites'][0])
    return {'filename':filename,'integrity':result,'storedLocally':True}

# The same FastAPI process serves the built frontend for local use.
if (ROOT/'dist/assets').exists():app.mount('/assets',StaticFiles(directory=ROOT/'dist/assets'),name='assets')

@app.get('/{path:path}',include_in_schema=False)
def frontend(path:str):
    if path.startswith('api/'):fail('API endpoint not found.',404)
    index=ROOT/'dist/index.html'
    if not index.exists():return JSONResponse({'detail':'Run npm run build, then restart the local backend.'},status_code=503)
    return FileResponse(index)
