// The pages. Each one gets its data and returns HTML; nothing here changes anything.
import {levelTip, S, t, T, esc, ic, nf, nm, resource, owner, type, when, moment, clock, seconds, comma, colon, unit, metric, may, ORDER, stateOf, cell, tipped} from './core.js'
import {limits, near, flights, diagram, serviceState, chart, aircraftTips} from './draw.js'
import {plan} from './plan.js'
import {MODEL, around, attributes, farther, grouped, legend} from './model.js'
import {agent, asking, consulted, mark, says, second} from './agent.js'
import {doing, reading, exporting, form, field, area, pick, tick, fold, table, card, cardOf, hint, HELP, HELP_GROUPS, TOPICS, none, blank, lines, embed, priority, incidentLine, GO, passwordForm, action, order, suggested, service, notice, toHelp} from './parts.js'

const stateText = (id, data) => data.services?.[id] ? T(data.services[id]) : T(stateOf(id, data))
/** help: the place of an ⓘ beside the title, such as what of the model the page shows. */
const title = (text, more = '', help = '') => `<div class="state"><h1>${esc(text)}${help ? hint(help) : ''}</h1>${more}</div>`
const simulated = data => data.run ? '' : blank({title: t('no_run'), text: t('no_run_next'),
  actions: `<a class="btn main" href="#/simulation">${ic('player-play')}${T('simulation')}</a>`})
const incidentLinks = numbers => numbers.map(number => `<a href="#/incident/${number}">${T('incident')} ${number}</a>`).join(comma())

// --- overview

function headline(data, states, view) {
  if (view == 'technical') {
    const found = Object.keys(states).filter(equipped), count = state => found.filter(id => states[id] == state).length
    return count('abnormal') ? t('head_abnormal', {count: count('abnormal')}) : count('reached') ? t('head_reached', {count: count('reached')}) : t('head_no_abnormal')
  }
  const services = Object.values(data.services), all = Object.keys(S.names.resources).filter(id => type(id)[2]).length
  const failing = services.filter(state => state == 'failing').length, risk = services.length - failing
  return failing ? t('head_failing', {count: failing, all}) : risk ? t('head_risk', {count: risk, all}) : t('head_normal', {all})
}

/** Whether it is an IT component or MEC equipment. Places have no readings: the plan shows them by what is inside them. */
const equipped = id => type(id)[1] != 'APT'

/** The order of kinds on the overview: as the airport is built, not by state, so that each kind keeps its place.
 * IT from the racks and network up to what people see; MEC by system, each in the direction of its flow of energy or bags.
 * Kinds that are not listed follow, by name. */
const KINDS = [
  'rack', 'network-link', 'switch', 'firewall', 'access-point', 'host', 'storage', 'vm', 'database', 'message-service', 'application',
  'gateway', 'display', 'overview', 'video-recorder', 'camera',
  'power-supply', 'transformer', 'generator', 'ups', 'circuit', 'chiller', 'cooling-tower', 'pump', 'air-handler', 'climate-sensor',
  'conveyor-line', 'conveyor', 'bag-reader', 'sorter', 'sorting-exit', 'baggage-belt', 'controller', 'escalator', 'lift', 'boarding-bridge',
  'fire-panel', 'fence-controller', 'fence-section', 'door-controller', 'door', 'lighting-controller', 'light-regulator', 'light-circuit']
const placeOf = kind => KINDS.includes(kind) ? KINDS.indexOf(kind) : KINDS.length
const natural = (a, b) => a.localeCompare(b, 'en', {numeric: true})

/** IT components and MEC equipment by type or by owning system: Map of its key -> resources, in the order of the pages; those without a system
 * last, under the key ''. */
function parted(ids, by) {
  const found = new Map()
  for (const id of ids) {
    const key = by == 'type' ? resource(id)[1] : owner(id) || ''
    if (found.has(key)) found.get(key).push(id)
    else found.set(key, [id])
  }
  const systems = Object.keys(S.names.systems), place = key => key ? systems.indexOf(key) : systems.length
  return new Map([...found].sort(([a], [b]) => by == 'type' ? placeOf(a) - placeOf(b) || natural(S.names.types[a][0], S.names.types[b][0]) : place(a) - place(b)))
}
const byKind = (a, b) => placeOf(resource(a)[1]) - placeOf(resource(b)[1]) || natural(a, b)
export const groupName = ({by, key}) => by == 'type' ? S.names.types[key]?.[0] || key : key ? S.names.systems[key] || key : t('no_system')

/** Airport services, and apart from them the state of IT components and MEC equipment by type or owning system. */
function board(data, states) {
  const ids = Object.keys(S.names.resources), devices = ids.filter(equipped), by = S.grouping
  const dim = id => S.filter && S.filter != states[id] ? 'dim' : ''
  const rank = id => ORDER.indexOf(states[id])
  // what no measuring point covers and nothing else tells about stands apart, in a fold under its lane
  const covered = new Set(Object.entries(data.sources?.speaks || {}).flat(2)), apart = id => states[id] == 'unknown' && !covered.has(id)
  const cells = found => [...parted(found, by)].map(([key, members]) =>
    `<div class="group"><button class="plain" data-group="${esc(JSON.stringify({by, key}))}">${esc(groupName({by, key}))} ×${members.length}</button><div class="cells">${members.sort(byKind).map(id =>
      `<button class="cell ${states[id]} ${dim(id)}" data-r="${esc(id)}" data-tip="${esc(`${nm(id)}: `)}${stateText(id, data)}" aria-label="${esc(`${nm(id)}: `)}${stateText(id, data)}"></button>`).join('')}</div></div>`).join('')
  const behind = id => data.incidents.filter(item => item.services?.some(one => one.service == id))
  const why = id => behind(id).map(item => `${t('incident')} ${item.number}${item.cause ? colon() + nm(item.cause) : ''}`)
  const tile = id => {
    const found = data.availability[id], unmeasured = states[id] == 'unknown'
    const sub = [esc(resource(id)[2]), unmeasured ? '' : stateText(id, data), ...behind(id).map(item => `${T('incident')} ${item.number}`),
      unmeasured && found ? T('svc_unmeasured') : ''].filter(Boolean).join(comma()) + (unmeasured ? '' : available(found))
    const tip = [...why(id), unmeasured && found ? t('svc_tip_unmeasured', {all: nf(found.allowance), target: found.target}) : allowed(found)].filter(Boolean).join(t('stop'))
    return service(id, states[id], sub, tip)
  }
  const sorted = ids.filter(id => type(id)[2]).sort((a, b) => rank(a) - rank(b) || (resource(a)[2] || '').localeCompare(resource(b)[2] || ''))
  const silent = sorted.filter(id => states[id] == 'unknown')  // without readings in this run: after the others, under a line that counts them
  const services = `<div class="svcs">${sorted.filter(id => states[id] != 'unknown').map(tile).join('')}</div>${
    silent.length ? `<p class="sub small silent-head">${T('services_silent', {count: silent.length})}</p><div class="svcs">${silent.map(tile).join('')}</div>` : ''}`
  const legend = `<div class="legend">${ORDER.map(state => `<button data-filter="${state}" aria-pressed="${S.filter == state}">${cell(state)}${T(state == 'unknown' ? 'board_unread' : state)} <b class="num">${
    ids.filter(id => equipped(id) && states[id] == state && !apart(id)).length}</b></button>`).join('')}</div>`
  const row = (name, content) => `<div class="lane"><h3>${T(name)}</h3>${content}</div>`
  const groups = (name, found) => {
    const without = found.filter(apart)
    return `<div><div class="groups">${cells(found.filter(id => !apart(id)))}</div>${without.length ? fold(`board ${name}`, t('board_without', {count: without.length}), `<div class="groups">${cells(without)}</div>`, t('board_without_tip')) : ''}</div>`
  }
  const choice = `<p class="choice"><span class="seg">${['type', 'system'].map(name => `<button data-grouping="${name}" aria-pressed="${by == name}">${T(`group_by_${name}`)}</button>`).join('')}</span></p>`
  const lanes = ['IT', 'MEC'].map(name => [name, devices.filter(id => type(id)[1] == name)]).filter(([, found]) => found.length)
  return [cardOf('lane_services', `<p class="sub small">${T('services_about')}</p>${services}`, {kind: 'services'}),
    cardOf('all_resources', choice + (by == 'type' ? lanes.map(([name, found]) => row(`lane_${name}`, groups(name, found))).join('') : groups('system', devices)), {aside: legend, kind: 'board'})]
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
  // a service in trouble shows on the equipment through which it is hurt; the rest of what serves it shows normal
  const found = {}, rank = state => ORDER.indexOf(state ?? 'unknown'), hurt = state => ['abnormal', 'reached'].includes(state)
  for (const [service, serving] of Object.entries(S.names.served_by)) {
    for (const id of serving) {
      const state = hurt(states[service]) && !hurt(states[id]) ? 'normal' : states[service]
      if (rank(state) < rank(found[id])) found[id] = state
    }
  }
  return found
}

/** What the plans of the business view show besides places: what passengers and bags use, and the fence. */
const PUBLIC = ['display', 'escalator', 'lift', 'boarding-bridge', 'baggage-belt', 'conveyor-line', 'conveyor', 'sorter', 'sorting-exit', 'fence-section']
const isPublic = item => PUBLIC.includes(resource(item.r)[1])

/** The plans of the business view: the same drawings without technical devices, except those through which a service is hurt.
 * A room with nothing but technical devices stays a box that opens no plan. */
function forManagers(all, states) {
  const closed = new Set(all.filter(item => item.location && type(item.location)[1] == 'APT' && resource(item.location)[1] == 'room' && !item.shapes.some(one => one.r && isPublic(one))).map(item => item.id))
  const shows = item => !item.r || type(item.r)[1] == 'APT' || isPublic(item) || ['abnormal', 'reached'].includes(states[item.r])
  return all.filter(item => !closed.has(item.id)).map(item => ({...item, drawn: item.shapes,
    shapes: item.shapes.filter(shows).map(one => closed.has(one.plan) ? {...one, plan: null} : one)}))
}

function plans(states, parked, aircraft, business = false) {
  const all = business ? forManagers(S.names.plans, states) : S.names.plans, above = {}
  const holds = S.names.plans.find(item => item.shapes.some(one => one.plan == S.plan))  // when its own plan opens only in the technical view
  const shown = all.find(item => item.id == S.plan) || all.find(item => item.id == holds?.id) || all[0]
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
  return card(`${t('plan')}${colon()}${shown.title}`, `<div class="plans">${plan(shown, worst, dim, {parked, own: states, aircraft})}${map}</div>`, {aside, kind: 'plan', help: business ? 'plan_business' : 'plan'})
}

