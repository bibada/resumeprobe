// Exercise the same comparison renderer used by the offline report.
const fs = require('node:fs')
const assert = require('node:assert/strict')
const html = fs.readFileSync('resumeprobe/viewer.html', 'utf8')
const js = html.split('<script>')[1].split('</script>')[0]
new Function(js.replace('__DATA__', '[]'))
class Row {
  children = []
  append(item) { this.children.push(item) }
  insertCell() { const cell = {}; this.append(cell); return cell }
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
