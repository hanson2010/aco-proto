// Keeps the page up to date: asks the server, draws, and carries out what a person clicks.
import {S, api, keep, showRun, ownLanguage, t, T, esc, ic, nm, clock, moment, colon, comma, may, roleOf, stateOf} from './core.js'
import {mount, nameOf, tip} from './draw.js'
import {PAGES, SPEEDS, panel, fitWall, wallAge} from './pages.js'
import {blank, notice, hint, passwordForm} from './parts.js'
import {context, mark} from './agent.js'

const $ = selector => document.querySelector(selector)
const NAV = [['overview', 'layout-dashboard'], ['supervisor', 'user-check'], ['engineer', 'tool'], ['simulation', 'player-play'],
  ['reviews', 'clipboard-check'], ['settings', 'settings'], ['help', 'help-circle']]
const MOVED = {incidents: 'supervisor', maintenance: 'engineer'} // pages of earlier versions, for bookmarks
const LATER = new Set(['overview', 'supervisor', 'engineer', 'incident']) // pages that show a run: hidden before the first
const EVERY = 2000 // milliseconds between two questions to the server

const early = () => S.ran === false
const FIRST = {engineer: 'engineer', supervisor: 'supervisor'} // the page a role begins with; the others with the overview
const home = () => early() ? 'simulation' : FIRST[roleOf()] || 'overview'
const routeOf = () => {
  const [, name, id] = location.hash.split('/'), page = MOVED[name] || name, found = PAGES[page] ? page : FIRST[roleOf()] || 'overview'
  return early() && LATER.has(found) ? {page: 'simulation'} : {page: found, id}
}
const known = () => S.people.some(item => item.name == S.person)
// the wall can name its language in the address, #/wall/zh-CN, for a screen that keeps it whatever the browser chose
const LANGUAGES = ['en', 'zh-CN']
const languageOf = route => route.page == 'wall' && LANGUAGES.includes(route.id) ? route.id : ownLanguage()

// --- get

let turn = 0, loading = 0
async function load() {
  loading++
  try { await fetched() } finally { loading-- }
}
async function fetched() {
  const mine = ++turn
  let data, route
  try {
    if (S.ran == null && known()) await sense()
    route = routeOf()
    if (languageOf(route) != S.lang) {
      S.lang = languageOf(route)
      await texts()
    }
    if (location.hash.split('/')[1] != route.page) history.replaceState(null, '', `#/${[route.page, route.id].filter(Boolean).join('/')}`)
    data = await api(route.page, {run: S.run, number: ['incident', 'review'].includes(route.page) ? route.id : null,
      ...(route.page == 'overview' ? {chart_from: S.chart.from, chart_span: S.chart.span} : {})})
    if (data.chart) S.chart.from = data.chart.from  // the server keeps the chart within the flight plan
  } catch (problem) {
    if (S.lost) return strip()
    data = {failed: problem.refused, empty: problem.empty}
    route ??= routeOf()
  }
  if (mine != turn) return
  if (S.route && (S.route.page != route.page || S.route.id != route.id)) S.lines = {}
  Object.assign(S, {data, route})
  for (const found of Object.values(S.lines)) Object.assign(found, {stale: true, used: false})
  await detail()
  if (mine == turn) draw()
}

async function detail() {
  if (S.sheet?.members) S.sheet.states = inBox(S.sheet.members) || S.sheet.states
  if (S.sheet?.source) await exchanges(S.sheet).catch(() => {})  // the next question to the server tries again
  if (S.sheet?.agent) await informed(S.sheet).catch(() => {})
  if (!S.open) return
  const id = S.open
  try {
    const found = await api('resource', {id, run: S.data?.run?.number})
    if (S.open == id) S.detail = S.trail[S.at].detail = found
  } catch (problem) {
    say('refused', problem.refused, problem.resources)
    if (S.open == id) shut()
  }
}

/** Reads the data sources that the panel shows: source: {}, or {file, id} for one file and a resource. */
const exchanges = async sheet => {
  sheet.found = await api('sources', {...sheet.source, run: S.data?.run?.number})
  if (!sheet.source.file) sheet.title = t('data_sources')  // the language may be another one now
}

/** Reads what the panel of the agent shows beside the conversation. */
const informed = async sheet => { sheet.found = await api('agent') }

