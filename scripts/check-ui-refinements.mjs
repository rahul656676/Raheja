import assert from'node:assert/strict';
import{readFileSync}from'node:fs';
import{matchesIncident,isTodayIST,incidentFacts}from'../src/incident-ui.js';
import{USE_CASES}from'../src/permissions.js';
const now=Date.parse('2026-12-28T19:00:00Z'); // Dec 29, 00:30 IST
const baseline={period:'today',from:'',to:'',usecase:'All',severity:'All',status:'All',assessment:'All',building:'All',camera:'All',owner:'All',query:''};
const a={id:'MSA-15-1',usecase:'ANPR – Number Plates',timestamp:'2026-12-28T18:45:00Z',severity:'High',status:'Open',assessment:'Pending',building:'Demo Building 1',camera:'Demo Camera 01',owner:'Demo operator'};
assert(isTodayIST(a.timestamp,now));assert(!isTodayIST('2026-12-28T18:15:00Z',now));
assert(matchesIncident(a,baseline,now));assert(!matchesIncident({...a,timestamp:'2026-12-28T18:15:00Z'},baseline,now));
assert(matchesIncident(a,{...baseline,status:'Open',severity:'High'},now));assert(!matchesIncident(a,{...baseline,status:'Resolved'},now));
assert(matchesIncident(a,{...baseline,status:'Resolved'},now,'Overview',{ignoreSummary:true}));
assert(!matchesIncident(a,{...baseline,camera:'Demo Camera 02'},now,'Overview',{ignoreSummary:true}));
assert(matchesIncident(a,{...baseline,period:'all'},now));assert(!matchesIncident({...a,severity:'Low'},baseline,now,'Critical Alerts'));
assert(matchesIncident(a,{...baseline,period:'custom',from:'2026-12-29T00:00',to:'2026-12-29T01:00'},now));assert(!matchesIncident(a,{...baseline,period:'custom',from:'2026-12-29T02:00',to:'2026-12-29T01:00'},now));
for(const name of USE_CASES){const facts=incidentFacts({...a,usecase:name});assert(facts.specific.length>=2,name);assert(/^9\d%$/.test(facts.confidence));}
const source=readFileSync(new URL('../src/operations.jsx',import.meta.url),'utf8');assert(source.includes('incident-drawer'));assert(source.includes('active-filter-chips'));assert(!source.includes('SavedFilters'));
assert(!readFileSync(new URL('../src/monitors.jsx',import.meta.url),'utf8').includes('SavedFilters'));
console.log('Passed IST midnight boundaries, quick date/custom ranges, summary filtering, camera filters, critical scope, details for all 22 use cases and saved-view removal.');
