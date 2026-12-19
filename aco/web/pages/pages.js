// The pages. Each one gets its data and returns HTML; nothing here changes anything.
import {S, t, T, esc, ic, nf, nm, resource, type, when, moment, clock, comma, colon, unit, metric, may, ORDER, stateOf, cell} from './core.js'
import {limits, near, flights, diagram, chart} from './draw.js'
import {plan} from './plan.js'
import {doing, judging, reading, exporting, form, field, area, pick, tick, fold, card, cardOf, hint, HELP, HELP_GROUPS, TOPICS, none, blank, lines, embed, priority, incidentLine, action, order, service, notice} from './parts.js'

const stateText = (id, data) => data.services?.[id] ? T(data.services[id]) : T(stateOf(id, data))
/** help: the place of an ⓘ beside the title, such as what of the model the page shows. */
const title = (text, more = '', help = '') => `<div class="state"><h1>${esc(text)}${help ? hint(help) : ''}</h1>${more}</div>`
const simulated = data => data.run ? '' : blank({title: t('no_run'), text: t('no_run_next'),
  actions: `<a class="btn main" href="#/simulation">${ic('player-play')}${T('simulation')}</a>`})
const table = (heads, rows) => `<div class="scroll"><table><thead><tr>${heads.map(head => `<th>${esc(head)}</th>`).join('')}</tr></thead><tbody>${
  rows.map(row => `<tr>${row.map(part => `<td>${part}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
const incidentLinks = numbers => numbers.map(number => `<a href="#/incident/${number}">${T('incident')} ${number}</a>`).join(comma())

// --- overview

function headline(data, states, view) {
  if (view == 'technical') {
    const found = Object.keys(states).filter(id => !type(id)[2]), count = state => found.filter(id => states[id] == state).length
    return count('abnormal') ? t('head_abnormal', {count: count('abnormal')}) : count('reached') ? t('head_reached', {count: count('reached')}) : t('head_no_abnormal')
  }
  const services = Object.values(data.services), all = Object.keys(S.names.resources).filter(id => type(id)[2]).length
  const failing = services.filter(state => state == 'failing').length, risk = services.length - failing
  return failing ? t('head_failing', {count: failing, all}) : risk ? t('head_risk', {count: risk, all}) : t('head_normal', {all})
}

/** The order of kinds on the overview: as the airport is built, not by state, so that each kind keeps its place.
 * IT from the racks and network up to what people see; MEC by system, each in the direction of its flow of energy or bags;
 * places from large to small. Kinds that are not listed follow, by name. */
const KINDS = [
  'rack', 'network-link', 'switch', 'firewall', 'access-point', 'host', 'storage', 'vm', 'database', 'message-service', 'application',
  'gateway', 'display', 'overview', 'people-counter', 'collection-point',
  'power-supply', 'transformer', 'generator', 'ups', 'circuit', 'chiller', 'cooling-tower', 'pump', 'air-handler',
  'conveyor-line', 'conveyor', 'bag-reader', 'sorter', 'sorting-exit', 'baggage-belt', 'controller', 'escalator', 'lift', 'boarding-bridge',
  'fire-panel', 'fence-controller', 'fence-section', 'door-controller', 'door', 'lighting-controller', 'light-regulator', 'light-circuit',
  'terminal', 'area', 'gate', 'room', 'runway', 'taxiway']
const placeOf = kind => KINDS.includes(kind) ? KINDS.indexOf(kind) : KINDS.length
const natural = (a, b) => a.localeCompare(b, 'en', {numeric: true})

/** Airport services, and apart from them the state of everything else by kind. */
function board(data, states) {
  const ids = Object.keys(S.names.resources), shown = {}
  const dim = id => S.filter && S.filter != states[id] ? 'dim' : ''
  for (const id of ids) {
    const [, domain, service] = type(id), lane = domain == 'APT' ? 'places' : domain
    if (service) continue
    ;((shown[lane] ||= {})[resource(id)[1]] ||= []).push(id)
  }
  const rank = id => ORDER.indexOf(states[id])
  const lane = name => Object.entries(shown[name] || {}).sort(([a], [b]) => placeOf(a) - placeOf(b) || natural(S.names.types[a][0], S.names.types[b][0])).map(([kind, found]) =>
    `<div class="group"><span>${esc(S.names.types[kind][0])} ×${found.length}</span><div class="cells">${found.sort(natural).map(id =>
      `<button class="cell ${states[id]} ${dim(id)}" data-r="${esc(id)}" data-tip="${esc(`${nm(id)}: `)}${stateText(id, data)}" aria-label="${esc(`${nm(id)}: `)}${stateText(id, data)}"></button>`).join('')}</div></div>`).join('')
  const tile = id => service(id, states[id], `${esc(resource(id)[2])}${comma()}${stateText(id, data)}${available(data.availability[id])}`, allowed(data.availability[id]))
  const sorted = ids.filter(id => type(id)[2]).sort((a, b) => rank(a) - rank(b) || (resource(a)[2] || '').localeCompare(resource(b)[2] || ''))
  const silent = sorted.filter(id => states[id] == 'unknown')  // without readings in this run: folded, so that the others stand out
  const services = `<div class="svcs">${sorted.filter(id => states[id] != 'unknown').map(tile).join('')}</div>${
    silent.length ? fold('silent services', t('services_silent', {count: silent.length}), `<div class="svcs">${silent.map(tile).join('')}</div>`) : ''}`
  const legend = `<div class="legend">${ORDER.map(state => `<button data-filter="${state}" aria-pressed="${S.filter == state}">${cell(state)}${T(state)} <b class="num">${
    ids.filter(id => !type(id)[2] && states[id] == state).length}</b></button>`).join('')}</div>`
  const row = (name, content) => `<div class="lane"><h3>${T(name)}</h3>${content}</div>`
  const groups = name => row(`lane_${name}`, `<div class="groups">${lane(name)}</div>`)
  return [cardOf('lane_services', `<p class="sub small">${T('services_about')}</p>${services}`, {kind: 'services'}),
    cardOf('all_resources', groups('IT') + groups('MEC') + groups('places'), {aside: legend, kind: 'board'})]
}

/** Downtime of a service this month against what its target allows. */
function available(found) {
  if (!found) return ''
  const share = found.allowance ? found.used / found.allowance : 0
  return `${comma()}${T('minutes_left', {count: nf(found.remaining)})}<span class="track"><i class="${share >= 1 ? 'bad' : share >= 0.75 ? 'warn' : ''}" style="width:${Math.min(share, 1) * 100}%"></i></span>`
}
const allowed = found => found ? `${t('head_downtime')}${colon()}${t('minutes_of', {used: nf(found.used), all: nf(found.allowance)})}${comma()}${t('head_target')}${colon()}${found.target}%` : ''


/** The worst state of each place and everything in it. */
function within(states) {
  const worst = {...states}, rank = state => ORDER.indexOf(state ?? 'unknown')
  for (const [id, state] of Object.entries(states)) {
    for (let place = resource(id)[3], depth = 0; place && depth < 12; place = resource(place)[3], depth++) {
      if (rank(state) < rank(worst[place])) worst[place] = state
    }
  }
  return worst
}

/** For the business view: each resource has the worst state of the airport services that it serves. */
function byServices(states) {
  const found = {}, rank = state => ORDER.indexOf(state ?? 'unknown')
  for (const [service, serving] of Object.entries(S.names.served_by)) {
    for (const id of serving) if (rank(states[service]) < rank(found[id])) found[id] = states[service]
  }
  return found
}

function plans(states, parked) {
  const all = S.names.plans, shown = all.find(item => item.id == S.plan) || all[0], above = {}
  if (S.names.plans_refused.length) return cardOf('plan', notice(t('not_shown'), S.names.plans_refused))
  if (!shown) return ''
  for (const item of all) for (const shape of item.shapes) if (shape.plan && shape.plan != item.id) above[shape.plan] ??= item.id
  const trail = []
  for (let id = shown.id; id && !trail.includes(id); id = above[id]) trail.unshift(id)
  const title = id => all.find(item => item.id == id).title, worst = within(states), top = all[0], up = above[shown.id]
  S.plan_up = up || null
  const go = (id, name, text) => `<button class="btn lite" data-plan="${esc(id)}">${ic(name)}${esc(text)}</button>`
  const aside = `<div class="row">${shown.location ? `<button class="btn lite" data-r="${esc(shown.location)}">${T('details')}</button>` : ''}${
    up && up != top.id ? go(up, 'arrow-left', title(up)) : ''}${shown != top ? go(top.id, 'building-airport', top.title) : ''}</div>`
  const dim = id => S.filter && S.filter != worst[id] ? 'dim' : ''
  const map = `<div class="minimap">${plan(top, worst, dim, {mini: true, here: trail, parked, own: states})}</div>`
  return card(`${t('plan')}${colon()}${shown.title}`, `<div class="plans">${plan(shown, worst, dim, {parked, own: states})}${map}</div>`, {aside, kind: 'plan', help: 'plan'})
}

function overview(data) {
  if (!data.run) return simulated(data)
  data.reach = new Set(data.behind)
  const states = Object.fromEntries(Object.keys(S.names.resources).map(id => [id, stateOf(id, data)]))
  const view = S.view || (S.people.find(item => item.name == S.person)?.view == 'business' ? 'business' : 'technical')
  const [first] = data.waiting, [services, all] = board(data, states), business = view == 'business'
  const decide = first ? `<div class="decide"><div><div class="small sub">${T('waits', {count: data.waiting.length})}</div><b>${esc(first.name)}</b>${first.cause ? comma() + esc(nm(first.cause)) : ''}</div>
    <a class="btn main" href="${first.incident ? `#/incident/${first.incident}` : '#/maintenance'}">${T('open_decision')}</a></div>` : ''
  const views = `<span class="seg">${['technical', 'business'].map(name => `<button data-view="${name}" aria-pressed="${view == name}">${T(`view_${name}`)}</button>`).join('')}</span>`
  const failing = Object.values(data.services).includes('failing')
  const air = !failing ? data.affected.all ? T('flights_risk', {count: nf(data.affected.all)}) : '' : data.affected.flights ? T('flights_affected', {flights: nf(data.affected.flights), passengers: nf(data.affected.passengers)}) : ''
  const alarms = data.alarms.length ? `<div class="alarm">${ic('alert-triangle')}<b>${T('fire_alarm')}</b> ${data.alarms.map(nm).map(esc).join(comma())} <a href="#/maintenance">${T('details')}</a></div>` : ''
  const flying = cardOf('flights', flights(data), {aside: `<span class="sub">${air}</span>`, kind: 'flights'})
  // only areas and circuits near their limit, in both views: the maintenance page shows all of them with the measures
  const close = data.limits.filter(near)
  const limited = close.length ? cardOf('near_limits', limits(close, false), {aside: `<a class="btn lite" href="#/maintenance">${T('details')}</a>`}) : ''
  return `${alarms}<div class="state"><div><h1>${esc(headline(data, states, view))}${hint('page_overview')}</h1><div class="under">${views}${data.mode == 'advice' ? `<span class="sub">${T('mode_advice_now')}</span>` : ''}</div></div>${decide}</div>
    <div class="grid"><div class="col">${cardOf('open_incidents', data.incidents.length ? data.incidents.map(item => incidentLine(item, business)).join('') : none('incidents_none'))}${limited}</div>
    <div class="col">${business ? services + flying + plans(byServices(states), data.parked) : all + plans(states, data.parked)}</div></div>`
}

// --- incidents

function incidents(data) {
  if (!data.run) return simulated(data)
  const open = data.incidents.filter(item => item.state == 'open'), rest = data.incidents.filter(item => item.state != 'open')
  const waiting = data.actions.filter(item => item.waits), orders = data.orders.filter(item => item.state == 'open'), closed = data.orders.filter(item => item.state != 'open')
  return title(t('incidents'), '', 'page_incidents') + `<div class="halves"><div class="col">${cardOf('open_incidents', open.length ? open.map(incidentLine).join('') : none('incidents_none'))}
    ${rest.length ? cardOf('earlier_incidents', rest.map(incidentLine).join('')) : ''}</div>
    <div class="col">${waiting.map(item => action(item, true)).join('')}${orders.length ? orders.map(item => order(item, true)).join('') : cardOf('orders', none('orders_none'))}
    ${closed.length ? fold('closed orders', t('orders_closed', {count: closed.length}), `<div class="col">${closed.map(item => order(item, true)).join('')}</div>`) : ''}</div></div>`
}

const STEPS = ['detected', 'cause', 'proposal', 'approval', 'action', 'check', 'review', 'lesson']
const GROUPS = {change: 'git-commit', alert: 'bell', log: 'file-text', incident: 'flag', action: 'bolt', order: 'tool', review: 'clipboard-check'}

const timeline = found => `<ol class="time">${found.map(item => `<li><span class="num">${when(item.at)}</span><span class="sub">${ic(GROUPS[item.group])}${T(`group_${item.group}`)}</span>
  <span>${esc(item.text)}${item.ended ? ` <span class="small sub">(${T('until', {time: when(item.ended)})})</span>` : ''}${
  item.original ? `<br><q lang="">${esc(item.original)}</q>${item.count > 1 ? ` ×${item.count}` : ''} <span class="small sub">(${T('original')})</span>` : ''}</span></li>`).join('')}</ol>`

/** What argues against a candidate cause; nothing for analyses that did not keep it. */
function against(item) {
  if (!item.against) return ''
  const names = found => found.map(nm).map(esc).join(comma())
  const lines = item.against.map(one => one.kind == 'later' ? T('against_later', {resource: nm(one.resource), time: clock(one.at, true)})
    : one.count > one.resources.length ? T('against_unexplained_more', {resources: names(one.resources), count: one.count - one.resources.length})
    : T('against_unexplained', {resources: names(one.resources)}))
  return `<div class="against small sub">${lines.length ? `${T('against')}${colon()}${lines.join(t('stop'))}` : T('nothing_against')}</div>`
}

function causes(data) {
  const row = item => `<div class="line">${cell(stateOf(item.resource, data))}<span><button class="plain" data-r="${esc(item.resource)}">${esc(nm(item.resource))}</button>${colon()}${esc(item.kind)}
    <span class="sub small">${T('score', {score: nf(item.score)})}</span>${against(item)}</span>${data.state == 'open' && !data.confirmed && may('work') ? doing(['confirm-cause', `${data.number}`, item.resource], t('confirm'), 'check') : ''}</div>`
  const out = data.ruled_out.length ? fold(`ruled out ${data.number}`, `${t('ruled_out')}${colon()}${data.ruled_out.length}`, data.ruled_out.map(item =>
    `<div class="line"><span><button class="plain" data-r="${esc(item.resource)}">${esc(nm(item.resource))}</button><span class="small sub against">${T('ruled_out_line', {time: clock(item.at, true), readings: item.readings.join(comma())})}</span></span></div>`).join('')) : ''
  const agreed = data.agreement ? `<p class="small sub">${T(`agreement_${data.agreement}`)}</p>` : ''
  return (data.candidates.length ? data.candidates.map(row).join('') : none('cause_unknown')) + agreed + out
}

function incident(data) {
  const {number} = data
  if (data.merged_into) return title(`${t('incident')} ${number}`) + `<p>${T('incident_merged', {number: data.merged_into})} <a href="#/incident/${data.merged_into}">${T('open')}</a></p>`
  const open = data.state == 'open', work = open && may('work'), name = data.cause ? `${nm(data.cause)}${colon()}${data.kind}` : t('cause_unknown')
  const facts = [`${t('incident')} ${number}`, t('opened', {time: when(data.opened)}), data.change && `${t('change')} ${clock(data.change.at, true)}${colon()}${data.change.text}`,
    data.taken_by ? t('in_charge', {person: data.taken_by}) : open && t('nobody'), data.closed_at && (data.closed_by ? t('closed_by', {person: data.closed_by, time: when(data.closed_at)}) : t('closed_itself', {time: when(data.closed_at)}))].filter(Boolean)
  const steps = `<ol class="loop">${data.steps.map((step, place) => `<li class="${step.state}"><b>${T(`step_${STEPS[place]}`)}</b><span class="small sub">${esc(step.text || when(step.at))}</span></li>`).join('')}</ol>`
  const extra = data.diagram.left_out ? `<p class="sub small">${T('path_left_out', {count: data.diagram.left_out})}</p>` : ''
  const apart = data.diagram.apart.length ? `<p class="sub small">${T('path_apart')}${colon()}${data.diagram.apart.map(nm).map(esc).join(comma())}</p>` : ''
  const llm = data.assistant && may('work') ? cardOf('llm', `<p class="sub small">${T('llm_suggests')}</p><div class="row">${doing(['explain', `${number}`], t('llm_explain'), 'file-text', {sheet: t('llm_explain')})}${
    open ? doing(['suggest', `${number}`], t('llm_suggest'), 'bolt', {sheet: t('llm_suggest')}) : doing(['draft-report', `${number}`, '--view', S.view == 'technical' ? 'technical' : 'business'], t('llm_report'), 'clipboard-check', {sheet: t('llm_report')})}</div>${uses(data.uses)}`)
    : data.uses.length ? cardOf('llm', uses(data.uses)) : ''
  const closing = work ? cardOf('close_incident', form(['close', `${number}`, '--note=@note'], [area('note', t('close_note'), {hint: t('close_hint')})], t('close_incident'), {blocked: data.blocked.close}) + `<p class="small sub">${T('note_stays')}</p>`) : ''
  const other = fold(`request ${number}`, t('request'), form(['request', `${number}`, '@runbook'], [pick('runbook', t('request_which'), data.runbooks.map(item => [item.name, item.title]))], t('request_do'), {icon: 'bolt'}))
  const services = data.services.map(item => `<div class="line">${cell(item.state == 'failing' ? 'abnormal' : 'reached')}<button class="plain grow" data-r="${esc(item.service)}">${esc(nm(item.service))}</button><span class="sub small">${T(open ? item.state : `was_${item.state}`)}${
    item.minutes ? `${comma()}${T('minutes', {count: nf(item.minutes)})}` : ''}</span></div>`).join('')
  const air = data.flights.affected ? `<p class="note">${T(data.services.some(item => item.state == 'failing') && open ? 'flights_affected' : 'flights_depended', {flights: nf(data.flights.affected), passengers: nf(data.flights.passengers)})}</p>` : open && data.flights.at_risk ? `<p class="note">${T('flights_risk', {count: nf(data.flights.at_risk)})}</p>` : ''
  return `<a class="btn lite back" href="#/incidents">${ic('arrow-left')}${T('incidents')}</a>
    <div class="state top"><div><h1>${priority(data.priority, true)}${esc(name)}${hint('page_incident')}</h1><p class="sub">${facts.map(esc).join(t('stop'))}${hint('steps')}</p></div><div class="row">${work && data.taken_by != S.person ? doing(['take', `${number}`], t('take'), 'user-check') : ''}
    ${reading(['incident', `${number}`], t('full_text'))}${data.review && data.state == 'closed' ? `<a class="btn" href="#/reviews/${number}">${ic('clipboard-check')}${T('review')}</a>` : ''}</div></div>${steps}
    <div class="inpage"><div class="col">${cardOf('path', diagram(data) + extra + apart, {aside: `<span class="sub small">${T('path_about')}</span>`})}
    ${cardOf('evidence', data.charts.length ? `<div class="charts">${data.charts.map(item => chart(item, 'page')).join('')}</div>` : none('charts_none'))}${cardOf('timeline', timeline(data.timeline))}</div>
    <div class="col">${data.actions.slice().reverse().map(item => action(item)).join('') || cardOf('proposal', none('proposal_none'))}${data.orders.map(item => order(item)).join('')}
    ${cardOf('possible_causes', causes(data))}${cardOf('lane_services', (services || none('services_none')) + air)}${closing}${work && data.runbooks.length ? card('', other) : ''}${llm}
    ${data.similar.length ? cardOf('similar', data.similar.map(item => `<div class="line"><a class="grow" href="#/incident/${item.number}">${T('incident')} ${item.number}</a><span class="sub small">${T('alike', {share: nf(item.share * 100)})}${comma()}${T(`origin_${item.origin}`)}</span></div>`).join('')) : ''}</div></div>`
}

/** Answers of the LLM that can be judged. */
const uses = found => found.slice(0, 12).map(item => `<div class="line"><button class="plain grow" data-sheet="${esc(JSON.stringify(['answers', `${item.number}`]))}" data-title="${esc(item.task)}">${esc(item.task)} ${item.number}</button>
  <span class="sub small">${moment(item.at)}${comma()}${esc(item.state)}</span>${item.answered && !item.judged && may('work') ? judging(item.number) : ''}</div>`).join('')

// --- maintenance

const GOOD = 0.9 // a condition from here on needs no look
/** A short bar of a condition from 0 to 1: amber below 0.5, red below 0.25. */
const bar = value => `<div class="track short" data-tip="${esc(t('condition_tip'))}">${value == null ? '' : `<i class="${value < 0.25 ? 'bad' : value < 0.5 ? 'warn' : ''}" style="width:${value * 100}%"></i>`}</div>`

function maintenance(data) {
  if (!data.run) return simulated(data)
  const run = ['--run', `${data.run.number}`], latest = S.run == null, work = may('work')
  // one line for each machine; those that need a look first, the others in a fold. A standby machine that stood still needs none.
  const look = item => item.value == null ? item.why != 'standing' : item.value < GOOD || item.left || item.incidents.length
  const conditionLine = item => `<div class="cond"><button class="plain grow" data-r="${esc(item.resource)}">${esc(nm(item.resource))}</button>${bar(item.value)}<span class="num" data-tip="${esc(t('condition_tip'))}">${
    item.value == null ? T('unknown') : nf(item.value)}</span><span class="small">${incidentLinks(item.incidents)}</span>${
    item.reason || item.left ? `<div class="small sub wide">${esc(item.reason || item.left)}</div>` : ''}</div>`
  const needed = data.condition.filter(look), rest = data.condition.filter(item => !look(item))
  const condition = data.condition.length ? (needed.length ? needed.map(conditionLine).join('') : `<p class="sub small">${T('condition_all_good', {count: rest.length})}</p>`)
    + (rest.length ? fold('condition good', t('condition_good', {count: rest.length}), rest.map(conditionLine).join('')) : '') : ''
  const alarms = data.alarms.map(item => `<div class="line">${cell(item.state == 'alarm' ? 'abnormal' : item.blocked ? 'reached' : item.state == 'normal' ? 'normal' : 'unknown')}<span class="grow">${esc(nm(item.area))}</span><span class="sub small">${
    T(item.state == 'alarm' ? 'alarm_now' : item.blocked ? 'alarm_waits' : item.state == 'normal' ? 'alarm_none' : 'unknown')}${item.since ? comma() + when(item.since) : ''}</span></div>${
    item.blocked && item.state != 'alarm' && latest && may('decide') ? form(['alarm-over', item.area, '--note=@note'], [area('note', t('alarm_note'), {required: true})], t('alarm_over')) : ''}`).join('')
  const rounds = data.inspections.map(item => `<div class="line">${cell({done: 'normal', due: 'reached'}[item.state] || 'unknown')}<span class="grow">${esc(nm(item.resource))}<br><span class="sub small">${esc(item.name)}${comma()}${T(`inspection_${item.state}`, {time: when(item.state == 'due' ? item.until : item.since)})}${item.missed.length ? comma() + T('inspection_missed', {count: item.missed.length}) : ''}${
    item.last ? `${comma()}${T('last_by', {person: item.last.person, time: when(item.last.at)})}` : ''}</span></span></div>${item.state == 'due' && work && latest ? fold(`inspected ${item.resource}`, t('inspected'), form(['inspected', item.resource, '--note=@note'], [area('note', t('inspected_note'), {required: true})], t('inspected'))) : ''}`).join('')
  const now = new Date((data.run.at + S.names.offset) * 1000).toISOString().slice(0, 16), later = new Date((data.run.at + S.names.offset + 7200) * 1000).toISOString().slice(0, 16)
  const overlaps = item => !item.ended_by && data.overlaps.includes(item.number)
  const postponed = item => item.waits_for ? `${comma()}${T('maintenance_waits', {person: item.postponed_by, area: nm(item.waits_for)})}`
    : item.planned ? `${comma()}${T('maintenance_postponed', {person: item.postponed_by, since: moment(item.planned[0]), until: moment(item.planned[1])})}`
    : overlaps(item) ? `${comma()}<b class="warn">${T('maintenance_overlap')}</b>` : ''
  const planned = data.maintenance.map(item => `<div class="line"><span class="grow">${item.resources.map(nm).map(esc).join(comma())}<br><span class="sub small">${moment(item.since)} – ${moment(item.until)}${comma()}${esc(item.person)}${item.note ? colon() + esc(item.note) : ''}${
    item.ended_by ? `${comma()}${T('ended_by', {person: item.ended_by})}` : ''}${postponed(item)}</span></span>${overlaps(item) && work && latest ? doing(['maintenance', '--postpone', `${item.number}`], t('postpone'), '') : ''}${!item.ended_by && work ? doing(['maintenance', '--end', `${item.number}`], t('end'), 'x') : ''}</div>`).join('')
  const plan = work ? fold('maintenance', t('maintenance_add'), form(['maintenance', '@resource', '--from=@from', '--until=@until', '--note=@note'],
    [`<label><span>${T('head_resource')}</span><input name="resource" list="resources" required></label>`, field('from', t('from'), {kind: 'datetime-local', required: true, value: now}), field('until', t('to'), {kind: 'datetime-local', required: true, value: later}), field('note', t('note'))], t('maintenance_add'))) : ''
  // Left: what the equipment does, to read, and last where its readings come from. Right: safety and work, to act on; a fire alarm first, because it blocks actions.
  return title(t('maintenance'), '', 'page_maintenance') + data.settings.filter(item => item.waits).map(item => action(item)).join('') + `<div class="halves"><div class="col">
    ${cardOf('condition', condition || none('condition_none'), {aside: `<div class="row">${reading(['failures'], t('failures'))}${reading(['learned'], t('learned'))}</div>`})}
    ${cardOf('limits', limits(data.limits, true))}${data.cooling ? cardOf('cooling', embed(['cooling', ...run]), {aside: reading(['cooling', '--results', ...run], t('cooling_results'))}) : ''}
    ${data.settings.filter(item => !item.waits).map(item => action(item)).join('')}${cardOf('data_sources', sources(data.sources))}</div>
    <div class="col">${cardOf('alarms', alarms || none('alarms_none'))}${cardOf('maintenance_windows', (planned || none('maintenance_none')) + plan)}${
    cardOf('inspections', rounds || none('inspections_none'))}</div></div>${resourceList()}`
}
const resourceList = () => `<datalist id="resources">${Object.entries(S.names.resources).map(([id, item]) => `<option value="${esc(id)}">${esc(item[0])}</option>`).join('')}</datalist>`

// --- reviews

function record(item) {
  const open = item.state == 'proposed' || item.came_back.length > 0, number = `${item.number}`
  const forms = open && may('decide') ? `<div class="pair">${item.ready ? fold(`accept ${number}`, t('accept'), form(['accept', number, '--owner=@owner', '--due=@due'], [field('owner', t('owner')), field('due', t('due'), {kind: 'date'})], t('accept'))) : ''}${
    fold(`decline ${number}`, t('decline'), form(['decline', number, '--reason=@reason'], [area('reason', t('reason'), {required: true})], t('decline'), {icon: 'x'}))}</div>` : ''
  return `<div class="item"><div class="sub small">${T('record')} ${number}${comma()}${esc(item.kind)}${comma()}${esc(item.state_name)}${comma()}${incidentLinks(item.incidents)}</div><p>${esc(item.text)}</p>${
    item.came_back.length ? `<p class="note">${T('came_back')} ${incidentLinks(item.came_back)}</p>` : ''}${item.ready ? '' : `<p class="note">${T('not_ready')}</p>`}${item.reason ? `<p class="small sub original">${esc(item.reason)}</p>` : ''}${forms}</div>`
}

function reviews(data, chosen) {
  const list = data.reviews.map(item => `<a class="inc ${chosen == item.incident ? 'chosen' : ''}" href="#/reviews/${item.incident}"><span>${ic('clipboard-check')}</span><span><b>${T('review_of', {number: item.incident})}</b><br><span class="sub">${
    item.cause ? esc(nm(item.cause)) + colon() + esc(item.kind) + comma() : ''}${esc(item.state_name)}</span></span></a>`).join('')
  const follow = data.follow_ups.map(item => `<div class="item"><div class="sub small">${T('follow_up')} ${item.number}${comma()}${T(item.state == 'done' ? 'follow_done' : item.overdue ? 'follow_late' : 'follow_open')}${comma()}${esc(item.owner || t('no_owner'))}${item.due ? comma() + esc(item.due) : ''}</div><p>${esc(item.text)}</p>${
    item.state != 'done' && may('work') ? `<div class="row">${doing(['follow-up', `${item.number}`, '--done'], t('done'), 'check')}</div>${fold(`follow ${item.number}`, t('follow_change'), form(['follow-up', `${item.number}`, '--owner=@owner', '--due=@due'], [field('owner', t('owner'), {value: item.owner}), field('due', t('due'), {kind: 'date', value: item.due})], t('save')))}` : ''}</div>`).join('')
  const shown = chosen ? card(t('review_of', {number: chosen}), embed(['review', `${chosen}`], {title: false}), {aside: exporting(['review', `${chosen}`])}) : ''
  const one = S.typed.figure?.name || '', asked = one ? ['figures', '--show', one] : ['figures']
  const figures = cardOf('figures', `<div class="form inline">${pick('figure', t('figures_show'), data.figures, one, {empty: t('figures_all')}).replace('<select', '<select data-figure')}</div>${embed(asked, {title: false})}`, {aside: exporting(asked)})
  const runs = data.runs.map(number => [number, `${t('run')} ${number}`]), pair = S.typed.pair
  const compare = data.runs.length > 1 ? cardOf('compare', `<form class="form inline" data-pair>${pick('first', t('run_first'), runs, pair?.[0] || data.runs[0])}${pick('second', t('run_second'), runs, pair?.[1] || data.runs[1])}<button class="btn">${T('compare_do')}</button></form>${
    pair ? embed(['compare', ...pair], {title: false}) : ''}`, {aside: pair ? exporting(['compare', ...pair]) : ''}) : ''
  // Left: from a review to its preventive records to the work they ask for. Right: to read, then what the LLM drafts from it.
  return title(t('reviews'), '', 'page_reviews') + `<div class="grid"><div class="col">${cardOf('reviews', list || none('reviews_none'))}${cardOf('records', data.records.map(record).join('') || none('records_none'))}
    ${follow ? cardOf('follow_ups', follow) : ''}</div><div class="col">${shown}${figures}${compare}${llm(data)}</div></div>`
}

function llm(data) {
  const drafts = data.drafts.map(item => `<div class="line"><button class="plain grow" data-sheet="${esc(JSON.stringify(['drafts', `${item.number}`]))}" data-title="${esc(item.kind)} ${item.number}">${T('draft')} ${item.number}${colon()}${esc(item.kind)}</button><span class="sub small">${esc(item.state_name)}</span>${exporting(['drafts', `${item.number}`])}${
    item.state == 'proposed' && may(item.report ? 'work' : 'decide') ? doing(['accept-draft', `${item.number}`], t('accept'), 'check') : ''}</div>${item.state == 'proposed' && may('decide') ? fold(`draft ${item.number}`, t('decline'), form(['decline-draft', `${item.number}`, '--reason=@reason'], [area('reason', t('reason'), {required: true})], t('decline'), {icon: 'x'})) : ''}`).join('')
  const ask = data.assistant ? form(['ask', '--', '@question'], [area('question', t('llm_question'), {required: true})], t('llm_ask'), {icon: 'file-text', sheet: t('llm')}) : ''
  const since = data.assistant && may('work') ? `<div class="pair">${fold('lessons', t('llm_lessons'), form(['lessons', '--since=@since'], [field('since', t('closed_since'), {kind: 'date', required: true})], t('llm_lessons'), {sheet: t('llm_lessons')}))}${
    fold('report', t('llm_report'), form(['draft-report', '--since=@since', '--view=@view'], [field('since', t('closed_since'), {kind: 'date', required: true}), pick('view', t('view'), ['business', 'technical'].map(name => [name, t(`view_${name}`)]), 'business')], t('llm_report'), {sheet: t('llm_report')}))}</div>` : ''
  return data.assistant || drafts || data.uses.length ? cardOf('llm', `<p class="sub small">${T('llm_suggests')}</p>${ask}${since}${drafts ? `<h3>${T('drafts')}</h3>${drafts}` : ''}${data.uses.length ? `<h3>${T('answers')}</h3>${uses(data.uses)}` : ''}`) : ''
}

// --- simulation and settings

export const SPEEDS = [[0, 'speed_most'], [1, 'speed_real'], [30, 'speed_30'], [120, 'speed_120']]

/** What the scoring of a run compared: each check with what was found, and what was expected where it differs. */
function checks(found) {
  const value = item => Array.isArray(item) ? item.map(value).join(comma()) || '–' : item == null ? '–' : S.names.resources[item] ? nm(item) : String(item)
  return `<ul class="checks">${found.map(check => `<li>${cell(check.right ? 'normal' : 'abnormal')} ${T(`check_${check.check}`)}${colon()}${esc(value(check.found))}${
    check.right ? '' : ` <span class="sub">(${T('check_expected', {value: value(check.expected)})})</span>`}</li>`).join('')}</ul>`
}

function simulation(data) {
  const run = may('run'), busy = S.live.active
  const chosen = S.typed.start?.scenario?.[0] || 'flight-peak-change'
  const whole = data.scenarios.flatMap(([, items]) => items).find(([name]) => name == chosen)?.[1] || ''
  const begin = form(['start'], [pick('scenario', t('scenario'), data.scenarios, 'flight-peak-change', {groups: true, help: 'scenario'}), `<p class="small sub" data-whole="scenario">${esc(whole)}</p>`,
    pick('speed', t('speed'), SPEEDS.map(([value, key]) => [value, t(key)]), 30, {help: 'speed'}), field('seed', t('seed'), {kind: 'number', value: 1, required: true, help: 'seed'}), tick('fixed', t('run_fixed'), '1', false, 'fixed'), tick('without_actions', t('run_without'), '1', false, 'without')], t('run_start'), {icon: 'player-play', main: true, run: true})
  const rows = data.runs.map(item => [`<span class="num">${item.run}</span>`, `${esc(item.title)}${item.limits == 'fixed' ? `<br><span class="small sub">${T('run_fixed')}</span>` : ''}${item.actions ? '' : `<br><span class="small sub">${T('run_without')}</span>`}`,
    T(`run_${item.state}`), `<span class="whole">${moment(item.started)} –</span><br><span class="whole">${moment(item.now)}</span>`, item.right == null ? '–' : fold(`checks ${item.run}`, t(item.right ? 'run_right' : 'run_wrong'), checks(item.checks)),
    `<div class="row">${(S.run ?? data.runs[0].run) == item.run ? `<span class="sub">${T('run_shown')}</span>` : `<button class="btn lite" data-look="${item.run == data.runs[0].run ? '' : item.run}">${T('run_look')}</button>`}${
      item.state == 'waiting' && run && !busy ? `<button class="btn lite" data-continue="${item.run}">${ic('player-play')}${T('continue')}</button>` : ''}</div>`])
  const mode = `<p class="sub">${T(`mode_${data.mode}_about`)}</p>${may('decide') ? `<span class="seg">${['act', 'advice'].map(name => `<button data-do="${esc(JSON.stringify(['mode', name]))}" aria-pressed="${data.mode == name}">${T(`mode_${name}`)}</button>`).join('')}</span>` : ''}`
  return title(t('simulation'), '', 'page_simulation') + `<div class="grid"><div class="col">${cardOf('run_new', !run ? none('run_needs_role') : busy ? none('run_busy') : begin)}${cardOf('mode', mode)}</div>
    <div class="col">${cardOf('runs', `<p class="sub small">${T('runs_about')}</p>` + (rows.length ? table(['run', 'scenario', 'state', 'span', 'result', 'empty'].map(key => t(`head_${key}`)), rows) : none('runs_none')))}</div></div>`
}

function settings(data) {
  const {own} = data, choice = own.choice
  const views = [['technical', t('view_technical')], ['business', t('view_business')]]
  const look = `<div class="form"><label><span>${T('view')}</span><select data-own>${views.map(([key, text]) => `<option value="${key}" ${own.view == key ? 'selected' : ''}>${esc(text)}</option>`).join('')}</select></label></div>`
  const every = Object.keys(S.names.resources).filter(id => type(id)[2])
  const choose = form(['choices', '--priority=@priority', '--service=@service', '--system=@system'], [`<fieldset><legend>${T('choice_priorities')}</legend><div class="ticks">${data.priorities.map(name => tick('priority', name, name, choice.priorities.includes(name))).join('')}</div></fieldset>`,
    `<fieldset><legend>${T('choice_services')}</legend><div class="ticks">${every.map(id => tick('service', nm(id), id, choice.services.includes(id))).join('')}</div></fieldset>`, field('system', t('choice_systems'), {value: choice.systems.join(', '), hint: 'IT, MEC'})], t('save'))
  const messages = data.messages.map(item => `<div class="item ${item.unread ? 'unread' : ''}"><div class="sub small">${moment(item.at)}${item.incident ? `${comma()}<a href="#/incident/${item.incident}">${T('incident')} ${item.incident}</a>` : ''}</div><p>${esc(item.text)}</p></div>`).join('')
  const people = data.people.map(item => [esc(item.name), may('manage') ? `<select data-role="${esc(item.name)}" aria-label="${esc(item.name)}">${data.roles.map(([key, text]) => `<option value="${key}" ${item.role == key ? 'selected' : ''}>${esc(text)}</option>`).join('')}</select>` : esc(item.role_name),
    may('manage') && item.name != own.name ? doing(['person', '--remove', '--', item.name], t('remove'), 'x') : ''])
  const add = may('manage') ? fold('person', t('person_add'), form(['person', '--role=@role', '--', '@name'], [field('name', t('name'), {required: true}), pick('role', t('role'), data.roles, 'viewer')], t('person_add'))) : ''
  const model = `<p>${T(`llm_${data.assistant}`)}</p>${data.assistant != 'not_set' && may('decide') ? `<div class="row">${data.assistant == 'on' ? doing(['assistant', '--off'], t('turn_off'), 'x') : doing(['assistant', '--on'], t('turn_on'), 'check')}</div>` : ''}`
  // Left: you, your messages and which ones you want. Right: what holds for everyone.
  return title(t('settings'), '', 'page_settings') + `<div class="halves"><div class="col">${cardOf('own', look)}${cardOf('messages', messages ? `<div class="tall">${messages}</div>` : none('messages_none'), {aside: data.messages.some(item => item.unread) ? doing(['messages'], t('mark_read'), 'check') : ''})}
    ${cardOf('choice', `<p class="sub">${T('choice_about')}</p>${choose}<div class="row">${doing(['choices', '--reset'], t('choice_reset'), 'refresh')}</div>`)}</div>
    <div class="col">${cardOf('people', `<p class="sub">${T('no_passwords')}</p>${table([t('name'), t('role'), ''], people)}${add}`, {aside: reading(['refusals'], t('refusals'))})}${cardOf('llm', model)}</div></div>`
}

// --- help

/** Labels of the places that are not cards, for the list of places under a topic. */
const PLACES = {steps: 'step_detected', action: 'action', order: 'order', simulated: 'simulated', scenario: 'scenario', speed: 'speed',
  seed: 'seed', fixed: 'run_fixed', without: 'run_without',
  page_overview: 'overview', page_simulation: 'simulation', page_maintenance: 'maintenance', page_incidents: 'incidents',
  page_incident: 'incident', page_reviews: 'reviews', page_settings: 'settings', resource: 'resource_panel'}
const explain = key => S.texts[`explain.${key}`] || ''

/** Paragraphs separated by an empty line. Lines that start with "- " are a list, after the lines that lead into it. */
function prose(text) {
  return text.split('\n\n').map(part => {
    const rows = part.split('\n'), first = rows.findIndex(row => row.startsWith('- '))
    const lead = first < 0 ? rows : rows.slice(0, first), items = first < 0 ? [] : rows.slice(first)
    return (lead.length ? `<p>${esc(lead.join(' '))}</p>` : '') + (items.length ? `<ul>${items.map(row => `<li>${esc(row.replace(/^- /, ''))}</li>`).join('')}</ul>` : '')
  }).join('')
}

/** The model of the loaded airport, for the topics about it: a table each, read from the catalogue. */
const MODEL = {
  model_resources: () => {
    const count = kind => Object.values(S.names.resources).filter(item => item[1] == kind).length
    const lane = ([, domain, service]) => service ? 'lane_services' : domain == 'APT' ? 'lane_places' : `lane_${domain}`
    const order = ['lane_IT', 'lane_MEC', 'lane_places', 'lane_services']
    const kinds = Object.entries(S.names.types).sort(([, a], [, b]) => a[0].localeCompare(b[0], S.lang))
    // one row for each domain, its types side by side with how many are loaded
    return table([t('ontology_domain'), t('ontology_type')], order.map(name => [T(name), `<div class="kinds">${kinds.filter(([, item]) => lane(item) == name)
      .map(([kind, item]) => `<span>${esc(item[0])} <b class="num">${count(kind)}</b></span>`).join('')}</div>`]))
  },
  model_relations: () => table([t('ontology_name'), t('ontology_reverse'), t('ontology_spreads')],
    Object.values(S.names.relations || {}).map(([name, reverse, affected]) => [esc(name), esc(reverse), T(`spreads_${affected}`)])),
  model_actions: data => data.runbooks && table([t('ontology_runbook'), t('ontology_tier'), t('ontology_for')],
    data.runbooks.map(item => [esc(item.name), `<span class="num">${esc(item.tier)}</span>`, esc([...item.types, ...item.kinds].join(comma()))])),
  model_decisions: data => data.decisions && table([t('ontology_decision'), t('ontology_on'), t('ontology_role')],
    data.decisions.map(item => [esc(item.text.charAt(0).toUpperCase() + item.text.slice(1)), esc(item.on), esc(item.role)])),
}

function help(data, id) {
  const chosen = TOPICS.includes(id) || id == 'glossary' ? id : 'start'
  const label = key => key == 'glossary' ? t('glossary') : explain(`topic.${key}.title`)
  const link = key => `<a href="#/help/${key}" ${chosen == key ? 'aria-current="page"' : ''}>${esc(label(key))}</a>`
  // every entry under a heading: one style for headings, one for entries
  const groups = [['start', ['start']], ...Object.entries(HELP_GROUPS), ['reference', ['glossary']]]
  const contents = `<div class="toc" role="navigation" aria-label="${T('help_contents')}">${groups.map(([group, keys]) =>
    `<h3>${T(`help_${group}`)}</h3><ul>${keys.map(key => `<li>${link(key)}</li>`).join('')}</ul>`).join('')}</div>`
  // on a narrow screen a list of 16 would stand before the text: a choice instead
  const choice = `<select class="toc-pick" data-topic aria-label="${T('help_contents')}">${groups.map(([group, keys]) =>
    `<optgroup label="${T(`help_${group}`)}">${keys.map(one => `<option value="${one}" ${one == chosen ? 'selected' : ''}>${esc(label(one))}</option>`).join('')}</optgroup>`).join('')}</select>`
  const side = card(t('help_contents'), contents + choice)
  let main
  if (chosen == 'glossary') {
    const terms = Object.keys(S.texts).filter(key => key.startsWith('explain.term.') && key.endsWith('.name')).map(key => key.slice(13, -5))
      .sort((a, b) => explain(`term.${a}.name`).localeCompare(explain(`term.${b}.name`), S.lang))
    main = card(t('glossary'), `<dl class="terms">${terms.map(key => `<dt id="term-${key}">${esc(explain(`term.${key}.name`))}</dt><dd>${esc(explain(`term.${key}.text`))}</dd>`).join('')}</dl>`)
  } else {
    // the places in the pages that lead here, with what their mark says
    const places = Object.keys(HELP).filter(place => HELP[place] == chosen && explain(`tip.${place}`))
    main = card(explain(`topic.${chosen}.title`), `<div class="prose">${prose(explain(`topic.${chosen}.text`))}</div>`) + (MODEL[chosen]?.(data) ? card(t('ontology_loaded'), MODEL[chosen](data)) : '')
      + (chosen == 'data_sources' ? protocols() : '') + (places.length
      ? card(t('help_places'), `<dl class="terms">${places.map(place => `<dt>${T(PLACES[place] || place)}</dt><dd>${esc(explain(`tip.${place}`))}</dd>`).join('')}</dl>`) : '')
  }
  return title(t('help')) + `<div class="grid"><div class="col">${side}</div><div class="col">${main}</div></div>`
}

// --- the data sources, for their help topic

// in the order of the help text: industrial, building, network, servers, software, general
const PROTOCOLS = [['Modbus TCP', 'modbus'], ['OPC UA', 'opcua'], ['BACnet/IP', 'bacnet'], ['SNMP', 'snmp'], ['IPMI', 'ipmi'],
  ['Redfish', 'redfish'], ['Prometheus', 'prometheus'], ['OTLP', 'otlp'], ['JDBC/PostgreSQL', 'postgresql'], ['REST', 'rest'], ['MQTT', 'mqtt']]

/** Text with a hover tip, marked as such. */
const tipped = (text, tip) => `<span class="tipped" data-tip="${esc(tip)}">${text}</span>`

/** Bytes as they went over the network: as text when they are text, otherwise 16 to a line with their place and their characters. */
function wire(found) {
  const codes = new Uint8Array((found.hex.match(/../g) || []).map(pair => parseInt(pair, 16)))
  if (!codes.length) return `<p class="sub small">${T('source_empty')}</p>`
  const cut = found.size > codes.length ? `<p class="sub small">${T('source_cut', {count: found.size - codes.length})}</p>` : ''
  let text = null
  try { text = new TextDecoder('utf-8', {fatal: true}).decode(codes) } catch { /* not text */ }
  if (text != null && !/[\x00-\x08\x0e-\x1f]/.test(text)) return `<pre class="wire" data-tip="${esc(t('source_tip_text'))}">${esc(text)}</pre>${cut}`
  const rows = []
  for (let at = 0; at < codes.length; at += 16) {
    const part = [...codes.slice(at, at + 16)]
    rows.push(`${at.toString(16).padStart(4, '0')}  ${part.map(code => code.toString(16).padStart(2, '0')).join(' ').padEnd(47)}  ${
      part.map(code => code >= 32 && code < 127 ? String.fromCharCode(code) : '·').join('')}`)
  }
  return `<pre class="wire" data-tip="${esc(t('source_tip_hex'))}">${esc(rows.join('\n'))}</pre>${cut}`
}

/** The last exchange with a controller in the run: question, answer, and how each reading was made of them. */
function exchange(item) {
  const found = item.exchange
  const heads = ['point', 'address', 'raw', 'scale', 'value'].map(key => tipped(T(`source_${key}`), t(`source_tip_${key}`)))
  const rows = found.readings.map(one => [`${esc(nm(one.resource))} · ${esc(metric(one.resource, one.metric)[0])}`, `<code>${esc(one.address)}</code>`,
    `<span class="num">${nf(one.raw)}</span>`, `<span class="num">× ${Number(one.scale).toLocaleString('en', {maximumSignificantDigits: 6})}</span>`,
    one.counter ? tipped(T('source_counter'), t('source_tip_counter')) : `<span class="num">${nf(one.value)}</span>${esc(unit(one.unit))}${
      one.quality == 'good' ? '' : ` ${tipped(`<b class="warn-text">${T(`quality_${one.quality}`)}</b>`, t('source_tip_quality'))}`}`])
  return `<p class="sub small">${T('source_file', {file: item.file, by: item.by})} ${T('source_when', {time: clock(found.at, true)})}</p>
    <h4>${tipped(T('source_question', {count: found.question.size}), t('source_tip_question'))}</h4>${wire(found.question)}
    <h4>${tipped(T('source_answer', {count: found.answer.size}), t('source_tip_answer'))}</h4>${wire(found.answer)}
    ${rows.length ? `<div class="scroll"><table><thead><tr>${heads.map(head => `<th>${head}</th>`).join('')}</tr></thead><tbody>${
      rows.map(row => `<tr>${row.map(part => `<td>${part}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : `<p class="sub small">${T('source_no_values')}</p>`}`
}

/** The measuring-point files that were read in the run, by protocol, each with its last exchange; the others are only counted. */
function sources(files) {
  const read = files.filter(item => item.exchange)
  if (!read.length) return `<p class="note">${T('source_none_read')}</p>`
  const groups = PROTOCOLS.map(([name, key]) => [name, key, read.filter(item => item.protocol == name)]).filter(([, , own]) => own.length)
  const unread = files.length - read.length
  // the files of a protocol stand indented under it, so that they are not taken for protocols
  return groups.map(([name, key, own]) => fold(`sources ${name}`, `${name} · ${T('source_group', {count: own.length})}`, `<div class="files">${own.map(item =>
    fold(`source ${item.file}`, `${item.name} · ${item.address} · ${T('source_points', {count: item.points})}`, exchange(item),
      t('source_tip_file', {id: item.controller, by: item.by}))).join('')}</div>`, explain(`protocol.${key}.what`))).join('')
    + (unread ? `<p class="sub small">${T('source_unread', {count: unread, all: files.length})}</p>` : '')
}

/** What each protocol is and how it looks on the wire: the same for every run. */
const protocols = () => PROTOCOLS.map(([name, key]) => card(name, `<div class="prose"><p>${esc(explain(`protocol.${key}.what`))}</p><p>${esc(explain(`protocol.${key}.wire`))}</p></div>
  <p class="small">${T('source_example')}${colon()}<code>${esc(explain(`protocol.${key}.example`))}</code></p>`)).join('')

export const PAGES = {overview, incidents, incident, maintenance, reviews, simulation, settings, help}

// --- the side panel

export function panel() {
  const head = (name, more = '', help = '') => `<div class="head"><h2 class="name">${esc(name)}${help ? hint(help) : ''}</h2><button class="btn lite solo" data-close aria-label="${T('close')}">${ic('x')}</button></div>${more}`
  if (S.sheet) {
    const {title, found, members, states} = S.sheet
    return head(title) + (members ? members.map(id => `<button class="inc slim" data-r="${esc(id)}">${cell(states[id])}<span>${esc(nm(id))}</span></button>`).join('') : found ? lines(found) : `<p class="sub">${T('loading')}</p>`)
  }
  const data = S.detail, id = S.open
  if (!data || data.id != id) return head(nm(id))
  const around = S.data?.services, known = Array.isArray(around) ? Object.fromEntries(around.map(item => [item.service, S.data.state == 'closed' || !['failing', 'at_risk'].includes(item.state) ? null : item.state])) : around
  const all = {states: {...S.data?.states, [id]: data.state}, services: {...known, ...(data.service ? {[id]: data.service} : {})}, reach: S.data?.reach}
  const state = stateOf(id, all), [, domain] = type(id), [, kind, level, place] = resource(id)
  // [resource, what the relation is called from this one]
  const list = (key, found) => found.length ? `<h3>${T(key, {count: found.length})}</h3>${found.slice().sort(([a], [b]) => ORDER.indexOf(stateOf(a, all)) - ORDER.indexOf(stateOf(b, all))).slice(0, 8).map(([one, relation]) =>
    `<button class="inc slim" data-r="${esc(one)}">${S.data?.states ? cell(stateOf(one, all)) : ''}<span><span class="sub small">${esc(relation)}</span> ${esc(nm(one))}</span></button>`).join('')}${found.length > 8 ? `<p class="sub small">${T('and_more', {count: found.length - 8})}</p>` : ''}` : ''
  return head(nm(id), `<p>${cell(state)} <b>${data.service ? T(data.service) : T(state)}</b> <span class="sub">${esc(level || '')}</span></p>
    <p class="sub small">${[S.names.types[kind]?.[0] || kind, place && nm(place), data.team, data.status].filter(Boolean).map(esc).join(comma())}<br>${esc(id)}</p>${data.incidents.length ? `<p>${incidentLinks(data.incidents)}</p>` : ''}
    ${data.condition === false ? '' : `<h3>${T('condition')}</h3><div class="cond">${bar(data.condition)}<span class="num" data-tip="${esc(t('condition_tip'))}">${data.condition == null ? T('unknown') : nf(data.condition)}</span></div>${
      embed(['condition', id, ...(S.data?.run ? ['--run', `${S.data.run.number}`] : [])], {title: false})}`}
    ${data.charts.length ? data.charts.map(item => chart(item, 'drawer')).join('') : data.state == 'unknown' || !data.state ? `<p class="note">${T('no_readings')}</p>` : ''}${list('needs', data.needs)}${list('used', data.used)}${list('linked', data.linked)}
    <div class="row more">${reading(['impact', id], t('impact', {count: data.behind}), 'arrows-split-2')}${reading(['history', id], t('history'))}</div>
    ${type(id)[2] && may('work') && S.run == null ? fold(`report ${id}`, t('report'), form(['report', id, '--text=@text'], [area('text', t('report_text'), {required: true})], t('report'), {icon: 'flag'})) : ''}`, 'resource')
}
