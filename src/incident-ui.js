export function isTodayIST(time,now=Date.now()){const date=t=>new Date(t+19800000).toISOString().slice(0,10);return date(Date.parse(time))===date(now)}
export function matchesIncident(a,f,now,page='Overview',{ignoreSummary=false}={}){const time=Date.parse(a.timestamp),periods={'1h':3600000,'24h':86400000,'7d':604800000};if(f.from&&f.to&&f.from>f.to)return false;if(f.period==='today'&&!isTodayIST(a.timestamp,now))return false;if(periods[f.period]&&time<now-periods[f.period])return false;if(f.period==='custom'&&((f.from&&time<Date.parse(f.from+'+05:30'))||(f.to&&time>Date.parse(f.to+'+05:30'))))return false;if(page==='Critical Alerts'&&a.severity!=='High')return false;return ['usecase','severity','status','assessment','building','camera','owner'].every(k=>(ignoreSummary&&['status','severity'].includes(k))||f[k]==='All'||a[k]===f[k])&&`${a.id} ${a.usecase} ${a.camera} ${a.owner}`.toLowerCase().includes(f.query.toLowerCase())}
export function incidentFacts(a){const n=Number(a.id.replace(/\D/g,''))||1;const specific={
 'Face Recognition – Blacklist':[['Match reference','DEMO-REF-'+n%100],['Human verification','Required before any action']],
 'Face Detection':[['Captured faces',String(n%4+1)],['Purpose','Demo search and review']],
 'Loitering':[['Dwell time',n%8+3+' minutes'],['Demo threshold','3 minutes']],
 'Perimeter Intrusion (PIDS)':[['Zone','Demo restricted boundary'],['Crossing','Entry into configured zone']],
 'Patrol & QRT Response':[['Checkpoint','Demo checkpoint '+n%8],['Response','Verification requested']],
 'Lone Working':[['People in zone','1'],['Isolation duration',n%12+5+' minutes']],
 'Hydrant Tampering':[['Asset','Demo hydrant '+n%10],['Event','Cabinet access detected']],
 'Fire & Smoke Detection':[['Detected category',n%2?'Smoke':'Flame'],['Zone','Demo electrical/service area']],
 'Evacuation Headcount':[['Assembly headcount',String(40+n%60)],['Verification','Demo manual check pending']],
 'Water Logging / Flooding':[['Zone','Demo pump room'],['Detection','Water accumulation']],
 'Traffic Congestion':[['Vehicles in zone',String(n%12+8)],['Duration',n%5+2+' minutes']],
 'Wrong-Side Driving':[['Observed direction','Against configured direction'],['Lane','Demo lane '+(n%3+1)]],
 'Accident Detection':[['Event','Possible vehicle incident'],['Verification','Operator review required']],
 'Helmet Compliance':[['Detected category','Helmet not detected'],['People in zone',String(n%3+1)]],
 'ANPR – Number Plates':[['Plate','DEMO-'+String(n%10000).padStart(4,'0')],['Direction',n%2?'IN':'OUT'],['Vehicle','Demo delivery vehicle']],
 'No Parking':[['Zone','Demo restricted parking'],['Stationary duration',n%10+4+' minutes']],
 'Stationary Vehicle':[['Vehicle','Demo vehicle '+n%30],['Dwell time',n%12+5+' minutes']],
 'Crowd Detection':[['Headcount',String(n%40+30)],['Demo threshold','30 people']],
 'Pet Movement':[['Category',n%2?'Dog':'Cat'],['Zone','Demo reception approach']],
 'Directional Headcount':[['IN',String(n%30+10)],['OUT',String(n%20+5)]],
 'Over-dimension Load':[['Object','Demo service trolley'],['Rule','Configured clearance exceeded']],
 'Waiting Time / Queue':[['Queue length',String(n%12+4)],['Average wait',n%9+2+' minutes']]
 };return {confidence:(91+n%9)+'%',specific:specific[a.usecase]||[['Detection','Demo event for operator review']]}}
