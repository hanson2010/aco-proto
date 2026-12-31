// What every part of the pages needs: the state of the page, texts, names, numbers, times and requests to the server.
const start = JSON.parse(document.documentElement.dataset.start)
const kept = name => { try { return localStorage.getItem('aco.' + name) } catch { return null } }

export const S = {
  // on a server the person is the one signed in, known from the server; on this computer the one chosen here
  public: start.public, person: start.public ? null : kept('person') || start.person, must_change: false, lang: kept('lang') || start.language,
  theme: kept('theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'),
  run: Number(kept('run')) || null, // an older run that a person looks at, in every page of the browser; null is the latest one
  chart: {from: 0, span: 360, left: null}, // the gate chart: seconds moved from now, minutes held, and where it is scrolled
  texts: {}, people: [], rights: {}, escalated: [], names: null, data: null, route: null, live: {active: false, speed: 30}, ran: null, plan: null, unread: 0, plan_up: null,
  talk: [], asking: null, // questions to the agent with their answers, and what ACO now asks the LLM by itself: {task, incident}
  open: null, detail: null, sheet: null, // the side panel: a resource, or a title with lines or resources, or a group: {by: 'type' or 'system', key}
  trail: [], at: -1, // what the panel showed since it was opened: {open or sheet, detail, top}, and which of them it shows now
  filter: null, grouping: 'type', speakers: false, explain: null, view: null, kind: null, typed: {}, opened: new Set(), lines: {}, said: null, lost: null,
}

/** Show an older run, or with null the latest, in this page and the others of the browser (they hear of it as a change of storage). */
export function showRun(value) {
  S.run = value
  try { value == null ? localStorage.removeItem('aco.run') : localStorage.setItem('aco.run', value) } catch { /* only this page then */ }
}

/** The language that the reader chose, or the server's. */
export const ownLanguage = () => kept('lang') || start.language

export function keep(name, value) {
  S[name] = value
  try { localStorage.setItem('aco.' + name, value) } catch { /* the choice then lasts until the page is closed */ }
}

export async function api(name, values = {}, change = false) {
  const query = new URLSearchParams()
  if (!change) {
    for (const [key, value] of Object.entries(values)) for (const one of [value].flat()) if (one != null) query.append(key, one)
  }
  let answer
  try {
    answer = await fetch(`/api/${name}${query.size ? '?' + query : ''}`, {
      method: change ? 'POST' : 'GET', body: change ? JSON.stringify(values) : undefined,
      headers: {'X-ACO-Key': start.key, 'X-ACO-Person': encodeURIComponent(S.person || ''), 'X-ACO-Language': S.lang},
    })
  } catch {
    S.lost = 'lost'
    throw {refused: [t('lost')]}
  }
  S.lost = answer.status == 403 ? 'restarted' : null
  if (S.lost) throw {refused: [t('restarted')]}
  if (answer.status == 401) {  // the sign-in has ended, or a one-time password has to be changed first
    const found = await answer.json()
    if (found.signin) Object.assign(S, {person: null, people: []})
    S.must_change = Boolean(found.must_change)
    throw found
  }
  if (name == 'export' && answer.headers.get('Content-Disposition')) {
    return {name: answer.headers.get('Content-Disposition').match(/"(.+)"/)[1], document: await answer.blob()}
  }
  const found = await answer.json()
  if (found.refused) throw found
  return found
}

// --- texts

/** The text in the language of the reader. With a count of 1 a text of its own may exist. */
export function t(key, values = {}) {
  const one = values.count === 1 && S.texts[`web.${key}_one`]
  return (one || (S.texts[`web.${key}`] ?? key)).replace(/\{\{(\w+)\}\}/g, (_, name) => values[name] ?? '')
}
export const esc = text => String(text ?? '').replace(/[&<>"']/g, sign => `&#${sign.charCodeAt()};`)
export const T = (key, values) => esc(t(key, values))
export const ic = name => `<i class="i" style="--i:url(/vendor/icons/${name}.svg)"></i>`
export const nf = value => value == null ? '–' : Number(value).toLocaleString('en', {maximumFractionDigits: Math.abs(value) < 10 ? 2 : 1})
export const comma = () => S.lang.startsWith('zh') ? '，' : ', '
export const colon = () => S.lang.startsWith('zh') ? '：' : ': '

// --- times, always those of the airport

export const seconds = at => typeof at == 'number' ? at : Date.parse(at) / 1000
const local = at => new Date((seconds(at) + S.names.offset) * 1000).toISOString()
export const clock = (at, withSeconds) => local(at).slice(11, withSeconds ? 19 : 16)
export const moment = at => at == null ? '–' : `${local(at).slice(0, 10)} ${local(at).slice(11, 16)}`
/** Today of the run only the time, otherwise with the date. */
export const when = at => {
  const now = S.data?.run?.now
  return now && local(at).slice(0, 10) == local(now).slice(0, 10) ? clock(at, true) : moment(at)
}

// --- resources

export const resource = id => S.names.resources[id] || [id, id.split(':')[1], null, null]
export const nm = id => resource(id)[0]
export const type = id => S.names.types[resource(id)[1]] || ['', '', false]
/** The key of the owning system, or null. */
export const owner = id => resource(id)[5] || null
export const metric = (id, name) => S.names.metrics[resource(id)[1]]?.[name] || [name, '']
export const unit = text => !text || text == 'count' ? '' : ` ${text}`
export const roleOf = () => S.people.find(item => item.name == S.person)?.role
/** about: the incident, action or work order: a duty manager may act on what was escalated to them. */
export const may = (right, about) => Boolean(S.rights[roleOf()]?.includes(right) || about?.escalated && roleOf() == 'duty-manager' && S.escalated.includes(right))

/** abnormal, reached (depends on a cause), normal or unknown. */
export const ORDER = ['abnormal', 'reached', 'normal', 'unknown']
export function stateOf(id, data) {
  const service = data.services?.[id], state = data.states?.[id]
  return service == 'failing' || state == 'abnormal' ? 'abnormal' : service || data.reach?.has(id) ? 'reached' : state || 'unknown'
}
export const cell = (state, rest = '') => `<i class="cell ${state}" ${rest}></i>`

// Everything with a tip shows it alike: text that only explains itself has a dotted underline and the help cursor (tipped),
// bars and drawings have the help cursor, what can be clicked has the hand, and what leads to the help page has the ⓘ mark (hint, toHelp).
/** Text with a tip, marked as such. kind: more classes. */
/** What P0 to P3 and T1 to T3 mean, as an attribute with the tip, and every one of them marked in a text of ACO. A name such as CV-T3-001 is none. */
export const levelTip = name => `data-tip="${T(`${name[0] == 'P' ? 'level' : 'tier'}_tip_${name}`)}"`
export const levels = text => esc(text).replace(/(?<![\w-])(P[0-3]|T[1-3])(?![\w-])/g, name => `<span class="tipped" ${levelTip(name)} tabindex="0">${name}</span>`)
export const tipped = (text, tip, kind = '') => `<span class="tipped ${kind}" data-tip="${esc(tip)}" tabindex="0">${text}</span>`
