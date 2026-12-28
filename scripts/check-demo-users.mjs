import assert from 'node:assert/strict';
function memoryStorage(){const m=new Map();return{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}}
globalThis.localStorage=memoryStorage();globalThis.sessionStorage=memoryStorage();globalThis.window=new EventTarget();
const api=await import('../src/demo-identity.js');
assert.equal(api.activeDemoUser(),null);assert.throws(()=>api.loginWithDemoCredentials('admin.demo','wrong'),/Incorrect/);api.loginWithDemoCredentials('admin.demo','Super@123');assert.equal(api.activeDemoUser().role,'super_admin');
const created=api.saveDemoUser({username:'test.operator',name:'Demo test operator',role:'operator',sites:['MSA'],enabled:true},'MSA');
assert(api.readDemoUsers().some(u=>u.id===created.id));
assert.throws(()=>api.saveDemoUser({...created,username:'ADMIN.DEMO'},'MSA'),/already exists/);
api.loginWithDemoCredentials('test.operator','Test@123');assert.equal(api.activeDemoUser().role,'operator');
assert.throws(()=>api.saveDemoUser({username:'blocked.user',name:'Blocked',role:'viewer',sites:['MSA'],enabled:true},'MSA'),/Only Super Admin/);
api.logoutDemo('MSA');assert.equal(api.activeDemoUser(),null);assert.equal(sessionStorage.getItem('topforce_demo_credentials_verified'),null);
api.loginDemo('demo-user-0','MSA');
assert.throws(()=>api.saveDemoUser({...api.activeDemoUser(),role:'viewer'},'MSA'),/own Super Admin/);
api.saveDemoUser({...created,enabled:false},'MSA');
assert.throws(()=>api.loginDemo(created.id,'MSA'),/disabled/);
const audit=api.readDemoAudit();for(const action of ['User created','User updated','Login success','Login failed','Logout','User management denied'])assert(audit.some(a=>a.action===action),action);
assert(!api.readDemoUsers().some(u=>u.username==='blocked.user'));
api.loginWithDemoCredentials('siteadmin.demo','Site@123');assert.throws(()=>api.saveDemoUser({username:'siteadmin.blocked',name:'Blocked',role:'viewer',sites:['MSA'],enabled:true},'MSA'),/Only Super Admin/);
console.log('Passed creation, duplicate username, non-admin denial, logout, last-admin protection, disabled login and audit checks.');
