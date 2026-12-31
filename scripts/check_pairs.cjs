// Exercise the same comparison renderer used by the offline report.
const fs = require('node:fs')
const assert = require('node:assert/strict')
const html = fs.readFileSync('resumeprobe/viewer.html', 'utf8')
const js = html.split('<script>')[1].split('</script>')[0]
new Function(js.replace('__DATA__', '[]'))
class Row {
  children = []
  append(item) { this.children.push(item) }
  insertCell() { const cell = new Row(); this.append(cell); return cell }
}
const table = {
  replaceChildren() { this.rows = [] },
  insertRow() { const row = new Row(); this.rows.push(row); return row }
}
const panel = {}
const document = { createElement: () => ({}), querySelector: s => s === '#peers' ? table : panel }
const ref = {mode:'native', policy:'stable_key', contract:'dedupe', cut:'ticket.lost_ack',
  trace:['EXIT 73 / restart','native / start attempt 1','native / resume ticket'],
  effects:[[1,'ticket',null],[2,'notify',1]]}
const other = {...ref,mode:'scripted',trace:['EXIT 73 / restart','scripted / ticket']}
const batch = [ref,other,{...other,contract:'ignore'},{...other,cut:'notify.lost_ack'},{...other,policy:'adaptive'}]
const peers = new Function('document','runs',js.split('const runs=__DATA__;')[1].split('function select(')[0]+';return peers')(document,batch)
peers(ref)
assert.equal(panel.hidden,false)
assert.equal(table.rows.length,3)
assert.equal(table.rows[1].children[1].textContent,'native / resume ticket')
assert.equal(table.rows[2].children[3].textContent,'业务记录相同')
other.effects = [[1,'ticket',null],[2,'notify',99]]
peers(ref)
assert.equal(table.rows[2].children[3].textContent,'业务记录不同')
peers(batch[2])
assert.equal(panel.hidden,true)
assert.equal(table.rows.length,0)
console.log('Pair selection, resume point and wrong-target detection passed')
const budget = {}, details = {}
const batchDoc = { createElement: () => ({}), querySelector: s =>
  ({'#batch':panel,'#totals':table,'#budget':budget,'#allruns':details})[s] }
const renderBatch = new Function('document','runs',js.split('const runs=__DATA__;')[1].split('if(typeof batchSummary')[0]+';return showBatch')(batchDoc,[])
renderBatch({completed:1,trials:2,pending:1,unknown:[],reserved:3,limit:4,
  groups:[{label:'provider',policy:'adaptive',correct:1,trials:1,duplicates:0,rejected:0,held:0,
    error:0,responses:2,requests:2,p95_ms:0,tokens:null}]})
assert.equal(table.rows[1].children[8].textContent,0)
assert.equal(table.rows[1].children[9].textContent,'—')
assert.equal(details.open,false)
assert.match(budget.textContent,/3 \/ 4/)
const historyBox = {children:[],replaceChildren(){this.children=[]},append(b){this.children.push(b)}}
const snapshot = {}
const timelineDoc = {createElement:()=>({append(){},setAttribute(){}}),
  querySelector:s=>({'#attempts':historyBox,'#snapshot':snapshot,'#history':panel})[s]}
const timeline = new Function('document','runs',js.split('const runs=__DATA__;')[1].split('function select(')[0]+';return timeline')(timelineDoc,[])
timeline({attempts:[
  {attempt:0,planned_cut:'ticket.before_commit',exit_code:73,effects:[]},
  {attempt:1,planned_cut:'notify.lost_ack',exit_code:73,effects:ref.effects},
  {attempt:2,planned_cut:'none',exit_code:0,effects:[...ref.effects,[3,'notify',1]]}
]})
assert.match(snapshot.textContent,/#3/)
historyBox.children[1].onclick()
assert.match(snapshot.textContent,/#2/)
assert.doesNotMatch(snapshot.textContent,/#3/)
historyBox.children[0].onclick()
assert.match(snapshot.textContent,/无提交记录/)
timeline(ref)
assert.equal(panel.hidden,true)
assert.equal(snapshot.textContent,'')

const maps = new Row()
const heatDoc = {
  querySelector: () => maps,
  createElement: tag => tag === 'table' ? {
    rows:[], insertRow(){const row=new Row();this.rows.push(row);return row}
  } : {setAttribute(){},append(x){(this.children??=[]).push(x)}}
}
const heatmaps = new Function('document','runs',js.split('const runs=__DATA__;')[1].split('function show(tab')[0]+';return heatmaps')(heatDoc,[])
let selected
const timed = [11,9,10].flatMap(a=>[10,11,9].map(b=>({
  ...ref,ttl_ms:10,restart_ms:[a,b],ok:a<10&&b<10,
  effects:[...ref.effects,...(a>=10?[[3,'ticket',null]]:[]),...(b>=10?[[4,'notify',1]]:[])]
})))
heatmaps(timed,(_,r)=>{selected=r.restart_ms})
assert.deepEqual(selected,[10,10])
const cells = maps.children[0].children[1].rows
assert.equal(cells[2].children[2].children[0].textContent,'2 / 2')
assert.equal(cells[1].children[1].children[0].className,'pass')
cells[1].children[3].children[0].onclick()
assert.deepEqual(selected,[9,11])
assert.equal(cells[1].children[3].children[0].textContent,'1 / 2')
console.log('Retention grid, boundary selection and mixed waits passed')