function overview(data) {
  if (!data.run) return simulated(data)
  data.reach = new Set(data.behind)
  const states = Object.fromEntries(Object.keys(S.names.resources).map(id => [id, stateOf(id, data)]))
  const view = S.view || (S.people.find(item => item.name == S.person)?.view == 'business' ? 'business' : 'technical')
  const [first] = data.waiting, [services, all] = board(data, states), business = view == 'business'
  const decide = first ? `<div class="decide"><div><div class="small sub">${T('waits', {count: data.waiting.length})}</div><b>${esc(first.name)}</b>${first.cause ? comma() + esc(nm(first.cause)) : ''}</div>
    <a class="btn main" href="${first.incident ? `#/incident/${first.incident}` : '#/supervisor'}">${T('open_decision')}</a></div>` : ''
  const views = `<span class="seg">${['technical', 'business'].map(name => `<button data-view="${name}" aria-pressed="${view == name}">${T(`view_${name}`)}</button>`).join('')}</span>`
  const failing = Object.values(data.services).includes('failing')
  const air = !failing ? data.affected.all ? T('flights_risk', {count: nf(data.affected.all)}) : '' : data.affected.flights ? T('flights_affected', {flights: nf(data.affected.flights), passengers: nf(data.affected.passengers)}) : ''
  const alarms = data.alarms.length ? `<div class="alarm">${ic('alert-triangle')}<b>${T('fire_alarm')}</b> ${data.alarms.map(item => esc(nm(item.area)) + (item.incidents.length ? ` ${incidentLinks(item.incidents)}` : '')).join(comma())}${comma()}${T('alarm_stops')} <a href="#/supervisor">${T('details')}</a></div>` : ''
  const flying = cardOf('gate_chart', flights(data), {aside: `<span class="sub">${air}</span>`, kind: 'flights'})
  // the business view shows areas and circuits near their limit, the technical view all of them with the measures
  const close = data.limits.filter(near), below = data.limits.filter(item => !near(item)), run = ['--run', `${data.run.number}`]
  const load = business ? close.length ? cardOf('near_limits', limits(close, false)) : '' : (data.limits.length ? cardOf('limits', (close.length ? limits(close, true) : '')
    + (below.length ? fold('limits below', t('limits_below', {count: below.length}), limits(below, true)) : '')) : '')
    + (data.cooling ? cardOf('cooling', embed(['cooling', ...run]), {aside: reading(['cooling', '--results', ...run], t('cooling_results'))}) : '')
  const did = cardOf('acted', data.asked.map(consulted).join('') + (data.acted.length ? data.acted.slice(0, ACTED).map(acted).join('') + (data.acted.length > ACTED
    ? fold('acted more', t('and_more', {count: data.acted.length - ACTED}), data.acted.slice(ACTED).map(acted).join('')) : '') : data.asked.length ? '' : none('acted_none')))
  return `${alarms}<div class="state"><div><h1>${esc(headline(data, states, view))}${hint('page_overview')}</h1><div class="under">${views}${data.mode == 'advice' ? `<span class="sub">${T('mode_advice_now')}</span>` : ''}</div>${business ? '' : arriving(data.sources)}</div>${decide}</div>
    <div class="grid"><div class="col">${cardOf('open_incidents', data.incidents.length ? data.incidents.map(item => incidentLine(item, business)).join('') : none('incidents_none'))}${did}${load}</div>
    <div class="col">${business ? services + plans(byServices(states), data.parked, aircraftTips(data), true) + flying : all + plans(states, data.parked, aircraftTips(data))}</div></div>`
}