// --- the side panel: what it shows, and the way back

const shut = () => Object.assign(S, {open: null, sheet: null, detail: null, trail: [], at: -1})

/** Shows a place of the trail, scrolled to where it was left. */
function present(at) {
  const {open = null, sheet = null, detail = null, top = 0} = S.trail[at]
  Object.assign(S, {at, open, sheet, detail})
  draw()
  $('#drawer').scrollTop = top
}

/** The panel of each page that was left, so that it is there again on the way back: page -> {trail, at}. */
const panels = new Map()
const keyOf = ({page, id}) => `${page}/${id || ''}`
let here = keyOf(routeOf())

/** Another page: keeps the panel of the one left, and takes up the one that this page had. */
async function turnTo(route) {
  const talking = S.sheet?.agent && {sheet: S.sheet}
  if (S.route && keyOf(S.route) == here) leave()  // else the page left was not drawn yet, and its panel stands as it was kept
  if (S.trail.length) panels.set(here, {trail: S.trail, at: S.at})
  else panels.delete(here)
  shut()
  here = keyOf(route)
  const mine = here, kept = talking ? null : panels.get(here)
  if (talking) Object.assign(S, {trail: [talking], at: 0, sheet: talking.sheet})  // the conversation goes along
  if (kept) {
    const {open = null, sheet = null, detail = null} = kept.trail[kept.at]
    Object.assign(S, kept, {open, sheet, detail})
  }
  await load()
  if (!kept || mine != here || S.trail != kept.trail) return
  $('#drawer').scrollTop = S.trail[S.at].top || 0
  if (S.sheet?.args) await fresh()
}

const leave = () => { if (S.trail[S.at]) S.trail[S.at].top = $('#drawer').scrollTop }

/** The states of resources that share a box of the diagram on this page, or null when there is no such box. */
function inBox(members) {
  const box = S.data?.diagram?.boxes.find(one => one.resources.includes(members[0]))
  return box ? Object.fromEntries(members.map(id => [id, box.state == 'failing' ? 'abnormal' : box.state == 'at_risk' ? 'reached' : stateOf(id, {states: S.data.states})])) : null
}

/** What a sheet asked the server for, to know the same sheet again. */
const asked = sheet => sheet?.agent ? 'agent' : JSON.stringify(sheet?.args || sheet?.source || sheet?.group)

/** Opens a place, {open: resource} or {sheet}, after the one shown now; what was gone back from is forgotten. */
function visit(place) {
  leave()
  const now = S.trail[S.at], same = now && (place.open ? now.open == place.open : asked(place.sheet) && asked(now.sheet) == asked(place.sheet))
  S.trail = [...S.trail.slice(0, same ? S.at : S.at + 1), place].slice(-30)
  present(S.trail.length - 1)
}

/** Reads again what the panel shows. */
async function fresh() {
  const sheet = S.sheet
  if (S.open) await detail()
  else if (asked(sheet) && !sheet.group) {  // a group is drawn from the states of the page
    try {
      if (sheet.agent) await informed(sheet)
      else if (sheet.source) await exchanges(sheet)
      else sheet.found = (await api('show', {arguments: sheet.args})).lines
    } catch (problem) {
      say('refused', problem.refused, problem.resources)
      if (S.sheet == sheet) shut()
    }
  }
  draw()
}

const NO_AIRPORT = {offset: 0, resources: {}, types: {}, systems: {}, metrics: {}, plans: [], plans_refused: [], served_by: {}}

async function texts() {
  if (S.public) {  // on a server: the texts first, then who is signed in
    Object.assign(S, await api('texts'))
    try {
      Object.assign(S, await api('session'))
    } catch (problem) {
      if (!problem.signin && !problem.must_change) throw problem
    }
    if (!S.person || S.must_change) return void Object.assign(S, {people: [], names: null})
  }
  Object.assign(S, await api('people'))
  try {
    S.names = known() ? await api('names') : null
  } catch (problem) {
    if (!problem.empty) throw problem
    S.names = NO_AIRPORT  // nothing is loaded yet; the pages say so and offer the sample
  }
}

