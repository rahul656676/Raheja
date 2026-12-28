import assert from 'node:assert/strict';
import {readFileSync,mkdirSync} from 'node:fs';
import {build} from 'esbuild';
import {renderToStaticMarkup} from 'react-dom/server';
import React from 'react';
function storage(){const map=new Map();return{getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,String(v)),removeItem:k=>map.delete(k)}}
globalThis.localStorage=storage();globalThis.sessionStorage=storage();globalThis.window=Object.assign(new EventTarget(),{innerWidth:1440});
const source=readFileSync(new URL('../src/main.jsx',import.meta.url),'utf8').replace("createRoot(document.getElementById('root')).render(<BackendGate><LoginGate><App/></LoginGate></BackendGate>);",'export {App};');
mkdirSync(new URL('../.tools',import.meta.url),{recursive:true});
await build({stdin:{contents:source,resolveDir:new URL('../src',import.meta.url).pathname.replace(/^\/(\w:)/,'$1'),loader:'jsx'},bundle:true,platform:'node',format:'esm',packages:'external',loader:{'.css':'empty'},outfile:new URL('../.tools/render-check.mjs',import.meta.url).pathname.replace(/^\/(\w:)/,'$1')});
const {App}=await import('../.tools/render-check.mjs');
const api=await import('../src/demo-identity.js');
const p=await import('../src/permissions.js');
for(const [username,password]of Object.entries(api.DEMO_PASSWORDS)){
 api.loginWithDemoCredentials(username,password);const user=api.activeDemoUser(),html=renderToStaticMarkup(React.createElement(App));
 assert(html.includes('/assets/topforce-logo.webp'),username+' logo');
 assert(html.includes('/assets/demo-evidence.png'),username+' evidence thumbnails');
 assert(html.indexOf('Coverage by use case')<html.indexOf('Incident filters'),username+' table ordering');assert(html.indexOf('Matching alerts')<html.indexOf('Coverage by use case'),username+' summary cards above coverage');assert.equal((html.match(/Click to filter demo incidents/g)||[]).length,4,username+' single set of summary cards');
 if(user.role!=='super_admin')assert(!html.includes('title="User Management"'),username+' account page hidden');
 if(user.role==='operator'){assert(!html.includes('Mindspace Gigaplex'));assert(!html.includes('title="Crowd Detection"'));assert(html.includes('title="ANPR – Number Plates"'));}
 for(const site of ['MSA','MSG'])for(const name of p.USE_CASES)assert.equal(p.canSee(user,site,name),p.allowedSites(user).includes(site)&&p.allowedCases(user).includes(name));
}
api.loginWithDemoCredentials('admin.demo','Super@123');
const restricted=api.saveDemoUser({username:'restricted.demo',name:'Restricted test',role:'viewer',sites:['MSG'],usecases:['Crowd Detection'],enabled:true},'MSA');
api.loginDemo(restricted.id,'MSG');const html=renderToStaticMarkup(React.createElement(App));
assert(html.includes('title="Crowd Detection"'));assert(!html.includes('title="ANPR – Number Plates"'));assert(!html.includes('Mindspace Airoli East'));
assert(!p.canReview(api.activeDemoUser()));assert(!p.canConfigure(api.activeDemoUser()));
assert(!p.canReadAudit(api.activeDemoUser(),{site:'MSA',actorId:restricted.id}));
assert(!p.canReadAudit(api.activeDemoUser(),{site:'MSG',actorId:'another-user'}));
console.log('Passed rendering for six roles, custom campus/use-case assignments, evidence assets, table ordering, hidden management links and audit isolation.');