// --- incidents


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
    <span class="sub small">${T('score', {score: nf(item.score)})}</span>${data.checked.includes(item.resource) ? `<span class="small sub against">${T('checked_out')}</span>` : ''}${against(item)}</span>${data.state == 'open' && !data.confirmed && !data.alarm && may('work', data) ? doing(['confirm-cause', `${data.number}`, item.resource], t('confirm'), 'check') : ''}</div>`
  const out = data.ruled_out.length ? fold(`ruled out ${data.number}`, `${t('ruled_out')}${colon()}${data.ruled_out.length}`, data.ruled_out.map(item =>
    `<div class="line"><span><button class="plain" data-r="${esc(item.resource)}">${esc(nm(item.resource))}</button><span class="small sub against">${T('ruled_out_line', {time: clock(item.at, true), readings: item.readings.join(comma())})}</span></span></div>`).join('')) : ''
  const agreed = data.agreement ? `<p class="small sub">${T(`agreement_${data.agreement}`)}</p>` : ''
  return (data.candidates.length ? data.candidates.map(row).join('') : none('cause_unknown')) + (data.alarm && !data.confirmed ? `<p class="small sub">${T('cause_alarm_about')}</p>` : '') + agreed + out
}

function incident(data) {
  const {number} = data
  if (data.merged_into) return title(`${t('incident')} ${number}`) + `<p>${T('incident_merged', {number: data.merged_into})} <a href="#/incident/${data.merged_into}">${T('open')}</a></p>`
  const open = data.state == 'open', work = open && may('work', data), name = data.cause ? `${nm(data.cause)}${colon()}${data.kind}` : t('cause_unknown')
  const facts = [`${t('incident')} ${number}`, t('opened', {time: when(data.opened)}), data.change && `${t('change')} ${clock(data.change.at, true)}${colon()}${data.change.text}`,
    data.taken_by ? t('in_charge', {person: data.taken_by}) : open && t(data.escalated ? 'with_duty' : 'nobody'), data.closed_at && (data.closed_by ? t('closed_by', {person: data.closed_by, time: when(data.closed_at)}) : t('closed_itself', {time: when(data.closed_at)}))].filter(Boolean)
  const steps = `<ol class="loop">${data.steps.map((step, place) => `<li class="${step.state}"><b>${T(`step_${STEPS[place]}`)}</b><span class="small sub">${
    STEPS[place] == 'review' && data.review && data.state == 'closed' ? `<a href="#/review/${data.number}">${esc(step.text)}</a>` : esc(step.text || when(step.at))}</span></li>`).join('')}</ol>`
  const extra = data.diagram.left_out ? `<p class="sub small">${T('path_left_out', {count: data.diagram.left_out})}</p>` : ''
  const apart = data.diagram.apart.length ? `<p class="sub small">${T('path_apart')}${colon()}${data.diagram.apart.map(id => {
    const service = data.services.find(item => item.service == id)
    return esc(nm(id) + (service ? ` (${serviceState(service, open)})` : ''))
  }).join(comma())}</p>` : ''
  const closing = work ? cardOf('close_incident', form(['close', `${number}`, '--note=@note'], [area('note', t('close_note'), {hint: t('close_hint')})], t('close_incident'), {blocked: data.blocked.close}) + `<p class="small sub">${T('note_stays')}</p>`)
    : open ? cardOf('close_incident', `<p class="sub">${T('close_needs')}</p>`) : ''
  const other = fold(`request ${number}`, t('request'), form(['request', `${number}`, '@runbook'], [pick('runbook', t('request_which'), data.runbooks.map(item => [item.name, item.title]))], t('request_do'), {icon: 'bolt'}))
  // where the path ends: the flights and passengers behind the services
  const air = !data.services.length ? none('services_none') : data.flights.affected ? `<p class="note">${T(data.services.some(item => item.state == 'failing') && open ? 'flights_affected' : 'flights_depended', {flights: nf(data.flights.affected), passengers: nf(data.flights.passengers)})}</p>` : open && data.flights.at_risk ? `<p class="note">${T('flights_risk', {count: nf(data.flights.at_risk)})}</p>` : ''
  return `<a class="btn lite back" href="#/supervisor">${ic('arrow-left')}${T('supervisor')}</a>
    <div class="state top"><div><h1>${priority(data.priority, true)}${esc(name)}${hint('page_incident')}</h1><p class="sub">${facts.map(esc).join(t('stop'))}${hint('steps')}</p></div><div class="row">${work && data.taken_by != S.person ? doing(['take', `${number}`], t('take'), 'user-check') : ''}
    ${reading(['incident', `${number}`], t('full_text'))}${data.review && data.state == 'closed' ? `<a class="btn" href="#/review/${number}">${ic('clipboard-check')}${T('review')}</a>` : ''}</div></div>${steps}
    <div class="inpage"><div class="col">${cardOf('path', diagram(data) + legend('fails') + extra + apart + air, {aside: `<span class="sub small">${T('path_about')}</span>`})}
    ${cardOf('evidence', data.charts.length ? `<div class="charts">${data.charts.map(item => chart(item, 'page')).join('')}</div>` : none('charts_none'))}${cardOf('timeline', timeline(data.timeline))}</div>
    <div class="col">${suggested(data)}${says(data)}${data.actions.slice().reverse().map(item => action(item)).join('') || cardOf('proposal', none('proposal_none'))}${data.orders.map(item => order(item)).join('')}
    ${cardOf('possible_causes', causes(data))}${closing}${work && data.runbooks.length ? card('', other) : ''}
    ${data.similar.length ? cardOf('similar', data.similar.map(item => `<div class="line"><a class="grow" href="#/incident/${item.number}">${T('incident')} ${item.number}</a><span class="sub small">${T('alike', {share: nf(item.share * 100)})}${comma()}${T(`origin_${item.origin}`)}${item.reference ? `${comma()}<b>${T('records')}</b>` : ''}</span></div>`).join('')) : ''}</div></div>`
}

// --- supervisor

/** Where a fire alarm stops ACO: the card, and whether it stops ACO anywhere now. */
function fireStops(data) {
  const latest = S.run == null
  // A fire alarm is an alert with its incident; here: the areas where it stops ACO's actions, and the word of an admin that ends the stop
  const alarmLine = item => `<div class="line">${cell(item.state == 'alarm' ? 'abnormal' : item.blocked ? 'reached' : item.state == 'normal' ? 'normal' : 'unknown')}<span class="grow">${esc(nm(item.area))}</span><span class="sub small">${
    T(item.state == 'alarm' ? 'alarm_now' : item.blocked ? 'alarm_waits' : item.state == 'normal' ? 'alarm_none' : 'unknown')}${item.since ? comma() + when(item.since) : ''}${item.incidents.length ? ` ${incidentLinks(item.incidents)}` : ''}</span></div>${
    item.blocked && item.state != 'alarm' && latest && may('decide', item) ? form(['alarm-over', item.area, '--note=@note'], [area('note', t('alarm_note'), {required: true})], t('alarm_over')) : ''}`
  const stopped = data.alarms.filter(item => item.state != 'normal' || item.blocked), quiet = data.alarms.filter(item => !stopped.includes(item))
  const card = data.alarms.length ? cardOf('alarms', (stopped.map(alarmLine).join('') || `<p class="sub small">${T('alarms_quiet')}</p>`)
    + (quiet.length ? fold('alarms quiet', t('alarms_watched', {count: quiet.length}), quiet.map(alarmLine).join('')) : '')) : ''
  return [card, stopped.length > 0]
}

/** Announced maintenance, with the form to announce more. */
function windows(data) {
  const work = may('work')
  const now = new Date((data.run.at + S.names.offset) * 1000).toISOString().slice(0, 16), later = new Date((data.run.at + S.names.offset + 7200) * 1000).toISOString().slice(0, 16)
  const planned = data.maintenance.map(item => `<div class="line"><span class="grow">${item.resources.map(nm).map(esc).join(comma())}<br><span class="sub small">${moment(item.since)} – ${moment(item.until)}${comma()}${esc(item.person)}${item.note ? colon() + esc(item.note) : ''}${
    item.ended_by ? `${comma()}${T('ended_by', {person: item.ended_by})}` : ''}</span></span>${!item.ended_by && work ? doing(['maintenance', '--end', `${item.number}`], t('end'), 'x') : ''}</div>`).join('')
  const plan = work ? fold('maintenance', t('maintenance_add'), form(['maintenance', '@resource', '--from=@from', '--until=@until', '--note=@note'],
    [`<label><span>${T('head_resource')}</span><input name="resource" list="resources" required></label>`, field('from', t('from'), {kind: 'datetime-local', required: true, value: now}), field('until', t('to'), {kind: 'datetime-local', required: true, value: later}), field('note', t('note'))], t('maintenance_add'))) : ''
  return cardOf('maintenance_windows', (planned || none('maintenance_none')) + plan) + resourceList()
}

/** Left: all that waits for a decision, the causes and actions of the run first. Right: the open incidents, the staff and what is planned. What is over stands with the reviews. */
function supervisor(data) {
  if (!data.run) return simulated(data)
  const waiting = data.actions.filter(item => item.waits), orders = data.orders.filter(item => item.state == 'open')
  const open = data.incidents.filter(item => item.state == 'open')
  // one open incident: say what its page holds, since the line is the only way in
  const about = open.length == 1 ? `<p class="sub small">${T('incident_open_about')}</p>` : ''
  const line = item => `<div class="line">${item.incident ? priority(data.incidents.find(one => one.number == item.incident)?.priority) : ''}<span class="grow"><b>${T('order')} ${item.number}${colon()}<button class="plain" data-r="${esc(item.resource)}">${esc(nm(item.resource))}</button></b><br>
    <span class="sub">${item.team ? esc(item.team) + comma() : ''}${item.check?.waits ? `<b class="warn">${T('check_waits')}</b>` : T(item.overdue ? 'order_overdue' : 'order_due', {time: when(item.due)})}</span></span>${item.incident ? incidentLinks([item.incident]) : ''}</div>`
  const decisions = data.causes.map(item => suggested(item, true, second(item))).join('') + waiting.map(item => action(item, true)).join('')
  // actions of the run without an incident, such as another cooling setting, that wait for nobody
  const settled = data.actions.filter(item => !item.incident && !item.waits).reverse().map(item => action(item)).join(''), [stops, stopped] = fireStops(data)
  return title(t('supervisor'), `<span class="sub">${T('supervisor_about')}</span>`, 'page_supervisor') + `<div class="halves"><div class="col">${stopped ? stops : ''}${decisions || cardOf('decisions', none('decisions_none'))}${settled}${proposals(data.proposals)}</div>
    <div class="col">${cardOf('open_incidents', open.length ? open.map(item => incidentLine(item)).join('') + about : none('incidents_none'))}
    ${cardOf('staff_work', orders.length ? orders.map(line).join('') : none('orders_none'))}
    ${windows(data)}${stopped ? '' : stops}</div></div>`
}

// --- engineer

const GOOD = 0.9 // a condition from here on needs no look
/** A short bar of a condition from 0 to 1: amber below 0.5, red below 0.25. */
const bar = value => `<div class="track short" data-tip="${esc(t('condition_tip'))}">${value == null ? '' : `<i class="${value < 0.25 ? 'bad' : value < 0.5 ? 'warn' : ''}" style="width:${value * 100}%"></i>`}</div>`

function engineer(data) {
  if (!data.run) return simulated(data)
  // the checks that the run waits for, then the other checks of a cause, then all other work
  const rank = item => item.check?.waits ? 0 : item.check ? 1 : 2, closed = data.orders.filter(item => item.state != 'open')
  const orders = data.orders.filter(item => item.state == 'open').sort((a, b) => rank(a) - rank(b) || seconds(a.due) - seconds(b.due))
  const tasks = (orders.map(item => order(item, true)).join('') || cardOf('orders', none('orders_none')))
    + (closed.length ? fold('closed orders', t('orders_closed', {count: closed.length}), `<div class="col">${closed.map(item => order(item, true)).join('')}</div>`) : '')
  const latest = S.run == null, work = may('site')
  // one line for each machine; those that need a look first, the others in a fold. A standby machine that stood still needs none.
  const look = item => item.value == null ? item.why != 'standing' : item.value < GOOD || item.left || item.incidents.length
  const conditionLine = item => `<div class="cond"><button class="plain grow" data-r="${esc(item.resource)}">${esc(nm(item.resource))}</button>${bar(item.value)}${tipped(item.value == null ? T('unknown') : nf(item.value), t('condition_tip'), 'num')}<span class="small">${incidentLinks(item.incidents)}</span>${
    item.reason || item.left ? `<div class="small sub wide">${esc(item.reason || item.left)}</div>` : ''}</div>`
  const needed = data.condition.filter(look), rest = data.condition.filter(item => !look(item))
  const condition = data.condition.length ? (needed.length ? needed.map(conditionLine).join('') : `<p class="sub small">${T('condition_all_good', {count: rest.length})}</p>`)
    + (rest.length ? fold('condition good', t('condition_good', {count: rest.length}), rest.map(conditionLine).join('')) : '') : ''
  const rounds = data.inspections.map(item => `<div class="line">${cell({done: 'normal', due: 'reached'}[item.state] || 'unknown')}<span class="grow">${esc(nm(item.resource))}<br><span class="sub small">${esc(item.name)}${comma()}${T(`inspection_${item.state}`, {time: when(item.state == 'due' ? item.until : item.since)})}${item.missed.length ? comma() + T('inspection_missed', {count: item.missed.length}) : ''}${
    item.last ? `${comma()}${T('last_by', {person: item.last.person, time: when(item.last.at)})}` : ''}</span></span></div>${item.state == 'due' && work && latest ? fold(`inspected ${item.resource}`, t('inspected'), form(['inspected', item.resource, '--note=@note'], [area('note', t('inspected_note'), {required: true})], t('inspected'))) : ''}`).join('')
  return title(t('engineer'), `<span class="sub">${T('engineer_about')}</span>`, 'page_engineer') + `<div class="halves"><div class="col">${tasks}</div>
    <div class="col">${cardOf('inspections', rounds || none('inspections_none'))}${followUps(data)}
    ${cardOf('condition', condition || none('condition_none'), {aside: `<div class="row">${reading(['failures'], t('failures'))}${reading(['learned'], t('learned'))}</div>`})}</div></div>`
}
const resourceList = () => `<datalist id="resources">${Object.entries(S.names.resources).map(([id, item]) => `<option value="${esc(id)}">${esc(item[0])}</option>`).join('')}</datalist>`

// --- reviews

/** Whether the incident of a review is kept as a reference case. It only helps people to look it up. */
function record(item) {
  const open = item.state == 'proposed', number = `${item.number}`
  const forms = open && may('decide') ? `<div class="pair">${item.ready ? `<div class="row">${doing(['accept', number], t('case_keep'), 'check')}</div>` : ''}${
    fold(`decline ${number}`, t('work_not_needed'), form(['decline', number, '--reason=@reason'], [area('reason', t('reason'), {required: true})], t('work_not_needed'), {icon: 'x'}))}</div>` : ''
  return `<div class="item">${open ? `<p>${T('case_ask')}</p>` : `<p><b>${esc(item.state_name)}</b></p>`}${item.incidents.length > 1 ? `<div class="sub small">${incidentLinks(item.incidents)}</div>` : ''}${
    item.ready ? '' : `<p class="note">${T('not_ready')}</p>`}${item.reason ? `<p class="small sub original">${esc(item.reason)}</p>` : ''}${open ? `<p class="sub small">${T('case_effect')}</p>` : ''}${forms}</div>`
}

/** Who can own work: the engineers, or without any, everybody who may do the work of one, with the role. */
const owners = () => {
  const engineers = S.people.filter(item => item.role == 'engineer')
  return engineers.length ? engineers.map(item => [item.name, item.name])
    : S.people.filter(item => S.rights[item.role].includes('site')).map(item => [item.name, `${item.name} (${item.role_name})`])
}

/** Declining a proposal, with a reason. What the LLM proposed has another number and another command, but people decide in the same way. */
const refuse = (item, label) => fold(`decline ${item.draft ? 'draft ' : ''}${item.draft || item.number}`, label, form([item.draft ? 'decline-draft' : 'decline', `${item.draft || item.number}`, '--reason=@reason'],
  [area('reason', t('reason'), {required: true})], label, {icon: 'x'}))

/** Follow-up work that waits for a decision, whether a review or the LLM proposed it: one line each, and in it the decision. */
const proposals = work => work.length ? cardOf('proposals', work.map(item => fold(item.draft ? `draft ${item.draft}` : `work ${item.number}`, item.text, `<p class="sub small">${T('work_from')} ${incidentLinks(item.incidents)}</p>${
  item.came_back.length ? `<p class="note">${T('came_back')} ${incidentLinks(item.came_back)} ${T('work_again')}</p>` : ''}${
  may('decide') ? form([item.draft ? 'accept-draft' : 'accept', `${item.draft || item.number}`, '--owner=@owner', '--due=@due'], [`<div class="two">${pick('owner', t('owner'), owners(), '', {empty: t('no_owner')})}${field('due', t('due'), {kind: 'date'})}</div>`], t('work_create'))
    + refuse(item, t('work_not_needed')) : ''}`, '', ` <span class="small sub">${esc(item.kind)}</span>${item.draft ? ` ${mark()}` : ''}`)).join(''), {aside: `<b class="small">${T('work_waits', {count: work.length})}</b>`}) : ''

/** A runbook that the LLM drafted, with its steps and the decision. */
const draftedRunbook = item => fold(`draft ${item.draft}`, item.runbook.name, `<p class="sub small">${T('work_from')} ${incidentLinks([item.incident])}</p>${steps(item.runbook)}<p class="small sub">${T('drafted_runbook_about')}</p>${
  may('decide') ? `<div class="row">${doing(['accept-draft', `${item.draft}`], t('accept'), 'check')}</div>${refuse(item, t('decline'))}` : ''}`, '', ` <span class="small sub">${T('drafted_runbook')}</span> ${mark()}`)

/** The follow-up work that was created from proposals of reviews, with owner and due date. */
function followUps(data) {
  const follow = data.follow_ups.map(item => `<div class="item"><div class="sub small">${T('follow_up')} ${item.number}${comma()}${T(item.state == 'done' ? 'follow_done' : item.overdue ? 'follow_late' : 'follow_open')}${comma()}${esc(item.owner || t('no_owner'))}${item.due ? comma() + esc(item.due) : ''}</div><p>${esc(item.text)}</p>${
    item.state != 'done' && may('site') ? `<div class="row">${doing(['follow-up', `${item.number}`, '--done'], t('done'), 'check')}</div>${fold(`follow ${item.number}`, t('follow_change'), form(['follow-up', `${item.number}`, '--owner=@owner', '--due=@due'], [field('owner', t('owner'), {value: item.owner}), field('due', t('due'), {kind: 'date', value: item.due})], t('save')))}` : ''}</div>`).join('')
  return follow ? cardOf('follow_ups', follow) : ''
}

/** Seconds as people say them. */
const lasted = found => {
  const minutes = Math.floor(Math.round(found) / 60), rest = Math.round(found) % 60
  return !minutes ? t('lasted_s', {seconds: rest}) : rest ? t('lasted_both', {minutes: nf(minutes), seconds: rest}) : t('lasted_min', {minutes: nf(minutes)})
}

/** The time and energy that ACO saved and how early it warned, as sentences. small: what stands under each. */
function gains({saved, energy, warned}, small) {
  const line = (text, about) => `<p class="lead">${text}</p>${about ? `<p class="sub small">${about}</p>` : ''}`, found = []
  const less = saved.from ? Math.round(100 * (1 - saved.with_s / saved.without_s)) : 0
  if (saved.from) found.push(line(T(less > 0 ? 'summary_saved' : 'summary_not_saved', {with: lasted(saved.with_s), without: lasted(saved.without_s), share: nf(less)}), small.saved))
  const cooler = energy.from ? Math.round(100 * (1 - energy.with_kwh / energy.without_kwh)) : 0, part = value => value == null ? '–' : t('percent', {value: nf(Math.round(value * 100))})
  if (energy.from) found.push(line(T(cooler > 0 ? 'summary_energy' : 'summary_no_energy', {with: nf(energy.with_kwh), without: nf(energy.without_kwh), share: nf(cooler)}),
    `${T('summary_comfort', {with: part(energy.with_comfort), without: part(energy.without_comfort)})} ${small.energy}`))
  if (warned.before) found.push(line(T('summary_warned', {ahead: lasted(warned.ahead_s)}), `${small.warned} ${T('summary_warned_from', {before: nf(warned.before), count: nf(warned.from)})}`))
  return found.join('')
}

/** The figures of one or two groups of runs, a column for each. runs: how many there are; else rows without a value are left out.
 * energy: that of cooling, for two columns. */
function sidesTable(heads, sides, runs, energy) {
  const value = (found, show) => found.value == null ? '–' : esc(show(found.value)), share = found => t('percent', {value: nf(Math.round(found * 100))})
  const row = (name, show) => [T(name), ...sides.map(side => `<span class="num">${show(side)}</span>`)]
  const some = name => runs || sides.some(side => side[name].value != null), used = energy?.from ? [['with_kwh', 'with_comfort'], ['without_kwh', 'without_comfort']] : null
  return table(['', ...heads], [...(runs ? [row('summary_runs', side => nf(side.runs))] : []),
    ...(used ? [[T('summary_cooling'), ...used.map(([kwh]) => `<span class="num">${nf(energy[kwh])} kWh</span>`)], [T('summary_in_range'), ...used.map(([, comfort]) => `<span class="num">${energy[comfort] == null ? '–' : share(energy[comfort])}</span>`)]] : []),
    row('summary_incidents', side => nf(side.incidents)), ...(some('detect') ? [row('summary_detect', side => value(side.detect, lasted))] : []),
    ...(some('cause') ? [row('summary_cause', side => value(side.cause, share))] : []), ...(some('recover') ? [row('summary_recover', side => value(side.recover, lasted))] : []),
    ...(some('actions') ? [row('summary_actions', side => value(side.actions, share))] : []), row('summary_orders', side => nf(side.orders))])
}

/** Something that ACO works out in the background; the page changes when it is done. */
const busy = key => `<p class="busy"><span class="pulse"></span>${T(key)}</p>`

/** What ACO brought in the run that the pages show. */
function brought({run, brought: found}) {
  if (!run) return cardOf('summary', `<p>${T('summary_none')}</p>`)
  const about = `<p class="sub">${T('run')} ${run.number}${colon()}${esc(run.title)}</p>`
  if (!found) return cardOf('summary', about + `<p>${T('summary_unfinished')}</p>`)
  const against = found.with_run ? T('summary_against', {run: found.with_run}) : found.calculated ? T('summary_calculated') : ''
  const said = gains(found, {saved: against, energy: against, warned: ''}), again = {title: run.title, seed: found.seed}
  const next = found.with_run || found.calculated ? '' : found.again ? found.failed ? T('summary_failed') : busy('summary_calculating') : found.mode == 'advice' ? T('summary_act', again) : said ? '' : T('summary_no_action')
  return cardOf('summary', about + said + (next ? `<div class="${said ? 'sub small' : ''}">${next}</div>` : '') + (found.other ? sidesTable([t('summary_with'), t('summary_without')], found.mode == 'act' ? [found.side, found.other] : [found.other, found.side], false, found.energy)
      : sidesTable([t(`mode_${found.mode}`)], [found.side]))
    + `<p class="sub small">${T('summary_assumed')}</p>`, {kind: 'summary'})
}

/** Over all runs: what ACO saved, and the runs in which it acted beside those in which it only advised. */
function bothModes(found) {
  const {act, advice} = found.sides, {again, failed} = found
  if (!act.runs && !advice.runs) return ''
  const said = gains(found, {saved: T('summary_from', {count: nf(found.saved.from)}), energy: T('summary_days', {count: nf(found.energy.from)}), warned: T('summary_average')})
  return fold('both modes', t('summary_modes'), said + (again > failed ? busy('summary_calculating') : '') + (failed ? `<p class="sub small">${T('summary_more', {count: failed})}</p>` : '')
    + sidesTable([t('mode_act'), t('mode_advice')], [act, advice], true) + `<p class="sub small">${T('summary_about')} ${T('summary_assumed')}</p>`)
}

/** The steps of a runbook, how ACO checks them and how it takes them back. */
const steps = item => {
  const list = (key, found) => found.length ? `<h3>${T(key)}</h3><ol class="small">${found.map(text => `<li>${esc(text)}</li>`).join('')}</ol>` : ''
  return `${list(item.steps.length > 1 ? 'steps' : 'step', item.steps)}${item.check ? `<p class="small">${T('runbook_check', {wait: item.wait, check: item.check})}${item.interrupts ? ` ${T('runbook_interrupts')}` : ''}</p>` : `<p class="small">${T('runbook_people')}</p>`}${
    list('undo', item.undo_steps)}${list('runbook_repair', item.repair)}`
}

/** A runbook that opens to its steps. */
const runbook = item => fold(`runbook ${item.id}`, item.name, `${steps(item)}<p class="small sub">${esc(item.id)}${item.accepted ? `${comma()}${T('runbook_accepted', {person: item.accepted.person, time: item.accepted.at.slice(0, 10)})}` : ''}</p>${
    item.accepted && may('decide') ? `<div class="row">${doing(['runbooks', item.id, '--remove'], t('remove'), 'x')}</div>` : ''}`, '', ` <span class="small sub"><span class="num tipped" ${levelTip(item.tier)}>${esc(item.tier)}</span> · ${esc([...item.types, ...item.kinds].join(comma()))}</span>`)

/** How a cause gets its score, step by step, with an example and what follows from it, all with the values of the catalogue in use. */
function scoring({points, unknown, confirm, lead, lasting, group, first, before, caution, alike}) {
  const most = points.explains + points.abnormal + points.first, list = found => `<ul class="rules">${found.filter(Boolean).map(text => `<li>${text}</li>`).join('')}</ul>`
  const number = value => `<span class="num">${value}</span>`, round = value => Math.round(value * 100 + 1e-6) / 100
  // Two causes among five abnormal resources: the first explains the four others, the second three of them.
  const example = [{explains: 1, abnormal: 1, first: 1, logs: 1, traces: 0}, {explains: .75, abnormal: 1, first: 1, logs: 1, traces: 0}]
    .map(cause => Object.entries(points).map(([part, value]) => value * cause[part]))
  const [one, two] = example.map(parts => round(parts.reduce((sum, value) => sum + value, 0)))
  const missing = round(Math.max(0, lead - (one - two))), confidence = round(Math.max(0, one - missing))
  return `<div class="steps"><p>${T('score_about')}</p><h3>${T('score_step')}</h3><p>${T('score_sum')}</p><div class="points">${table([t('score_part'), t('score_points')],
    Object.entries(points).map(([part, value]) => [T(`score_${part}`, {time: part == 'first' ? first : before}), number(part == 'explains' ? T('score_share', {points: nf(value)}) : T('score_or', {points: nf(value)}))]))}</div>
    <p class="small sub">${T('score_alone')} ${T('score_equal')}</p>
    <h3>${T('score_confidence')}</h3><p>${T('score_lead', {lead: nf(lead)})}</p>
    <h3>${T('score_example')}</h3><p>${T('score_example_about')}</p><div class="points">${table([t('score_part'), t('score_one'), t('score_two')],
    [...Object.keys(points).map((part, at) => [T(`score_short_${part}`), ...example.map((parts, cause) => number(part == 'explains' ? `${nf(points[part])} × ${['4/4', '3/4'][cause]} = ${nf(round(parts[at]))}` : nf(parts[at])))]),
      [`<b>${T('score_total')}</b>`, ...[one, two].map(value => number(`<b>${nf(value)}</b>`))]])}</div>
    <p>${T('score_example_lead', {behind: nf(round(one - two)), lead: nf(lead), missing: nf(missing), one: nf(one), confidence: nf(confidence)})} ${
    T(`score_${confidence < unknown ? 'unknown' : confidence < confirm ? 'confirm' : 'likely'}`, {unknown: nf(unknown), confirm: nf(confirm)})}</p>
    <h3>${T('score_follows')}</h3>${
    list([T('score_likely', {confirm: nf(confirm)}), T('score_confirm', {unknown: nf(unknown), confirm: nf(confirm)}), T('score_unknown', {unknown: nf(unknown)}),
      most < confirm && T('score_equipment', {most: nf(most)}), T('score_llm')])}${
    fold('scoring earlier', t('scoring_earlier'), list([T('scoring_weight', {caution}), T('scoring_support', {alike: nf(alike)}), T('scoring_together'), T('scoring_only')]))}${
    fold('scoring alerts', t('scoring_alerts'), list([T('scoring_lasting', {time: lasting}), T('scoring_group', {time: group})]))}
    <p class="small sub">${T('scoring_where')}</p></div>`
}

function reviews(data) {
  // the closed incidents, the latest first like the runs; each opens its review
  const list = data.reviews.map(item => `<a class="inc" href="#/review/${item.incident}"><span>${priority(item.priority)}</span><span><b>${esc(`${t('incident')} ${item.incident}${colon()}${item.cause ? `${nm(item.cause)}${comma()}${item.kind}` : t('cause_unknown')}`)}</b><br><span class="sub">${
    [t('closed_itself', {time: moment(item.closed_at)}), item.run == data.run?.number ? t('this_run') : t('of_run', {run: item.run})].map(esc).join(comma())}${item.reference ? `${comma()}<b>${T('records')}</b>` : ''}</span>${
    item.to_decide ? `<br><span class="next small">${T('waits_lessons', {count: item.to_decide})}</span>` : ''}</span>${GO}</a>`).join('')
  const one = S.typed.figure?.name || '', asked = one ? ['figures', '--show', one] : ['figures']
  // the goals always; the values open below them. The goals are the last heading of the command, with one line for each
  const start = found => found.findLastIndex(([level], at) => at && found[at + 1]?.[0] > level)
  const goals = found => found.slice(start(found), start(found) + 4), values = found => [...found.slice(0, start(found)), ...found.slice(start(found) + 4)]
  const figures = cardOf('figures', embed(['figures'], {part: goals}) + bothModes(data.summary) + fold('figures', t('figures_values'), `<div class="form inline">${pick('figure', t('figures_show'), data.figures, one, {empty: t('figures_all')}).replace('<select', '<select data-figure')}</div>${embed(asked, {title: false, part: one ? undefined : values})}`), {aside: exporting(asked)})
  // Left: the closed incidents, each opens its review, and the runbooks, first the drafted ones that wait for a decision. Right: what ACO brought in the run shown, then the figures over all runs.
  return title(t('reviews'), '', 'page_reviews') + `<div class="halves"><div class="col">${cardOf('closed_incidents', list || none('reviews_none'))}${cardOf('runbooks', data.drafted.map(draftedRunbook).join('') + data.runbooks.map(runbook).join(''), data.drafted.length ? {aside: `<b class="small">${T('work_waits', {count: data.drafted.length})}</b>`} : {})}
    </div><div class="col">${brought(data)}${figures}</div></div>`
}

/** One review, like an incident on its own page: the document on the left, what people decide on the right. */
function review(data) {
  const reports = data.reports.map(item => `<div class="line"><button class="plain grow" data-sheet="${esc(JSON.stringify(['drafts', `${item.draft}`]))}" data-title="${T('report_number', {number: item.draft})}">${T('report_number', {number: item.draft})}${comma()}${T(`view_${item.view}`)}</button>${exporting(['drafts', `${item.draft}`])}</div>`).join('')
  const {number} = data, name = data.cause ? `${nm(data.cause)}${colon()}${data.kind}` : t('cause_unknown')
  const facts = [t('review_of', {number}), data.closed_at && t('closed_itself', {time: when(data.closed_at)})].filter(Boolean)
  return `<a class="btn lite back" href="#/reviews">${ic('arrow-left')}${T('reviews')}</a>
    <div class="state top review-top"><div><h1>${esc(name)}${hint('page_review')}</h1><p class="sub">${facts.map(esc).join(' · ')}</p></div><div class="row">
    <a class="btn" href="#/incident/${number}">${ic('alert-triangle')}${T('incident')} ${number}</a>${data.assistant && may('work') ? asking(['draft-report', `${number}`, '--view', S.view == 'technical' ? 'technical' : 'business'], t('llm_report')) : ''}${exporting(['review', `${number}`])}</div></div>
    <div class="inpage"><div class="col">${cardOf('review', embed(['review', `${number}`], {title: false}))}</div>
    <div class="col">${cardOf('records', data.records.map(record).join('') || none('case_none'))}${reports ? cardOf('reports', reports, {aside: mark()}) : ''}${followUps(data)}</div></div>`
}

// --- simulation and settings

export const SPEEDS = [[1, 'speed_real'], [30, 'speed_30'], [0, 'speed_most']]

/** What the scoring of a run compared: each check with what was found, and what was expected where it differs. */
function checks(found) {
  const value = item => Array.isArray(item) ? item.map(value).join(comma()) || '–' : item == null ? '–' : S.names.resources[item] ? nm(item) : String(item)
  return `<ul class="checks">${found.map(check => `<li>${cell(check.right ? 'normal' : 'abnormal')} ${T(`check_${check.check}`)}${colon()}${esc(value(check.found))}${
    check.right ? '' : ` <span class="sub">(${T('check_expected', {value: value(check.expected)})})</span>`}</li>`).join('')}</ul>`
}

/** What makes a run a comparison run, which only the command line starts: fixed limits, no actions or both. */
const apartOf = item => {
  const what = [item.limits == 'fixed' && t('run_kind_fixed'), !item.actions && t('run_kind_without')].filter(Boolean)
  return what.length ? `<br><span class="small sub">${T('run_kind', {what: what.join(comma())})}</span>` : ''
}

/** The explanation of one scenario. What happens and what ACO should find gives the cause away: it opens on a click, or by itself
 * once a run of the scenario has ended. */
function storyOf(name, story) {
  const {title, about, start, events, answer, ended} = story
  const time = events.every(item => moment(item.at).slice(0, 10) == moment(start).slice(0, 10)) ? clock : moment
  const rest = `${events.length ? `<h3>${T('story_events')}</h3><dl>${events.map(item => `<dt class="num">${time(item.at)}</dt><dd>${esc(item.text)}</dd>`).join('')}</dl>` : ''}<h3>${T('story_answer')}</h3><p>${esc(answer)}</p>`
  return `<div class="story"><h3>${esc(title)}</h3><p>${esc(about)}</p>${ended ? rest : fold(`story ${name}`, t('story_more'), rest)}</div>`
}

/** One action of the run on the overview; its name opens the details. */
const acted = item => `<div class="line"><span class="grow"><button class="plain" data-sheet="${esc(JSON.stringify(['action', `${item.number}`]))}" data-title="${esc(item.name)}">${esc(item.name)}</button><br>
  <span class="sub small">${[when(item.at), item.state_name, item.approvals.length && t('acted_approved', {people: item.approvals.join(comma())}), item.saving != null && t('acted_saving', {share: nf(Math.round(item.saving * 1000) / 10)})].filter(Boolean).map(esc).join(comma())}</span></span>${item.incident ? incidentLinks([item.incident]) : ''}</div>`
const ACTED = 5 // lines before the rest is folded

function simulation(data) {
  const run = may('run'), busy = S.live.active
  const chosen = S.typed.start?.scenario?.[0] || 'flight-peak-change'
  const whole = data.scenarios.flatMap(([, items]) => items).find(([name]) => name == chosen)?.[1] || ''
  const begin = form(['start'], [pick('scenario', t('scenario'), data.scenarios, 'flight-peak-change', {groups: true, help: 'scenario'}), `<p class="small sub" data-whole="scenario">${esc(whole)}</p>`,
    pick('speed', t('speed'), SPEEDS.map(([value, key]) => [value, t(key)]), 30, {help: 'speed'}), field('seed', t('seed'), {kind: 'number', value: 1, required: true, help: 'seed'}), tick('ask_cause', t('run_ask'), '1', true, 'ask')], t('run_start'), {icon: 'player-play', main: true, run: true})
  const rows = data.runs.map(item => [`<span class="num">${item.run}</span>`, `${data.stories[item.scenario] ? `<button class="plain" data-explain="${esc(item.scenario)}">${esc(item.title)}</button>` : esc(item.title)}${apartOf(item)}`,
    T(`run_${item.state}`), `<span class="whole">${moment(item.started)} –</span><br><span class="whole">${moment(item.now)}</span>`, item.right == null ? '–' : fold(`checks ${item.run}`, t(item.right ? 'run_right' : 'run_wrong'), checks(item.checks)),
    `<div class="row">${(S.run ?? data.runs[0].run) == item.run ? `<span class="sub">${T('run_shown')}</span>` : `<button class="btn lite" data-look="${item.run == data.runs[0].run ? '' : item.run}">${T('run_look')}</button>`}${
      item.state == 'waiting' && run && !busy ? `<button class="btn lite" data-continue="${item.run}">${ic('player-play')}${T('continue')}</button>` : ''}</div>`])
  // the scenario clicked in the list of runs, otherwise the one chosen in the form, or without a form the one of the run shown
  const explained = S.explain || (run && !busy ? chosen : data.run?.scenario || chosen), story = data.stories[explained]
  const mode = `<p class="sub">${T(`mode_${data.mode}_about`)} ${T('mode_all')}</p>${may('manage') ? `<span class="seg">${['act', 'advice'].map(name => `<button data-do="${esc(JSON.stringify(['mode', name]))}" aria-pressed="${data.mode == name}">${T(`mode_${name}`)}</button>`).join('')}</span>` : ''}`
  return title(t('simulation'), '', 'page_simulation') + `<div class="grid"><div class="col">${cardOf('run_new', !run ? none('run_needs_role') : busy ? none('run_busy') : begin)}${cardOf('mode', mode)}</div>
    <div class="col">${story ? cardOf('story', storyOf(explained, story)) : ''}${cardOf('runs', `<p class="sub small">${T('runs_about')}</p>` + (rows.length ? table(['run', 'scenario', 'state', 'span', 'result', 'empty'].map(key => t(`head_${key}`)), rows) : none('runs_none')))}</div></div>`
}

function settings(data) {
  const {own} = data, choice = own.choice
  const views = [['technical', t('view_technical')], ['business', t('view_business')]]
  const look = `<div class="form"><label><span>${T('view')}</span><select data-own>${views.map(([key, text]) => `<option value="${key}" ${own.view == key ? 'selected' : ''}>${esc(text)}</option>`).join('')}</select></label></div>`
  const every = Object.keys(S.names.resources).filter(id => type(id)[2])
  const choose = form(['choices', '--priority=@priority', '--service=@service', '--system=@system'], [`<fieldset><legend>${T('choice_priorities')}</legend><div class="ticks">${data.priorities.map(name => tick('priority', name, name, choice.priorities.includes(name), '', levelTip(name))).join('')}</div></fieldset>`,
    `<fieldset><legend>${T('choice_services')}</legend><div class="ticks">${every.map(id => tick('service', nm(id), id, choice.services.includes(id))).join('')}</div></fieldset>`, field('system', t('choice_systems'), {value: choice.systems.join(', '), hint: 'IT, MEC'})], t('save'))
  const messages = data.messages.map(item => `<div class="item ${item.unread ? 'unread' : ''}"><div class="sub small">${moment(item.at)}${item.incident ? `${comma()}<a href="#/incident/${item.incident}">${T('incident')} ${item.incident}</a>` : ''}</div><p>${esc(item.text)}</p></div>`).join('')
  // on a server: an admin resets a forgotten password and passes on the one-time password
  const reset = item => S.public && may('manage') && item.name != own.name ? `<button class="btn lite" data-reset="${esc(item.name)}">${T('password_reset')}</button>` : ''
  const people = data.people.map(item => [esc(item.name) + (S.public && !item.password_set ? `<br><span class="small sub">${T('password_none')}</span>` : ''), may('manage') ? `<select data-role="${esc(item.name)}" aria-label="${esc(item.name)}">${data.roles.map(([key, text]) => `<option value="${key}" ${item.role == key ? 'selected' : ''}>${esc(text)}</option>`).join('')}</select>` : esc(item.role_name),
    `<div class="row">${reset(item)}${may('manage') && item.name != own.name ? doing(['person', '--remove', '--', item.name], t('remove'), 'x') : ''}</div>`])
  const add = may('manage') ? fold('person', t('person_add'), form(['person', '--role=@role', '--', '@name'], [field('name', t('name'), {required: true}), pick('role', t('role'), data.roles, 'engineer')], t('person_add'))) : ''
  const model = `<p>${T(`llm_${data.assistant}`)}</p>${data.assistant == 'on' ? `<p class="sub small">${data.by_itself ? T('llm_itself', {count: data.by_itself}) : T('llm_only_asked')}</p>` : ''}${data.assistant != 'not_set' && may('manage') ? `<div class="row">${data.assistant == 'on' ? doing(['assistant', '--off'], t('turn_off'), 'x') : doing(['assistant', '--on'], t('turn_on'), 'check')}</div>` : ''}`
  // Left: you, your messages and which ones you want. Right: what holds for everyone.
  return title(t('settings'), '', 'page_settings') + `<div class="halves"><div class="col">${cardOf('own', look + (S.public ? fold('password', t('password_change'), passwordForm()) : ''))}${cardOf('messages', messages ? `<div class="tall">${messages}</div>` : none('messages_none'), {aside: data.messages.some(item => item.unread) ? doing(['messages'], t('mark_read'), 'check') : ''})}
    ${cardOf('choice', `<p class="sub">${T('choice_about')}</p>${choose}<div class="row">${doing(['choices', '--reset'], t('choice_reset'), 'refresh')}</div>`)}</div>
    <div class="col">${cardOf('people', `<p class="sub">${T(S.public ? 'people_signin' : 'no_passwords')}</p>${table([t('name'), t('role'), ''], people)}${add}`, {aside: reading(['refusals'], t('refusals'))})}${cardOf('llm', model, {kind: 'llm', aside: mark()})}</div></div>`
}

// --- help

/** Labels of the places that are not cards, for the list of places under a topic. */
const PLACES = {steps: 'step_detected', action: 'action', order: 'order', simulated: 'simulated', scenario: 'scenario', speed: 'speed',
  seed: 'seed',
  page_overview: 'overview', page_simulation: 'simulation', page_supervisor: 'supervisor', page_engineer: 'engineer',
  page_incident: 'incident', page_reviews: 'reviews', page_review: 'review', page_settings: 'settings', resource: 'resource_panel'}
const explain = key => S.texts[`explain.${key}`] || ''

/** Paragraphs separated by an empty line. Lines that start with "- " are a list, after the lines that lead into it. */
function prose(text) {
  return text.split('\n\n').map(part => {
    const rows = part.split('\n'), first = rows.findIndex(row => row.startsWith('- '))
    const lead = first < 0 ? rows : rows.slice(0, first), items = first < 0 ? [] : rows.slice(first)
    return (lead.length ? `<p>${esc(lead.join(' '))}</p>` : '') + (items.length ? `<ul>${items.map(row => `<li>${esc(row.replace(/^- /, ''))}</li>`).join('')}</ul>` : '')
  }).join('')
}

/** What people and ACO may do to the model, for the topics about it: a table each, read from the catalogue. */
const ACTING = {
  model_actions: data => `<a href="#/reviews">${T('runbooks')} (${nf(data.runbooks)})</a>`,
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
    main = card(explain(`topic.${chosen}.title`), `<div class="prose">${prose(explain(`topic.${chosen}.text`))}</div>`) + (data.model && MODEL[chosen]?.(data) || '') + (ACTING[chosen]?.(data) ? card(t('ontology_loaded'), ACTING[chosen](data)) : '')
      + (chosen == 'data_sources' ? protocols() : chosen == 'incidents' && data.scoring ? card(t('scoring'), scoring(data.scoring)) : '') + (places.length
      ? card(t('help_places'), `<dl class="terms">${places.map(place => `<dt>${T(PLACES[place] || place)}</dt><dd>${esc(explain(`tip.${place}`))}</dd>`).join('')}</dl>`) : '')
  }
  return title(t('help')) + `<div class="grid"><div class="col">${side}</div><div class="col">${main}</div></div>`
}

// --- the data sources, for their help topic

// in the order of the help text: industrial, building, network, servers, software, general
const PROTOCOLS = [['Modbus TCP', 'modbus'], ['OPC UA', 'opcua'], ['BACnet/IP', 'bacnet'], ['SNMP', 'snmp'], ['IPMI', 'ipmi'],
  ['Redfish', 'redfish'], ['Prometheus', 'prometheus'], ['OTLP', 'otlp'], ['JDBC/PostgreSQL', 'postgresql'], ['REST', 'rest'], ['MQTT', 'mqtt']]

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
  const rows = found.readings.map(one => [`<button class="plain" data-r="${esc(one.resource)}">${esc(nm(one.resource))}</button> · ${esc(metric(one.resource, one.metric)[0])}`, `<code>${esc(one.address)}</code>`,
    `<span class="num">${nf(one.raw)}</span>`, `<span class="num">× ${Number(one.scale).toLocaleString('en', {maximumSignificantDigits: 6})}</span>`,
    one.counter ? tipped(T('source_counter'), t('source_tip_counter')) : `<span class="num ${one.alarm ? 'bad-text' : ''}">${nf(one.value)}</span>${esc(unit(one.unit))}${
      one.quality == 'good' ? '' : ` ${tipped(`<b class="warn-text">${T(`quality_${one.quality}`)}</b>`, t('source_tip_quality'))}`}${
      one.alarm ? ` ${tipped(`<b class="bad-text">${T('source_alarm')}</b>`, t('source_tip_alarm'))}` : ''}`])
  return `<p class="sub small">${T('source_file', {file: item.file})} ${T('source_when', {time: clock(found.at, true)})}${
    item.silent ? ` <b class="bad-text">${T('source_since')}</b>` : ''}</p>
    <h4>${tipped(T('source_question', {count: found.question.size}), t('source_tip_question'))}</h4>${wire(found.question)}
    <h4>${tipped(T('source_answer', {count: found.answer.size}), t('source_tip_answer'))}</h4>${wire(found.answer)}
    ${rows.length ? `<div class="scroll"><table class="readings"><thead><tr>${heads.map(head => `<th>${head}</th>`).join('')}</tr></thead><tbody>${
      rows.map(row => `<tr>${row.map(part => `<td>${part}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : `<p class="sub small">${T('source_no_values')}</p>`}`
}

/** The measuring-point files that were read in the run, by protocol, each with its last exchange; the others are only counted.
 * What is wrong shows without opening anything: controllers that stopped answering and values in alarm, on the card, the
 * protocol and the file. now: the time of the run. */
function sources(files, now, lost) {
  const read = files.filter(item => item.exchange)
  if (!read.length) return `<p class="note">${T('source_none_read')}</p>`
  const groups = PROTOCOLS.map(([name, key]) => [name, key, read.filter(item => item.protocol == name)]).filter(([, , own]) => own.length)
  const unread = files.length - read.length, alarms = item => item.exchange.readings.filter(one => one.alarm).length
  const wrong = item => item.silent || alarms(item) > 0
  const mark = item => [item.silent ? tipped(T('source_silent', {count: Math.round((now - item.exchange.at) / 60)}), t('source_tip_silent')) : '',
    alarms(item) ? tipped(T('source_alarms', {count: alarms(item)}), t('source_tip_alarm')) : ''].filter(Boolean).map(part => ` · <b class="bad-text">${part}</b>`).join('')
  const silent = read.filter(item => item.silent), alarmed = read.filter(item => alarms(item))
  const summary = silent.length || alarmed.length ? `<p class="bad-text">${[lost ? controllers('source_lost', [lost]) : silent.length ? T('source_stopped', {names: silent.map(item => item.name).join(comma())}) : '',
    alarmed.length ? T('source_alarmed', {names: alarmed.map(item => item.name).join(comma())}) : ''].filter(Boolean).join('<br>')}</p>` : ''
  // the files of a protocol stand indented under it, so that they are not taken for protocols
  return summary + groups.map(([name, key, own]) => fold(`sources ${name}`, `${name} · ${T('source_group', {count: own.length})}`, `<div class="files">${own.slice().sort((a, b) => wrong(b) - wrong(a)).map(item =>
    fold(`source ${item.file}`, `${item.name} · ${item.address} · ${T('source_points', {count: item.points})}`, exchange(item),
      t('source_tip_file', {id: item.controller}), mark(item))).join('')}</div>`, explain(`protocol.${key}.what`),
    own.some(wrong) ? ` · <b class="bad-text">${T('source_wrong', {count: own.filter(wrong).length})}</b>` : '')).join('')
    + (unread ? `<p class="sub small">${T('source_unread', {count: unread, all: files.length})}</p>` : '')
}

/** A link to a data source: source {} for all of them, or {file, id}. */
const sourceLink = (source, title, text, kind = 'plain link') => `<button class="${kind}" data-source="${esc(JSON.stringify(source))}" data-title="${esc(title)}">${text}</button>`
/** A text about controllers with each name as a link to its panel. */
const controllers = (key, ids) => T(key, {names: '@'}).replace('@', () => ids.map(id => `<button class="plain link" data-r="${esc(id)}">${esc(nm(id))}</button>`).join(comma()))

/** Who speaks for whom, by the loaded measuring points: the same for every run. speaks: controller -> the resources it answers for. */
function speakers(speaks) {
  const links = ids => `<div class="things">${ids.slice().sort((a, b) => natural(nm(a), nm(b))).map(id => `<button class="thing" data-r="${esc(id)}">${esc(nm(id))}</button>`).join('')}</div>`
  const kinds = (key, ids) => [...Map.groupBy(ids, id => resource(id)[1])].sort(([a], [b]) => placeOf(a) - placeOf(b)).map(([kind, found]) => fold(`${key} ${kind}`, `${S.names.types[kind][0]} ×${found.length}`, links(found))).join('')
  const others = id => speaks[id].filter(one => one != id), all = Object.keys(S.names.resources).filter(equipped)
  const [many, alone] = [id => others(id).length > 0, id => !others(id).length].map(wanted => Object.keys(speaks).filter(wanted))
  const covered = new Set(Object.entries(speaks).flat(2)), without = all.filter(id => !covered.has(id)), dumb = all.filter(id => covered.has(id) && !speaks[id])
  const measurable = id => resource(id)[4]
  const part = (key, ids, content) => ids.length ? `<h3>${T(key, {count: ids.length})}</h3><p class="sub small">${T(`${key}_about`)}</p><div class="files">${content}</div>` : ''
  return part('speak_others', many, many.sort((a, b) => others(b).length - others(a).length || natural(nm(a), nm(b))).map(id => fold(`speaks ${id}`, `${nm(id)} · ${t('speak_for', {count: others(id).length})}${speaks[id].includes(id) ? ` · ${t('speak_itself')}` : ''}`,
      `<p><button class="plain link" data-r="${esc(id)}">${esc(nm(id))}</button></p>${links(others(id))}`)).join(''))
    + part('speak_dumb', dumb, kinds('dumb', dumb)) + part('speak_alone', alone, kinds('alone', alone))
    + part('speak_could', without.filter(measurable), kinds('could', without.filter(measurable)))
    + part('speak_never', without.filter(id => !measurable(id)), kinds('never', without.filter(id => !measurable(id))))
}

/** One line on the overview: whether the data sources of the run answer, and which do not. */
function arriving(found) {
  const wrong = [found.lost ? controllers('source_lost', [found.lost]) : found.silent.length ? controllers('source_stopped', found.silent) : '', found.alarmed.length ? controllers('source_alarmed', found.alarmed) : ''].filter(Boolean)
  const fine = !found.read ? T('sources_none') : found.silent.length ? '' : T('sources_fine', {count: found.read})
  return `<div class="under"><span>${sourceLink({}, t('data_sources'), T('data_sources'))}${hint('data_sources')}${colon()}${[fine, ...wrong.map(text => `<b class="bad-text">${text}</b>`)].filter(Boolean).join(' · ')}</span></div>`
}

/** Where the readings of a resource came from in the run: protocol, controller, address, and of a controller what it sent last. */
const origin = (id, found) => found.map(item => {
  const [, key] = PROTOCOLS.find(([name]) => name == item.protocol), others = item.readings.filter(one => one.resource != id)
  const way = item.controller == id ? T('source_direct') : T('source_through', {name: '@'}).replace('@', () => `<button class="plain link" data-r="${esc(item.controller)}">${esc(nm(item.controller))}</button>`)
  return `<p>${tipped(esc(item.protocol), explain(`protocol.${key}.what`))}${comma()}${way}<br><span class="sub small">${esc(item.address)}. ${T('source_when', {time: clock(item.at, true)})}</span>${item.silent ? ` <b class="bad-text">${T('source_since')}</b>` : ''}</p>${
    item.controller == id && others.length ? fold(`sent ${item.file}`, t('source_sent', {count: item.readings.length}), [...Map.groupBy(item.readings, one => one.resource)].map(([sender, values]) => `<div class="item"><button class="plain" data-r="${esc(sender)}"><b>${esc(nm(sender))}</b></button>${
      values.map(one => `<div class="line small"><span class="grow sub">${esc(metric(sender, one.metric)[0])}</span><span class="num ${one.alarm ? 'bad-text' : ''}">${one.counter ? T('source_counts') : `${nf(one.value)}${esc(unit(one.unit))}`}</span></div>`).join('')}</div>`).join('')) : ''}<div class="row">${sourceLink({file: item.file, id}, `${nm(id)} · ${item.protocol}`, `${ic('file-text')}${T('source_last')}`, 'btn lite')}</div>`
}).join('')

/** What each protocol is and how it looks on the wire: the same for every run. */
const protocols = () => PROTOCOLS.map(([name, key]) => card(name, `<div class="prose"><p>${esc(explain(`protocol.${key}.what`))}</p><p>${esc(explain(`protocol.${key}.wire`))}</p></div>
  <p class="small">${T('source_example')}${colon()}<code>${esc(explain(`protocol.${key}.example`))}</code></p>`)).join('')

// --- wall

/** Seconds since ACO last answered, and how that looks: amber after 10 s, red after 30 s. */
export function wallAge() {
  const seconds = Math.max(0, Math.round((Date.now() - (S.answered || Date.now())) / 1000))
  // ACO is asked every 2 seconds: the wall stays quiet until 10 seconds have passed without an answer
  return seconds < 10 ? ['', ''] : [seconds >= 30 ? 'stopped' : 'late', t('wall_age', {count: nf(seconds)})]
}

const SEP = '<span class="w-sep"> · </span>'  // between the parts of a line: they are not sentences
const seen = new Map()  // change -> when the wall first showed it, to highlight what is new
const SHOWN_NEW = 60000

/** For the wall of the operations centre: one view for everyone, read from afar, used by nobody. */
function wall(data) {
  if (!data.run) return `<div class="wall"><div class="w-top">ACO${t('stop')}${T('no_run')}</div></div>`
  data.reach = new Set(data.behind)
  const states = Object.fromEntries(Object.keys(S.names.resources).map(id => [id, stateOf(id, data)]))
  const now = seconds(data.run.now), open = data.incidents.filter(item => item.state == 'open')
  const tag = number => `<span class="w-no ${esc(open.find(item => item.number == number)?.priority || '')}">#${number}</span>`
  const [ageClass, age] = wallAge()
  const top = `<div class="w-top"><b>ACO</b><span>${T('wall_time', {time: clock(data.run.now)})}</span><span${S.run != null ? ' class="warn-text"' : ''}>${T('run')} ${data.run.number}${S.run != null ? ` · ${T('older_run')}` : ''}</span>
    <span class="${data.mode == 'act' ? 'w-acts' : ''}">${data.mode == 'act' ? T('wall_mode_act') : T('wall_mode_advice')}</span><span id="wall-age" class="${ageClass}">${esc(age)}</span></div>`

  // left: what is broken
  const things = Object.keys(states).filter(id => !type(id)[2]), count = state => things.filter(id => states[id] == state).length
  const power = data.limits.filter(near).map(item => `<li class="w-row w-power"><b>${esc(nm(item.resource))}</b>
    <span class="num ${item.value >= item.limit ? 'bad-text' : 'warn-text'}">${T('of_limit', {value: nf(item.value)})}</span>
    <span class="track"><i class="${item.value >= item.limit ? 'bad' : 'warn'}" style="width:${Math.min(item.value / item.limit, 1) * 100}%"></i></span>
    <span class="sub">${item.highest == null ? '' : T('wall_power_high', {value: nf(item.highest)})}</span></li>`)
  const figure = (value, key, kind) => `<div class="w-fig ${value ? kind : ''}"><b>${nf(value)}</b><span>${T(key)}</span></div>`
  const ago = at => {
    const minutes = Math.max(0, Math.round((now - seconds(at)) / 60))
    return minutes < 120 ? t('wall_ago', {count: nf(minutes)}) : t('wall_ago_h', {count: nf(Math.round(minutes / 60))})
  }
  // what an incident puts at risk, by type: a name when it is one, else the type and how many
  const reach = item => {
    const kinds = {}
    for (const id of item.behind || []) if (!type(id)[2]) (kinds[resource(id)[1]] ??= []).push(id)
    const all = Object.values(kinds).flat()
    if (all.length <= 3) return all.sort(natural).map(id => esc(nm(id)))
    return Object.entries(kinds).sort((a, b) => b[1].length - a[1].length)
      .map(([kind, ids]) => ids.length == 1 ? esc(nm(ids[0])) : `${esc(S.names.types[kind]?.[0] || kind)} ×${ids.length}`)
  }
  const incident = item => `<li class="w-inc">${tag(item.number)}<div><b>${item.cause ? esc(nm(item.cause)) : T('cause_unknown')}</b>${item.cause ? `<span class="sub"> ${esc(item.kind)}</span>` : ''}
    <div class="sub">${[item.taken_by ? T('in_charge', {person: item.taken_by}) : `<span class="warn-text">${T('nobody')}</span>`, T('wall_ago_at', {ago: ago(item.opened)}),
      item.flights ? `<span class="bad-text">${T('wall_flights_hit', {count: item.flights})}</span>` : ''].filter(Boolean).join(SEP)}</div>
    ${item.services.length ? `<div><span class="sub">${T('wall_inc_services')}${colon()}</span>${item.services.map(one => `<span class="${one.state == 'failing' ? 'bad-text' : 'warn-text'}">${esc(nm(one.service))}</span>`).join(SEP)}</div>` : ''}
    ${reach(item).length ? `<div><span class="sub">${T('wall_reaches')}${colon()}</span>${reach(item).join(SEP)}</div>` : ''}</div></li>`
  const waiting = data.waiting.map(item => `<li class="w-inc">${item.incident ? tag(item.incident) : '<span></span>'}<div><b>${esc(item.name)}</b>${
    item.cause ? `<span class="sub"> ${esc(nm(item.cause))}</span>` : ''}${item.incident ? '' : `<span class="sub"> ${T('wall_setting')}</span>`}</div></li>`)
  const work = [...data.orders.map(item => `<li class="w-inc">${item.incident ? tag(item.incident) : '<span></span>'}<div><b>${esc(nm(item.resource))}</b>
    <span class="sub"> ${T('wall_order', {number: item.number})}</span>${SEP}${item.overdue ? `<span class="bad-text">${T('wall_overdue')}</span>` : `<span class="sub">${T('wall_due', {time: clock(item.due)})}</span>`}</div></li>`),
    ...data.maintenance.map(item => `<li class="w-inc"><span></span><div><b>${item.resources.map(nm).map(esc).join(comma())}</b> <span class="sub">${T('wall_maintenance', {time: clock(item.until)})}</span></div></li>`)]
  // when nothing is broken: how long it has been calm; always: what the next day brings
  const calm = `<li><b>${count('abnormal') ? T('incidents_none') : T('wall_nothing')}</b><div class="sub">${data.last ? T('wall_last', {number: data.last.number, ago: ago(data.last.closed)}) : T('wall_no_incident')}</div></li>`
  const nextDay = data.coming.map(item => {
    const when = item.at ? `<span class="num sub">${clock(item.at)}</span>` : '<span></span>'
    if (item.kind == 'maintenance') return `<li class="w-row w-next">${when}<span><b>${item.resources.map(nm).map(esc).join(comma())}</b> <span class="sub">${T('wall_c_maintenance')}</span></span></li>`
    if (item.kind == 'inspection') return `<li class="w-row w-next">${when}<span><b>${esc(nm(item.resource))}</b> <span class="sub">${T('wall_c_inspection')}</span>${
      item.due ? ` <span class="warn-text">${T('wall_c_due')}</span>` : ''}${item.missed ? ` <span class="bad-text">${T('wall_c_missed', {count: item.missed})}</span>` : ''}</span></li>`
    return `<li class="w-row w-next">${when}<span><b>${esc(nm(item.resource))}</b> <span class="${item.value < 0.75 ? 'bad-text' : 'warn-text'}">${T('wall_c_wear', {value: nf(item.value)})}</span></span></li>`
  })
  const part = (key, rows) => rows.length ? `<div class="w-part"><h2>${T(key)}</h2><ul class="w-list">${rows.join('')}</ul></div>` : ''
  const left = `<section class="w-col"><div class="w-part"><h2>${T('wall_broken')}</h2><div class="w-figs">${figure(count('abnormal'), 'wall_failing', 'bad')}${figure(count('reached'), 'wall_at_risk', 'warn')}${figure(data.silent.filter(id => !type(id)[2]).length, 'wall_silent', 'silent')}</div>
    <ul class="w-list">${open.length ? open.map(incident).join('') : calm}</ul></div>
    ${part('wall_power', power)}${part('wall_waiting', waiting)}${part('wall_work', work)}${part('wall_coming', nextDay.length ? nextDay : [`<li class="sub">${T('wall_nothing_planned')}</li>`])}</section>`

  // middle: the plan, with a mark where each incident has its cause
  const shown = S.names.plans[0]
  // below the plan, in the room that it leaves: passengers who depart and arrive in each quarter hour of the next three hours
  const slots = data.traffic, total = slot => slot.departures + slot.arrivals, most = Math.max(1, ...slots.map(total)) * 1.25  // room above the highest for its figure
  const peak = slots.reduce((best, slot) => total(slot) > total(best) ? slot : best, slots[0])
  const column = slot => `<div class="w-slot"><div class="w-stack" style="height:${total(slot) / most * 100}%">${
    slot == peak && total(slot) ? `<b class="num">${nf(total(slot))}</b>` : ''}<i class="dep" style="flex:${slot.departures}"></i><i class="arr" style="flex:${slot.arrivals}"></i></div>${
    (seconds(slot.at) + S.names.offset) % 1800 == 0 ? `<span class="num">${clock(slot.at)}</span>` : '<span></span>'}</div>`
  const strip = slots.length ? `<div class="w-traffic"><h2>${T('wall_traffic')}<span class="w-note"><i class="dep"></i>${T('wall_departing')} <i class="arr"></i>${T('wall_arriving')}${
    total(peak) ? `${SEP}${T('wall_peak', {count: nf(total(peak)), time: clock(peak.at)})}` : ''}</span></h2><div class="w-bars">${slots.map(column).join('')}</div></div>` : ''
  const middle = `<section class="w-plan"><div class="w-map">${shown ? plan(shown, within(states), () => '', {parked: data.parked, own: states, marks: open, aircraft: aircraftTips(data)}) : ''}</div>
    ${strip}</section>`

  // right: services, flights, passengers; each fact once, linked by the number of the incident
  const behind = id => open.filter(item => item.services.some(one => one.service == id)).map(item => tag(item.number)).join(' ')
  const services = Object.keys(S.names.resources).filter(id => type(id)[2])
  const used = id => data.availability[id]?.allowance ? data.availability[id].used / data.availability[id].allowance : 0
  const sorted = services.slice().sort((a, b) => ORDER.indexOf(stateOf(a, data)) - ORDER.indexOf(stateOf(b, data))
    || (resource(a)[2] || '').localeCompare(resource(b)[2] || '') || used(b) - used(a) || natural(nm(a), nm(b)))
  const unmeasured = id => stateOf(id, data) == 'unknown'
  const downtime = id => !data.availability[id] ? `<span class="sub">${T('wall_no_target')}</span>` : unmeasured(id) ? `<span class="sub">${T('wall_unmeasured')}</span>`
    : T('minutes_of', {used: nf(data.availability[id].used), all: nf(data.availability[id].allowance)})
  const bar = id => data.availability[id] && !unmeasured(id) ? `<span class="track"><i class="${used(id) >= 1 ? 'bad' : used(id) >= 0.75 ? 'warn' : ''}" style="width:${Math.min(used(id), 1) * 100}%"></i></span>` : '<span></span>'
  const service = id => `<li class="w-row w-svc"><span class="w-tags">${behind(id)}</span><b>${esc(nm(id))}</b><span class="${data.services[id] == 'failing' ? 'bad-text' : 'warn-text'}">${data.services[id] ? T(data.services[id]) : ''}</span>
    <span class="num ${used(id) >= 1 ? 'bad-text' : used(id) >= 0.75 ? 'warn-text' : 'sub'}">${downtime(id)}</span>${bar(id)}</li>`
  const serviceCard = `<div class="w-card"><h2>${T('wall_services')}<span class="w-note">${T('wall_downtime')}</span></h2><ul class="w-list">${sorted.map(service).join('')}</ul></div>`
  const need = name => name == 'gate' ? t('wall_gate') : name == 'belt' ? t('wall_belt') : nm(name)
  const hit = data.flights.filter(item => item.effect && seconds(item.expected) >= now).sort((a, b) => seconds(a.expected) - seconds(b.expected))
  const flight = item => `<li class="w-row w-flight"><span class="w-tags">${item.incident ? tag(item.incident) : ''}</span><span class="num">${clock(item.expected)}</span><b>${esc(item.number)}</b><span>${esc(nm(item.gate))}</span>
    <span class="sub">${item.needs.map(need).map(esc).join(comma())}</span><span>${item.effect == 'affected' ? `<span class="bad-text">${T('wall_hit')}</span>` : ''}</span></li>`
  const risk = data.affected.all - data.affected.flights
  const counts = [data.affected.flights ? `<span class="bad-text">${T('wall_flights_hit', {count: data.affected.flights})}</span>` : '',
    risk ? `<span class="warn-text">${T('wall_flights_risk', {count: nf(risk)})}</span>` : ''].filter(Boolean).join(SEP)
  const coming = data.flights.filter(item => seconds(item.expected) >= now && seconds(item.expected) < now + 3600)
  const many = kind => coming.filter(item => item.kind == kind).length, late = coming.filter(item => item.state == 'delayed').length
  const traffic = `${T('wall_next_hour')}${colon()}${[T('wall_departures', {count: many('departure')}), T('wall_arrivals', {count: many('arrival')}),
    late ? `<span class="warn-text">${T('wall_delayed', {count: late})}${late <= 3 ? colon() + coming.filter(item => item.state == 'delayed').map(item => esc(item.number)).join(comma()) : ''}</span>` : T('wall_none_delayed')].join(esc(comma()))}`
  const passengers = coming.reduce((sum, item) => sum + (item.passengers || 0), 0)
  const flightCard = `<div class="w-card"><h2>${T('flights')}</h2><div class="w-lead">${traffic}${comma()}${T('wall_passengers_next', {count: passengers == 1 ? 1 : nf(passengers)})}</div><ul class="w-list">${counts ? `<li><b>${counts}</b></li>${hit.map(flight).join('')}`
    : `<li class="sub">${T('wall_flights_none')}</li>`}</ul></div>`
  const right = `<section class="w-col w-right">${serviceCard}${flightCard}</section>`

  // bottom: the last changes, newest first
  const at = Date.now(), first = !seen.size
  const changes = (data.changes || []).map(item => {
    const key = `${item.at}|${item.text}`
    if (!seen.has(key)) seen.set(key, first ? 0 : at)  // what was there when the wall opened is not new
    return `<span class="w-change ${at - seen.get(key) < SHOWN_NEW ? 'new' : ''}"><span class="num">${clock(item.at)}</span>${item.incident ? tag(item.incident) : ''}${esc(item.text)}</span>`
  })
  const news = `<div class="w-news"><b>${T('wall_latest')}</b><div class="w-band"><div class="w-track" data-count="${changes.length}">${changes.join('') || `<span class="sub">${T('wall_no_changes')}</span>`}</div></div></div>`
  return `<div class="wall">${top}<div class="w-body">${left}${middle}${right}</div>${news}</div>`
}

/** After the wall was drawn: each list shows the rows that fit and counts the rest; the line of changes moves when it is too long. */
export function fitWall() {
  for (const list of document.querySelectorAll('.wall .w-list')) {
    list.querySelector('.w-more')?.remove()
    const rows = [...list.children]
    rows.forEach(row => { row.hidden = false })
    if (list.scrollHeight <= list.clientHeight + 1) continue
    const more = document.createElement('li')
    more.className = 'w-more sub'
    list.append(more)
    let hidden = 0
    for (const row of rows.reverse()) {
      if (list.scrollHeight <= list.clientHeight + 1) break
      row.hidden = true
      more.textContent = t('wall_more', {count: ++hidden})
    }
  }
  const track = document.querySelector('.wall .w-track'), band = track?.parentElement
  if (!track) return
  track.querySelectorAll('.copy').forEach(one => one.remove())
  const moves = track.scrollWidth > band.clientWidth && !matchMedia('(prefers-reduced-motion: reduce)').matches
  track.classList.toggle('moves', moves)
  if (!moves) return
  for (const one of [...track.children]) track.append(Object.assign(one.cloneNode(true), {className: one.className + ' copy'}))
  const duration = Math.max(Number(track.dataset.count), 1) * 3  // about one change every 3 seconds
  track.style.animationDuration = `${duration}s`
  track.style.animationDelay = `-${(Date.now() / 1000) % duration}s`  // the same place after the wall is drawn again
}

export const PAGES = {overview, supervisor, engineer, incident, reviews, review, simulation, settings, help, wall}

// --- the side panel

const MEMBERS = 8  // resources of one part of a group before the others fold

/** A type broken down by owning system, or a system by type: each part with its states and its resources, those in trouble first. */
function group({by, key}) {
  const states = Object.fromEntries(Object.keys(S.names.resources).filter(id => equipped(id) && (by == 'type' ? resource(id)[1] : owner(id) || '') == key)
    .map(id => [id, stateOf(id, {...S.data, reach: S.data?.reach})])), ids = Object.keys(states)
  const other = by == 'type' ? 'system' : 'type', parts = [...parted(ids, other)], rank = id => ORDER.indexOf(states[id])
  const button = id => `<button class="inc slim" data-r="${esc(id)}">${cell(states[id])}<span>${esc(nm(id))}</span></button>`
  const part = ([name, members]) => {
    const sorted = members.sort((a, b) => rank(a) - rank(b) || byKind(a, b)), first = Math.max(MEMBERS, members.filter(id => rank(id) < ORDER.indexOf('normal')).length)
    const counts = ORDER.map(state => [state, members.filter(id => states[id] == state).length]).filter(([, count]) => count)
    return `<h3>${esc(groupName({by: other, key: name}))} ×${members.length}</h3><p class="small sub counts">${counts.map(([state, count]) => `<span>${cell(state)}${T(state == 'unknown' ? 'board_unread' : state)} <b class="num">${count}</b></span>`).join('')}</p>${
      sorted.slice(0, first).map(button).join('')}${sorted.length > first ? fold(`group ${by} ${key} ${name}`, t('and_more', {count: sorted.length - first}), sorted.slice(first).map(button).join('')) : ''}`
  }
  const named = parts.filter(([name]) => name).length
  return `<p class="sub">${T('group_count', {count: ids.length})}${comma()}${T(`group_in_${other}`, {count: named})}</p>${parts.map(part).join('')}`
}

export function panel() {
  const before = S.trail[S.at - 1], after = S.trail[S.at + 1], called = place => place.open ? nm(place.open) : place.sheet.group ? groupName(place.sheet.group) : place.sheet.title
  const step = (by, name, tip) => `<button class="plain step" data-step="${by}" data-tip="${esc(tip)}" aria-label="${esc(tip)}">${ic('arrow-left')}<span>${esc(name)}</span></button>`
  const way = before || after ? `<div class="way">${before ? step(-1, called(before), t('back_to', {name: called(before)})) : ''}${after ? step(1, called(after), t('forward_to', {name: called(after)})) : ''}</div>` : ''
  // the top stays in sight while the rest scrolls; parts: [[data-part, its name], ...]
  const head = (name, more = '', help = '', parts = []) => `<div class="top">${way}<div class="head"><h2 class="name">${esc(name)}${help ? hint(help) : ''}</h2><button class="btn lite solo" data-close aria-label="${T('close')}">${ic('x')}</button></div>${
    parts.length > 1 ? `<div class="parts">${parts.map(([part, label]) => `<button class="plain link" data-jump="${part}">${esc(label)}</button>`).join('')}</div>` : ''}</div>${more}`
  if (S.sheet) {
    const {title, found, members, states, source} = S.sheet
    if (S.sheet.group) return head(groupName(S.sheet.group), '', 'group') + group(S.sheet.group)
    if (S.sheet.agent) return head(t('agent')) + (found ? agent(found) : `<p class="sub">${T('loading')}</p>`)
    if (source && found) return head(title) + (source.file ? found.sources.map(item => `<p class="sub">${esc(item.name)}${comma()}${esc(item.address)}</p>${exchange(item)}`).join('') : `<p><span class="seg">${[['no', 'speak_protocols'], ['yes', 'speak_whom']].map(([value, key]) => `<button data-speakers="${value}" aria-pressed="${S.speakers == (value == 'yes')}">${T(key)}</button>`).join('')}</span></p>${S.speakers ? speakers(found.speaks) : sources(found.sources, found.at, found.lost)}`)
    return head(title) + (members ? members.map(id => `<button class="inc slim" data-r="${esc(id)}">${cell(states[id])}<span>${esc(nm(id))}</span></button>`).join('') : found ? lines(found) : `<p class="sub">${T('loading')}</p>`)
  }
  const data = S.detail, id = S.open
  if (!data || data.id != id) return head(nm(id))
  const services = S.data?.services, known = Array.isArray(services) ? Object.fromEntries(services.map(item => [item.service, S.data.state == 'closed' || !['failing', 'at_risk'].includes(item.state) ? null : item.state])) : services
  const all = {states: {...S.data?.states, [id]: data.state}, services: {...known, ...(data.service ? {[id]: data.service} : {})}, reach: S.data?.reach}
  const state = stateOf(id, all), [, domain] = type(id), [, kind, level, place] = resource(id)
  // each group of relations with the resources in trouble first
  const rank = one => ORDER.indexOf(stateOf(one, all)), sorted = found => found.slice().sort(([a], [b]) => rank(a) - rank(b) || natural(nm(a), nm(b)))
  const groups = found => grouped(sorted(found))
  const located = place ? [[place, S.names.relations.LOCATED_IN[0]]] : []  // a failed place affects what is in it
  const mark = one => S.data?.states ? cell(stateOf(one, all)) : ''
  const box = (one, tip) => `<button class="thing" data-r="${esc(one)}" data-tip="${esc(tip)}">${mark(one)}<span>${esc(nm(one))}</span></button>`
  const relations = around(id, `${mark(id)}<b>${esc(nm(id))}</b>`, {needs: groups([...data.needs, ...located]), used: groups(data.used), linked: groups(data.linked),
    far: {count: data.far.length, content: farther(id, sorted(data.far), box, mark)}},
  one => box(one, S.names.types[resource(one)[1]]?.[0] || ''))
  return head(nm(id), `<p>${cell(state)} <b>${data.service ? T(data.service) : T(state)}</b> <span class="sub">${esc(level || '')}</span></p>
    <p class="sub small">${toHelp(S.names.types[kind]?.[0] || kind, kind, t('type_open'))}${[place && nm(place), data.team, owner(id) && `${t('owning_system')}${colon()}${groupName({by: 'system', key: owner(id)})}`, data.status, data.safety && t('safety_critical')].filter(Boolean).map(text => comma() + esc(text)).join('')}<br>${esc(id)}</p>${data.fields.length ? attributes(data.fields) : ''}${data.incidents.length ? `<p>${incidentLinks(data.incidents)}</p>` : ''}
    ${data.condition === false ? '' : `<h3 data-part="condition">${T('condition')}</h3><div class="cond">${bar(data.condition)}${tipped(data.condition == null ? T('unknown') : nf(data.condition), t('condition_tip'), 'num')}</div>${
      embed(['condition', id, ...(S.data?.run ? ['--run', `${S.data.run.number}`] : [])], {title: false})}`}
    ${data.charts.length ? `<div data-part="readings">${data.charts.map(item => chart(item, 'drawer')).join('')}</div>` : data.state == 'unknown' || !data.state ? `<p class="note">${T('no_readings')}</p>` : ''}${data.sources.length ? `<h3 data-part="source">${T('part_source')}</h3>${origin(id, data.sources)}` : ''}${relations && `<div data-part="relations">${relations}</div>`}
    <div class="row more">${asking(null, t('agent_resource', {name: nm(id)}), 'sparkles', true)}${reading(['history', id], t('history'))}</div>
    ${type(id)[2] && may('site') && S.run == null ? fold(`report ${id}`, t('report'), form(['report', id, '--text=@text'], [area('text', t('report_text'), {required: true})], t('report'), {icon: 'flag'})) : ''}`, 'resource', [data.condition !== false && ['condition', t('condition')], data.charts.length && ['readings', t('part_readings')], data.sources.length && ['source', t('part_source')], relations && ['relations', t('part_relations')]].filter(Boolean))
}