/** Texts of commands that stand on the page. */
async function embedded() {
  const wanted = Object.values(S.lines).filter(found => found.used && found.stale)
  if (!wanted.length) return
  await Promise.all(wanted.map(async found => {
    found.stale = false
    try { found.lines = (await api('show', {arguments: found.args})).lines; found.refused = null } catch (problem) { found.refused = problem.refused }
  }))
  draw()
}

/** Asks for the state of the database and the runs. Returns whether it moved. */
async function sense() {
  const {change, run, ran, unread, asking} = await api('state')
  S.answered = Date.now()  // the wall shows how old its data is
  const moved = change != S.change || ran != S.ran || JSON.stringify([run, asking]) != JSON.stringify([S.live, S.asking])
  if (unread != S.unread) { S.unread = unread; header() }
  Object.assign(S, {change, ran, live: run, asking})
  return moved
}

async function ask() {
  if (document.hidden || !known() || loading) return // a slow answer is never overtaken by the next question
  const before = S.lost
  try {
    if (await sense() || before) await load()
  } catch { if (!known()) draw(); else strip() }
}

// --- draw

const drawn = {}
function put(selector, html) {
  if (drawn[selector] === html) return
  drawn[selector] = html
  $(selector).innerHTML = html
}
/** Finds an element again after its page was drawn again. */
const sign = element => [element.tagName, JSON.stringify(element.dataset), element.name, element.value && element.type == 'checkbox' ? element.value : '', element.getAttribute('href'), element.closest('form')?.dataset.key].join('|')

function draw() {
  const active = document.activeElement
  if (active?.tagName == 'SELECT' && active.closest('main')) return void active.addEventListener('blur', draw, {once: true}) // it may be open
  const mark = active && active != document.body ? sign(active) : null, caret = mark && [active.selectionStart, active.selectionEnd]
  const walled = S.route?.page == 'wall'
  document.documentElement.dataset.theme = walled ? 'dark' : S.theme  // a wall is read in a dim room
  document.documentElement.lang = S.lang
  document.body.classList.toggle('walled', walled)  // without menu and strip (app.css)
  header()
  strip()
  if (!known()) put('#page', welcome())
  else if (S.data) {
    put('#page', S.data.failed ? notice(t('not_shown'), S.data.failed) + (S.data.empty ? sample() : '') : PAGES[S.route.page](S.data, S.route.id))
  }
  const beside = $('#drawer'), open = known() && Boolean(S.open || S.sheet)
  beside.hidden = !open
  // the body knows too: on a wide screen it makes room for the drawer (app.css)
  const wide = open && Boolean(S.sheet && !S.sheet.members && !S.sheet.group)
  beside.classList.toggle('wide', wide)
  document.body.classList.toggle('broad', wide)
  document.body.classList.toggle('docked', open)
  put('#drawer', open ? panel() : '')
  restore()
  // the gate chart scrolls where it was, or to a little before now the first time
  const chart = document.querySelector('.gantt-body')
  if (chart) chart.scrollLeft = S.chart.left ?? Math.max(0, Number(chart.dataset.now || 0) - 120)
  const again = mark && !active.isConnected && [...document.querySelectorAll('a,button,input,select,textarea,summary,g.node,g.spot')].find(element => sign(element) == mark)
  if (again) {
    again.focus({preventScroll: true})
    try { if (caret[0] != null) again.setSelectionRange(...caret) } catch { /* fields such as dates have no caret */ }
  }
  mount()
  if (walled) fitWall()
  embedded()
}

/** Puts back what was typed. */
function restore() {
  for (const form of document.querySelectorAll('form[data-key]')) {
    const typed = S.typed[form.dataset.key]
    for (const one of typed ? form.elements : []) {
      if (!(one.name in typed)) continue
      if (one.type == 'checkbox') one.checked = typed[one.name].includes(one.value)
      else one.value = typed[one.name][0] ?? ''
    }
  }
}

