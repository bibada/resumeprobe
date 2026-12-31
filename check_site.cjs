// Exercise offline rendering logic without any browser or external dependencies.
const fs = require('node:fs')
const site = 'dist/site/'
function script(file) {
  const doc = fs.readFileSync(site + file, 'utf8')
  if (/__CASES__|__DATA__|deepseek-flash|api_key|<script src=/i.test(doc)) throw Error(file)
  return new Function(doc.split('<script>')[1].split('</script>')[0])
}
for (const file of fs.readdirSync(site)) script(file)
class Element {
  children = []
  options = [{}, {}]
  style = {}
  append(x) { this.children.push(x) }
  replaceChildren() { this.children = [] }
  setAttribute() {}
}
const nodes = {}
const get = key => nodes[key] ??= new Element()
global.document = {documentElement: {}, createElement: () => new Element(), querySelector: get}
get('#contract').value = 'dedupe'
script('index.html')()
let n = 0
for (let i = 0; i < 2; i++) {
  get('#lang').onclick()
  for (const contract of ['dedupe', 'ignore']) {
    get('#contract').value = contract
    get('#contract').onchange()
    for (let j = 0; j < 4; j++) {
      get('nav').children[j].onclick()
      const success = j === 3 || (j === 2 && contract === 'dedupe')
      if (get('#ledger').children.length !== (success ? 2 : 3)) throw Error(contract)
      n++
    }
  }
}
for (const link of get('.links').children) if (!fs.existsSync(site + link.href)) throw Error(link.href)
console.log(n, 'states checked, all links resolved')