function header() {
  const page = routeOf().page, here = {incident: 'supervisor', review: 'reviews'}[page] || page, run = S.data?.run
  const older = S.run != null && !['help', 'settings'].includes(page)  // the browser remembers the choice, so the way back is always here
  put('#top', `<a class="mark" href="#/${home()}">ACO</a><nav>${known() ? NAV.filter(([name]) => !early() || !LATER.has(name)).map(([name, icon]) => `<a href="#/${name}" ${here == name ? 'aria-current="page"' : ''}>${ic(icon)}${T(name)}</a>`).join('') : ''}</nav>
    <div class="tools">${known() ? `<button class="btn lite agent" data-agent="{}">${ic('sparkles')}${T('agent')}</button>` : ''}${known() && S.unread ? `<a class="btn lite bell" href="#/settings" aria-label="${T('unread', {count: S.unread})}" data-tip="${T('unread', {count: S.unread})}">${ic('bell')}<b class="num">${S.unread}</b></a>` : ''}${known() ? S.public ? `<span class="who">${ic('user')}${esc(S.person)} (${esc(S.people.find(item => item.name == S.person).role_name)})</span><button class="btn lite" data-signout>${T('signout')}</button>`
      : `<label class="who">${ic('user')}<select data-person aria-label="${T('person')}">${S.people.map(item => `<option value="${esc(item.name)}" ${item.name == S.person ? 'selected' : ''}>${esc(item.name)} (${esc(item.role_name)})</option>`).join('')}</select></label>` : ''}
    <span class="seg"><button data-lang="en" aria-pressed="${S.lang == 'en'}">EN</button><button data-lang="zh-CN" aria-pressed="${S.lang == 'zh-CN'}">中文</button></span>
    <button class="btn lite solo" data-theme-to aria-label="${T('theme')}">${ic(S.theme == 'light' ? 'moon' : 'sun')}</button></div>
    <div class="clock">${run && S.names ? `<b class="num">${clock(run.now, true)}</b>` : ''}<div class="small sub">${older ? `<b class="older">${T('run')} ${S.run} · ${T('older_run')}</b>` : run ? T('clock_run', {run: run.number, date: moment(run.now).slice(0, 10)}) : T('simulated')}${hint('simulated')}${older ? ` <button class="plain link" data-look="">${T('latest_run')}</button>` : ''}</div></div>`)
}

/** What concerns the whole page: the connection, the active run, and what waits for people. */
function strip() {
  if (S.lost == 'restarted' && routeOf().page == 'wall') return location.reload()  // nobody stands at the wall to click
  const {live, data} = S, run = data?.run, parts = []
  if (S.lost) parts.push(`<span>${T(S.lost)}</span>${S.lost == 'restarted' ? `<button class="btn lite" data-reload>${ic('refresh')}${T('reload')}</button>` : ''}`)
  if (live.active) {
    parts.push(`<span class="pulse"></span><span>${T('run_goes_on')}</span>${may('run') ? `<select data-speed aria-label="${T('speed')}">${SPEEDS.map(([value, key]) => `<option value="${value}" ${live.speed == value ? 'selected' : ''}>${T(key)}</option>`).join('')}</select>
      <button class="btn lite" data-stop>${ic('player-stop')}${T('stop_run')}</button>` : ''}`)
  } else if (live.error) parts.push(`<span>${T('run_failed')}${colon()}${esc(live.error)}</span>`)
  if (S.asking) parts.push(`${mark()}<span class="pulse"></span><span>${T(`asking_${S.asking.task}`, S.asking.incident && {number: S.asking.incident})}</span><a href="#/incident/${S.asking.incident}">${T('open')}</a>`)
  const asks = !live.active && run?.asks || []
  asks.forEach((item, place) => parts.push(`<span><b>${T('ask_cause', {number: item.number})}</b> ${esc(item.text)}</span><a class="btn main lite" href="#/incident/${item.number}">${ic('user-check')}${T('ask_look')}</a>${
    place == asks.length - 1 && !run.actions && may('run') ? `<button class="btn lite" data-continue="${run.number}">${ic('player-play')}${T('ask_go_on')}</button>` : ''}`))
  const checks = !live.active && run?.checks || []
  for (const item of checks) {
    parts.push(item.late ? `<span><b>${T('check_late', {order: item.order})}</b> ${esc(nm(item.resource))}</span><a class="btn main lite" href="#/engineer">${ic('tool')}${T('check_enter')}</a>${
      !run.actions && !asks.length && may('run') ? `<button class="btn lite" data-continue="${run.number}">${ic('player-play')}${T('check_go_on')}</button>` : ''}`
      : `<span>${T('check_going', {name: nm(item.resource), time: clock(item.due, true), order: item.order})}</span>`)
  }
  if (!live.active && run?.state == 'waiting' && may('go_on', run) && !stops(run)) {
    parts.push(`<span>${run.paused_for ? T(`paused_${run.paused_for[0]}`, {number: run.paused_for[1]}) : T('paused_hand')}</span><button class="btn main lite" data-continue="${run.number}">${ic('player-play')}${T('continue')}</button>`)
  }
  put('#strip', parts.map(part => `<div>${part}</div>`).join(''))
}

/** With no airport loaded: an admin can load the sample here, the same data as the commands of the README. */
const sample = () => `<div class="blank"><h1>${T('sample')}</h1><p class="sub">${T('sample_about')}</p>${may('manage')
  ? `<div class="row"><button class="btn main" data-sample>${ic('download')}${T('sample_load')}</button></div>` : `<p class="sub">${T('sample_needs_admin')}</p>`}</div>`

const signin = () => S.must_change
  ? blank({title: t('password_change'), text: t('password_first'), actions: passwordForm(true)})
  : !S.can_sign_in  // nobody has a password yet: how the first admin is made, on the server
  ? blank({title: t('signin'), text: t('signin_nobody'), code: ['python -m aco person NAME --role admin', 'python -m aco password NAME --by NAME']})
  : blank({title: t('signin'), text: t('signin_about'), actions: `<form class="form" data-signin>
    <label><span>${T('name')}</span><input name="name" autocomplete="username" required></label>
    <label><span>${T('password')}</span><input name="password" type="password" autocomplete="current-password" required></label>
    <div class="row"><button class="btn main">${ic('user-check')}${T('signin')}</button></div></form>`})

const welcome = () => S.public ? signin() : S.people.length
  ? blank({title: t('who'), text: t('no_passwords'), actions: S.people.map(item =>
    `<button class="btn" data-be="${esc(item.name)}">${ic('user')}${esc(item.name)} <span class="sub">${esc(item.role_name)}</span></button>`).join('')})
  : blank({title: t('who'), text: t('nobody_yet'), code: 'python -m aco person NAME --role admin'})

let quiet
/** resources: those that the texts are about, shown as links to them. */
function say(kind, found, resources = []) {
  clearTimeout(quiet)
  const box = $('#said')
  box.hidden = !found?.length
  box.className = kind
  const links = resources.length ? `<p>${resources.map(name => `<button class="plain" data-r="${esc(name)}">${esc(nm(name))}</button>`).join(comma())}</p>` : ''
  box.innerHTML = `<div>${(found || []).slice(0, 6).map(text => `<p>${esc(text)}</p>`).join('')}${links}</div><button class="btn lite solo" data-quiet aria-label="${T('close')}">${ic('x')}</button>`
  if (kind == 'done') quiet = setTimeout(() => { box.hidden = true }, 8000)
}

// --- change

let busy = false
/** sheet: title under which a long answer is shown. Returns whether it worked. */
async function carryOut(request, sheet) {
  if (busy) return false
  busy = true
  const wait = setTimeout(() => say('wait', [t('working')]), 600)
  try {
    const found = await request()
    clearTimeout(wait)
    if (sheet) {
      visit({sheet: {title: sheet, found: found.lines}})
      say('done', null)
    } else say('done', found.lines ? found.lines.map(([, text]) => text).slice(0, 4) : null)
    if (found.speed != null) S.live = found
    return true
  } catch (problem) {
    clearTimeout(wait)
    if (!problem.refused) throw problem
    say('refused', problem.refused, problem.resources)
    return false
  } finally {
    busy = false
    await load()
  }
}

const command = (args, sheet) => carryOut(() => api('do', {arguments: args}, true), sheet)
const background = values => carryOut(() => api('run', values, true))

async function reader() {
  await texts()
  // another person or language: only what is shown now is read again, the rest is forgotten
  panels.clear()
  if (S.trail.length) Object.assign(S, {trail: [S.trail[S.at]], at: 0})
  if (asked(S.sheet)) await fresh()
  await load()
  if (!known()) draw()
}

async function become(name) {
  keep('person', name)
  Object.assign(S, {view: null, talk: []})
  const language = S.people.find(item => item.name == name)?.language
  if (language) keep('lang', language)
  await reader()
}

/** Signs in, or changes the password; then the pages as for that person. */
async function entered(form, values) {
  const changing = 'password' in form.dataset
  if (changing && values.get('new') != values.get('again')) return say('refused', [t('password_differ')])
  try {
    const found = changing ? await api('password', {old: values.get('old'), new: values.get('new')}, true)
      : await api('signin', {name: values.get('name'), password: values.get('password')}, true)
    if (found.refused) return say('refused', found.refused)
    Object.assign(S, {person: found.person, must_change: found.must_change})
    say('done', changing ? [t('password_changed')] : null)
    form.reset()
    await reader()
    const language = S.people.find(item => item.name == S.person)?.language
    if (language && language != S.lang) { keep('lang', language); await reader() }
  } catch (problem) { say('refused', problem.refused || [String(problem)]) }
}

async function showSheet(args, title) {
  visit({sheet: {args, title}})
  await fresh()
}

/** Opens the agent and, with a task or a question, asks. It does not hold up the page: an answer can take a minute. */
async function talk({args, label, question} = {}) {
  const about = context()  // before the panel turns to the agent
  if (!S.sheet?.agent) {
    visit({sheet: {agent: true, title: t('agent')}})
    await fresh()
  }
  if (!label && !question || S.talk.some(item => item.waits)) return
  const last = S.talk.findLast(item => item.number && !item.task), who = S.person
  args ??= ['ask', ...Object.entries({incident: about.incident, resource: about.resource, run: about.run, after: last?.number}).filter(([, value]) => value).map(([name, value]) => `--${name}=${value}`), '--', question || label]
  const item = {question: question || label, task: args[0] != 'ask', waits: true}
  S.talk.push(item)
  const show = () => { draw(); if (S.sheet?.agent) $('#drawer').scrollTop = $('#drawer').scrollHeight }
  show()
  try {
    item.lines = (await api('do', {arguments: args}, true)).lines
    item.number = Number(item.lines.map(([, text]) => text.match(/aco judge (\d+) --right/)?.[1]).find(Boolean)) || null
  } catch (problem) { item.refused = problem.refused || [String(problem)] }
  item.waits = false
  if (who != S.person) return
  if (S.sheet?.agent) await informed(S.sheet).catch(() => {})
  show()
}

async function save(args) {
  try {
    const found = await api('export', {arguments: args}), link = document.createElement('a')
    link.href = URL.createObjectURL(found.document)
    link.download = found.name
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 60000)
    say('done', [t('exported', {file: found.name})])
  } catch (problem) { say('refused', problem.refused, problem.resources) }
}

/** Fills the fields of a form into its arguments; an empty field leaves its argument out. */
function filled(form) {
  const values = new FormData(form)
  return JSON.parse(form.dataset.args).flatMap(part => {
    const place = part.match(/^(.*)@(\w+)$/)
    if (!place) return [part]
    const value = values.getAll(place[2]).map(one => one.trim()).filter(Boolean).join(',')
    // Without any tick the choice is empty, which is something else than no answer.
    return value || form.querySelector(`[type=checkbox][name=${place[2]}]`) ? [place[1] + value] : []
  })
}

/** Whether a waiting run needs people before it goes on. */
const stops = run => run.actions || run.asks.length || run.checks.some(item => item.late)

/** After a decision with data-go the run goes on by itself, unless something else waits for people. */
async function goOn() {
  const run = S.data?.run
  if (!S.live.active && run?.state == 'waiting' && may('go_on', run) && !stops(run)) await ACTIONS.continue(run.number)
}

const ACTIONS = {
  do: async (value, data) => {
    if (await command(JSON.parse(value), data.answer) && 'go' in data) await goOn()
  },
  sheet: (value, data) => showSheet(JSON.parse(value), data.title),
  source: async (value, data) => {
    visit({sheet: {source: JSON.parse(value), title: data.title}})
    await fresh()
  },
  speakers: value => { S.speakers = value == 'yes'; draw() },  // the data sources by protocol, or who speaks for whom
  export: value => save(JSON.parse(value)),
  agent: value => talk(JSON.parse(value)),
  anew: () => { S.talk = []; draw() },
  r: async id => {
    visit({open: id})
    await fresh()
  },
  step: async by => {  // back or forward in the panel
    leave()
    present(S.at + Number(by))
    await fresh()
  },
  jump: part => {  // to a part of the panel, beneath its head
    const beside = $('#drawer')
    beside.scrollTo({top: beside.querySelector(`[data-part="${part}"]`).offsetTop - beside.querySelector('.top').offsetHeight - 6, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'})
  },
  box: number => {
    const box = S.data.diagram.boxes[number]
    visit({sheet: {title: nameOf(box), members: box.resources, states: inBox(box.resources)}})
  },
  group: value => visit({sheet: {group: JSON.parse(value)}}),  // a type or an owning system of the overview
  grouping: value => { S.grouping = value; draw() },
  close: () => { shut(); draw() },
  help: topic => { location.hash = `#/help/${topic}` },
  kind: kind => {  // the topic about types, with this one
    S.kind = kind
    if (location.hash == '#/help/model_types') draw()
    else location.hash = '#/help/model_types'
  },
  signout: async () => {
    await api('signout', {}, true).catch(() => {})
    Object.assign(S, {person: null, people: [], names: null, data: null, must_change: false, talk: []})
    shut()
    panels.clear()
    draw()
  },
  reset: async name => {
    try {
      const found = await api('reset', {name}, true)
      if (found.refused) throw found
      say('note', [t('password_given', found)])
    } catch (problem) { say('refused', problem.refused) }
  },
  filter: value => { S.filter = S.filter == value ? null : value; draw() },
  view: value => { S.view = value; draw() },
  plan: value => { S.plan = value; draw() },
  explain: value => { S.explain = value; draw(); $('.story')?.scrollIntoView({block: 'nearest'}) },
  lang: async value => {
    if (value == S.lang) return
    keep('lang', value)
    say('done', null)
    if (known()) await api('own', {language: value}, true).catch(() => {})
    await reader()
  },
  themeTo: () => { keep('theme', S.theme == 'light' ? 'dark' : 'light'); draw() },
  be: become,
  look: value => { showRun(value ? Number(value) : null); Object.assign(S.chart, {from: 0, left: null}); load() },
  chart: value => { S.chart.from = value == 'now' ? 0 : S.chart.from + Number(value); S.chart.left = null; load() },  // the gate chart's time
  continue: value => background({do: 'continue', run: Number(value), speed: S.live.speed}),
  stop: () => background({do: 'stop'}),
  quiet: () => { $('#said').hidden = true },
  sample: async () => { if (await carryOut(() => api('sample', {}, true))) await reader() },  // the names of the airport are new
  reload: () => location.reload(),
}

/** Every element with a data- attribute named like an action. */
const CLICKED = Object.keys(ACTIONS).map(name => `[data-${name.replace(/[A-Z]/g, letter => `-${letter.toLowerCase()}`)}]`).join()

document.addEventListener('click', event => {
  for (let element = event.target.closest(CLICKED); element;) {
    const name = Object.keys(ACTIONS).find(name => name in element.dataset)
    return void ACTIONS[name](element.dataset[name], element.dataset)
  }
})
document.addEventListener('submit', async event => {
  event.preventDefault()
  const form = event.target, values = new FormData(form)
  if ('signin' in form.dataset || 'password' in form.dataset) return entered(form, values)
  if (form.dataset.talk) {  // a task with a field, such as a date
    if (S.talk.some(item => item.waits)) return
    delete S.typed[form.dataset.key]
    return talk({args: filled(form), label: [form.dataset.talk, ...values.values()].join(' ')})
  }
  if ('talk' in form.dataset) {
    const question = values.get('question').trim()
    if (!question || S.talk.some(item => item.waits)) return
    delete S.typed.agent
    form.reset()
    return talk({question})
  }
  const done = 'run' in form.dataset
    ? await background({do: 'start', scenario: values.get('scenario'), seed: Number(values.get('seed')), speed: Number(values.get('speed')), ask_cause: values.has('ask_cause')})
    : await command(filled(form), form.dataset.answer)
  if (!done) return
  delete S.typed[form.dataset.key]
  for (const fold of [...S.opened]) if (form.closest(`[data-fold="${CSS.escape(fold)}"]`)) S.opened.delete(fold)
  form.reset()
  if ('run' in form.dataset) {
    S.explain = null
    showRun(null)
    location.hash = '#/overview'
  } else draw()
  if ('go' in form.dataset && S.data?.run?.paused_for) await goOn()  // not when somebody stopped it
})
document.addEventListener('input', event => {
  const form = event.target.closest('form[data-key]')
  if (form) (S.typed[form.dataset.key] ||= {})[event.target.name] = new FormData(form).getAll(event.target.name)
  const whole = form?.querySelector(`[data-whole="${CSS.escape(event.target.name)}"]`)  // the whole text of a choice that the field cuts off
  if (whole) whole.textContent = event.target.selectedOptions?.[0]?.text || ''
})
document.addEventListener('change', async event => {
  const {dataset, value} = event.target
  if (event.target.tagName == 'SELECT') event.target.blur() // otherwise the page waits with drawing until the field is left
  if (event.target.name == 'scenario') { S.explain = null; draw() }  // with the explanation of this one
  if ('person' in dataset) await become(value)
  if ('speed' in dataset) await background({do: 'speed', speed: Number(value)})
  if ('role' in dataset) await command(['person', `--role=${value}`, '--', dataset.role])
  if ('figure' in dataset) { S.typed.figure = {name: value}; draw() }
  if ('span' in dataset) { S.chart.span = Number(value); S.chart.left = null; load() }
  if ('topic' in dataset) location.hash = `#/help/${value}`
  if ('own' in dataset) {
    S.view = null
    await carryOut(() => api('own', {view: value}, true))
    Object.assign(S, await api('people'))
  }
})
document.addEventListener('toggle', event => {
  const key = event.target.dataset?.fold
  if (key) S.opened[event.target.open ? 'add' : 'delete'](key)
}, true)
document.addEventListener('keydown', event => {
  if (event.key == 'Enter' && !event.shiftKey && !event.isComposing && event.target.closest?.('form[data-talk]') && event.target.matches('textarea')) {
    event.preventDefault()
    event.target.form.requestSubmit()
  } else if (event.key == 'Escape' && (S.open || S.sheet)) ACTIONS.close()
  else if (event.key == 'Escape' && S.plan_up && S.route?.page == 'overview' && !event.target.matches?.('input,textarea,select')) ACTIONS.plan(S.plan_up)
  if ((event.key == 'Enter' || event.key == ' ') && event.target.matches?.('g.node,g.spot')) {
    event.preventDefault()
    event.target.dispatchEvent(new MouseEvent('click', {bubbles: true}))
  }
})
document.addEventListener('mousemove', event => tip(event.target.closest?.('[data-tip]')?.dataset.tip, event))
// with the keyboard: the explanation of an ⓘ mark or of a marked text shows while it has the focus
document.addEventListener('focusin', event => {
  const found = event.target.closest?.('.hint[data-tip], .tipped'), place = found?.getBoundingClientRect()
  tip(found?.dataset.tip, place ? {clientX: place.left, clientY: place.bottom} : event)
})
document.addEventListener('focusout', event => { if (event.target.closest?.('.hint, .tipped')) tip('', event) })
document.addEventListener('scroll', event => { if (event.target.classList?.contains('gantt-body')) S.chart.left = event.target.scrollLeft }, true)
addEventListener('resize', () => { mount(); if (S.route?.page == 'wall') fitWall() })
addEventListener('hashchange', () => {
  scrollTo(0, 0)
  header()
  const late = setTimeout(() => $('#page').classList.add('late'), 250)
  turnTo(routeOf()).finally(() => { clearTimeout(late); $('#page').classList.remove('late') })
})
document.addEventListener('visibilitychange', ask)
addEventListener('storage', event => {  // another page of the browser shows another run: so does this one
  if (event.key != 'aco.run') return
  S.run = Number(event.newValue) || null
  Object.assign(S.chart, {from: 0, left: null})
  load()
})

document.documentElement.dataset.theme = S.theme
S.lang = languageOf(routeOf())
try {
  await texts()
  if (!known()) draw()
  else {
    await sense()
    await load()
  }
} catch (problem) { say('refused', problem.refused || [String(problem)]) }
setInterval(ask, EVERY)
setInterval(() => {  // the age of the data on the wall grows also when ACO does not answer
  const age = document.getElementById('wall-age')
  if (age) [age.className, age.textContent] = wallAge()
}, 1000)
