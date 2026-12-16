// The pages. Each one gets its data and returns HTML; nothing here changes anything.
import {S, t, T, esc, ic, nf, nm, resource, type, when, moment, clock, comma, colon, unit, metric, may, ORDER, stateOf, cell} from './core.js'
import {limits, flights, diagram, chart} from './draw.js'
import {plan} from './plan.js'
import {doing, judging, reading, exporting, form, field, area, pick, tick, fold, card, none, blank, lines, embed, priority, incidentLine, action, order, service, notice} from './parts.js'

const stateText = (id, data) => data.services?.[id] ? T(data.services[id]) : T(stateOf(id, data))
const title = (text, more = '') => `<div class="state"><h1>${esc(text)}</h1>${more}</div>`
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

/** Airport services, and apart from them the state of everything else by kind. */
function board(data, states) {
  const ids = Object.keys(S.names.resources), shown = {}
  const dim = id => S.filter && S.filter != states[id] ? 'dim' : ''
  for (const id of ids) {
    const [, domain, service] = type(id), lane = domain == 'APT' ? 'places' : domain
    if (service) continue
    ;((shown[lane] ||= {})[resource(id)[1]] ||= []).push(id)
  }
  const rank = id => ORDER.indexOf(states[id]), marked = found => found.filter(id => rank(id) == 0).length * 1000 + found.filter(id => rank(id) == 1).length
  const lane = name => Object.entries(shown[name] || {}).sort((a, b) => marked(b[1]) - marked(a[1]) || b[1].length - a[1].length).map(([kind, found]) =>
    `<div class="group"><span>${esc(S.names.types[kind][0])} ×${found.length}</span><div class="cells">${found.sort((a, b) => rank(a) - rank(b)).map(id =>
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
  const counted = Object.values(data.services), failing = counted.filter(state => state == 'failing').length
  const short = `<div class="line"><span class="grow">${T('services_short', {failing, risk: counted.length - failing})}</span><button data-view="business">${T('view_business')}</button></div>`
  return [card(t('lane_services'), `<p class="sub small">${T('services_about')}</p>${services}`, {kind: 'services'}), card(t('lane_services'), short),
    card(t('all_resources'), groups('IT') + groups('MEC') + groups('places'), {aside: legend, kind: 'board'})]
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
  if (S.names.plans_refused.length) return card(t('plan'), notice(t('not_shown'), S.names.plans_refused))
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
  const map = `<div class="minimap">${plan(top, worst, dim, {mini: true, here: trail, parked})}</div>`
  return card(`${t('plan')}${colon()}${shown.title}`, `<div class="plans">${plan(shown, worst, dim, {parked})}${map}</div>`, {aside, kind: 'plan'})
}

function overview(data) {
  if (!data.run) return simulated(data)
  data.reach = new Set(data.behind)
  const states = Object.fromEntries(Object.keys(S.names.resources).map(id => [id, stateOf(id, data)]))
  const view = S.view || (S.people.find(item => item.name == S.person)?.view == 'business' ? 'business' : 'technical')
  const [first] = data.waiting, [services, short, all] = board(data, states), business = view == 'business'
  const decide = first ? `<div class="decide"><div><div class="small sub">${T('waits', {count: data.waiting.length})}</div><b>${esc(first.name)}</b>${first.cause ? comma() + esc(nm(first.cause)) : ''}</div>
    <a class="btn main" href="${first.incident ? `#/incident/${first.incident}` : '#/maintenance'}">${T('open_decision')}</a></div>` : ''
  const views = `<span class="seg">${['technical', 'business'].map(name => `<button data-view="${name}" aria-pressed="${view == name}">${T(`view_${name}`)}</button>`).join('')}</span>`
  const failing = Object.values(data.services).includes('failing')
  const air = !failing ? data.affected.all ? T('flights_risk', {count: nf(data.affected.all)}) : '' : data.affected.flights ? T('flights_affected', {flights: nf(data.affected.flights), passengers: nf(data.affected.passengers)}) : ''
  const alarms = data.alarms.length ? `<div class="alarm">${ic('alert-triangle')}<b>${T('fire_alarm')}</b> ${data.alarms.map(nm).map(esc).join(comma())} <a href="#/maintenance">${T('details')}</a></div>` : ''
  const flying = card(t('flights'), flights(data), {aside: `<span class="sub">${air}</span>`, kind: 'flights'})
  return `${alarms}<div class="state"><div><h1>${esc(headline(data, states, view))}</h1><div class="under">${views}${data.mode == 'advice' ? `<span class="sub">${T('mode_advice_now')}</span>` : ''}</div></div>${decide}</div>
    <div class="grid"><div class="col">${card(t('open_incidents'), data.incidents.length ? data.incidents.map(item => incidentLine(item, business)).join('') : none('incidents_none'))}${
    card(t(business ? 'limits_people' : 'limits_power'), limits(data.limits.filter(item => (item.unit == 'people') == business), false, business ? 'limits_people_none' : 'limits_power_none'))}</div>
    <div class="col">${business ? services + flying + plans(byServices(states), data.parked) : all + plans(states, data.parked) + short}</div></div>`
}

// --- incidents

function incidents(data) {
  if (!data.run) return simulated(data)
  const open = data.incidents.filter(item => item.state == 'open'), rest = data.incidents.filter(item => item.state != 'open')
  const waiting = data.actions.filter(item => item.waits), orders = data.orders.filter(item => item.state == 'open'), closed = data.orders.filter(item => item.state != 'open')
  return title(t('incidents')) + `<div class="halves"><div class="col">${card(t('open_incidents'), open.length ? open.map(incidentLine).join('') : none('incidents_none'))}
    ${rest.length ? card(t('earlier_incidents'), rest.map(incidentLine).join('')) : ''}</div>
    <div class="col">${waiting.map(item => action(item, true)).join('')}${orders.length ? orders.map(item => order(item, true)).join('') : card(t('orders'), none('orders_none'))}
    ${closed.length ? fold('closed orders', t('orders_closed', {count: closed.length}), `<div class="col">${closed.map(item => order(item, true)).join('')}</div>`) : ''}</div></div>`
}

const STEPS = ['detected', 'cause', 'proposal', 'approval', 'action', 'check', 'review', 'lesson']
const GROUPS = {change: 'git-commit', alert: 'bell', log: 'file-text', incident: 'flag', action: 'bolt', order: 'tool', review: 'clipboard-check'}

const timeline = found => `<ol class="time">${found.map(item => `<li><span class="num">${when(item.at)}</span><span class="sub">${ic(GROUPS[item.group])}${T(`group_${item.group}`)}</span>
  <span>${esc(item.text)}${item.ended ? ` <span class="small sub">(${T('until', {time: when(item.ended)})})</span>` : ''}${
  item.original ? `<br><q lang="">${esc(item.original)}</q>${item.count > 1 ? ` ×${item.count}` : ''} <span class="small sub">(${T('original')})</span>` : ''}</span></li>`).join('')}</ol>`

function causes(data) {
  const row = item => `<div class="line">${cell(stateOf(item.resource, data))}<span><button class="plain" data-r="${esc(item.resource)}">${esc(nm(item.resource))}</button>${colon()}${esc(item.kind)}
    <span class="sub small">${T('score', {score: nf(item.score)})}</span></span>${data.state == 'open' && !data.confirmed && may('work') ? doing(['confirm-cause', `${data.number}`, item.resource], t('confirm'), 'check') : ''}</div>`
  return data.candidates.length ? data.candidates.map(row).join('') : none('cause_unknown')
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
  const llm = data.assistant && may('work') ? card(t('llm'), `<p class="sub small">${T('llm_suggests')}</p><div class="row">${doing(['explain', `${number}`], t('llm_explain'), 'file-text', {sheet: t('llm_explain')})}${
    open ? doing(['suggest', `${number}`], t('llm_suggest'), 'bolt', {sheet: t('llm_suggest')}) : doing(['draft-report', `${number}`, '--view', S.view == 'technical' ? 'technical' : 'business'], t('llm_report'), 'clipboard-check', {sheet: t('llm_report')})}</div>${uses(data.uses)}`)
    : data.uses.length ? card(t('llm'), uses(data.uses)) : ''
  const closing = work ? card(t('close_incident'), form(['close', `${number}`, '--note=@note'], [area('note', t('close_note'), {hint: t('close_hint')})], t('close_incident')) + `<p class="small sub">${T('note_stays')}</p>`) : ''
  const other = fold(`request ${number}`, t('request'), form(['request', `${number}`, '@runbook'], [pick('runbook', t('request_which'), data.runbooks.map(item => [item.name, item.title]))], t('request_do'), {icon: 'bolt'}))
  const services = data.services.map(item => `<div class="line">${cell(item.state == 'failing' ? 'abnormal' : 'reached')}<button class="plain grow" data-r="${esc(item.service)}">${esc(nm(item.service))}</button><span class="sub small">${T(open ? item.state : `was_${item.state}`)}${
    item.minutes ? `${comma()}${T('minutes', {count: nf(item.minutes)})}` : ''}</span></div>`).join('')
  const air = data.flights.affected ? `<p class="note">${T(data.services.some(item => item.state == 'failing') && open ? 'flights_affected' : 'flights_depended', {flights: nf(data.flights.affected), passengers: nf(data.flights.passengers)})}</p>` : open && data.flights.at_risk ? `<p class="note">${T('flights_risk', {count: nf(data.flights.at_risk)})}</p>` : ''
  return `<a class="btn lite back" href="#/incidents">${ic('arrow-left')}${T('incidents')}</a>
    <div class="state top"><div><h1>${priority(data.priority, true)}${esc(name)}</h1><p class="sub">${facts.map(esc).join(t('stop'))}</p></div><div class="row">${work && data.taken_by != S.person ? doing(['take', `${number}`], t('take'), 'user-check') : ''}
    ${reading(['incident', `${number}`], t('full_text'))}${data.review && data.state == 'closed' ? `<a class="btn" href="#/reviews/${number}">${ic('clipboard-check')}${T('review')}</a>` : ''}</div></div>${steps}
    <div class="inpage"><div class="col">${card(t('path'), diagram(data) + extra + apart, {aside: `<span class="sub small">${T('path_about')}</span>`})}
    ${card(t('evidence'), data.charts.length ? `<div class="charts">${data.charts.map(item => chart(item, 'page')).join('')}</div>` : none('charts_none'))}${card(t('timeline'), timeline(data.timeline))}</div>
    <div class="col">${data.actions.slice().reverse().map(item => action(item)).join('') || card(t('proposal'), none('proposal_none'))}${data.orders.map(item => order(item)).join('')}
    ${card(t('possible_causes'), causes(data))}${card(t('lane_services'), (services || none('services_none')) + air)}${closing}${work && data.runbooks.length ? card('', other) : ''}${llm}
    ${data.similar.length ? card(t('similar'), data.similar.map(item => `<div class="line"><a class="grow" href="#/incident/${item.number}">${T('incident')} ${item.number}</a><span class="sub small">${T('alike', {share: nf(item.share * 100)})}</span></div>`).join('')) : ''}</div></div>`
}

/** Answers of the LLM that can be judged. */
const uses = found => found.slice(0, 12).map(item => `<div class="line"><button class="plain grow" data-sheet="${esc(JSON.stringify(['answers', `${item.number}`]))}" data-title="${esc(item.task)}">${esc(item.task)} ${item.number}</button>
  <span class="sub small">${moment(item.at)}${comma()}${esc(item.state)}</span>${item.answered && !item.judged && may('work') ? judging(item.number) : ''}</div>`).join('')

// --- maintenance

function maintenance(data) {
  if (!data.run) return simulated(data)
  const run = ['--run', `${data.run.number}`], latest = S.run == null, work = may('work')
  const condition = data.condition.map(item => {
    const bar = item.value == null ? '' : `<div class="track"><i class="${item.value < 0.25 ? 'bad' : item.value < 0.5 ? 'warn' : ''}" style="width:${item.value * 100}%"></i></div>`
    return `<div class="meter"><button class="plain" data-r="${esc(item.resource)}">${esc(nm(item.resource))}</button><span class="num">${item.value == null ? T('unknown') : T('condition_of', {value: nf(item.value)})}</span>${bar}
      <div class="small sub wide">${esc(item.reason || item.left || '')} <button class="plain link" data-sheet="${esc(JSON.stringify(['condition', item.resource, ...run]))}" data-title="${esc(nm(item.resource))}">${T('details')}</button></div></div>`
  }).join('')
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
  return title(t('maintenance')) + data.settings.filter(item => item.waits).map(item => action(item)).join('') + `<div class="halves"><div class="col">
    ${card(t('limits'), limits(data.limits, true))}${data.cooling ? card(t('cooling'), embed(['cooling', ...run]), {aside: reading(['cooling', '--results', ...run], t('cooling_results'))}) : ''}
    ${data.settings.filter(item => !item.waits).map(item => action(item)).join('')}</div>
    <div class="col">${card(t('condition'), condition || none('condition_none'), {aside: `<div class="row">${reading(['failures'], t('failures'))}${reading(['learned'], t('learned'))}</div>`})}
    ${card(t('alarms'), alarms || none('alarms_none'))}${card(t('inspections'), rounds || none('inspections_none'))}${card(t('maintenance_windows'), (planned || none('maintenance_none')) + plan)}</div></div>${resourceList()}`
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
  const figures = card(t('figures'), `<div class="form inline">${pick('figure', t('figures_show'), data.figures, one, {empty: t('figures_all')}).replace('<select', '<select data-figure')}</div>${embed(asked, {title: false})}`, {aside: exporting(asked)})
  const runs = data.runs.map(number => [number, `${t('run')} ${number}`]), pair = S.typed.pair
  const compare = data.runs.length > 1 ? card(t('compare'), `<form class="form inline" data-pair>${pick('first', t('run_first'), runs, pair?.[0] || data.runs[0])}${pick('second', t('run_second'), runs, pair?.[1] || data.runs[1])}<button class="btn">${T('compare_do')}</button></form>${
    pair ? embed(['compare', ...pair], {title: false}) : ''}`, {aside: pair ? exporting(['compare', ...pair]) : ''}) : ''
  return title(t('reviews')) + `<div class="grid"><div class="col">${card(t('reviews'), list || none('reviews_none'))}${card(t('records'), data.records.map(record).join('') || none('records_none'))}
    ${follow ? card(t('follow_ups'), follow) : ''}</div><div class="col">${shown}${llm(data)}${figures}${compare}</div></div>`
}

function llm(data) {
  const drafts = data.drafts.map(item => `<div class="line"><button class="plain grow" data-sheet="${esc(JSON.stringify(['drafts', `${item.number}`]))}" data-title="${esc(item.kind)} ${item.number}">${T('draft')} ${item.number}${colon()}${esc(item.kind)}</button><span class="sub small">${esc(item.state_name)}</span>${exporting(['drafts', `${item.number}`])}${
    item.state == 'proposed' && may(item.report ? 'work' : 'decide') ? doing(['accept-draft', `${item.number}`], t('accept'), 'check') : ''}</div>${item.state == 'proposed' && may('decide') ? fold(`draft ${item.number}`, t('decline'), form(['decline-draft', `${item.number}`, '--reason=@reason'], [area('reason', t('reason'), {required: true})], t('decline'), {icon: 'x'})) : ''}`).join('')
  const ask = data.assistant ? form(['ask', '--', '@question'], [area('question', t('llm_question'), {required: true})], t('llm_ask'), {icon: 'file-text', sheet: t('llm')}) : ''
  const since = data.assistant && may('work') ? `<div class="pair">${fold('lessons', t('llm_lessons'), form(['lessons', '--since=@since'], [field('since', t('closed_since'), {kind: 'date', required: true})], t('llm_lessons'), {sheet: t('llm_lessons')}))}${
    fold('report', t('llm_report'), form(['draft-report', '--since=@since', '--view=@view'], [field('since', t('closed_since'), {kind: 'date', required: true}), pick('view', t('view'), ['business', 'technical'].map(name => [name, t(`view_${name}`)]), 'business')], t('llm_report'), {sheet: t('llm_report')}))}</div>` : ''
  return data.assistant || drafts || data.uses.length ? card(t('llm'), `<p class="sub small">${T('llm_suggests')}</p>${ask}${since}${drafts ? `<h3>${T('drafts')}</h3>${drafts}` : ''}${data.uses.length ? `<h3>${T('answers')}</h3>${uses(data.uses)}` : ''}`) : ''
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
  const begin = form(['start'], [pick('scenario', t('scenario'), data.scenarios, 'flight-peak-change', {groups: true}), `<p class="small sub" data-whole="scenario">${esc(whole)}</p>`,
    pick('speed', t('speed'), SPEEDS.map(([value, key]) => [value, t(key)]), 30), field('seed', t('seed'), {kind: 'number', value: 1, required: true}), tick('fixed', t('run_fixed'), '1'), tick('without_actions', t('run_without'), '1')], t('run_start'), {icon: 'player-play', main: true, run: true})
  const rows = data.runs.map(item => [`<span class="num">${item.run}</span>`, `${esc(item.title)}${item.limits == 'fixed' ? `<br><span class="small sub">${T('run_fixed')}</span>` : ''}${item.actions ? '' : `<br><span class="small sub">${T('run_without')}</span>`}`,
    T(`run_${item.state}`), `<span class="whole">${moment(item.started)} –</span><br><span class="whole">${moment(item.now)}</span>`, item.right == null ? '–' : fold(`checks ${item.run}`, t(item.right ? 'run_right' : 'run_wrong'), checks(item.checks)),
    `<div class="row">${(S.run ?? data.runs[0].run) == item.run ? `<span class="sub">${T('run_shown')}</span>` : `<button class="btn lite" data-look="${item.run == data.runs[0].run ? '' : item.run}">${T('run_look')}</button>`}${
      item.state == 'waiting' && run && !busy ? `<button class="btn lite" data-continue="${item.run}">${ic('player-play')}${T('continue')}</button>` : ''}</div>`])
  const mode = `<p class="sub">${T(`mode_${data.mode}_about`)}</p>${may('decide') ? `<span class="seg">${['act', 'advice'].map(name => `<button data-do="${esc(JSON.stringify(['mode', name]))}" aria-pressed="${data.mode == name}">${T(`mode_${name}`)}</button>`).join('')}</span>` : ''}`
  return title(t('simulation')) + `<div class="grid"><div class="col">${card(t('run_new'), !run ? none('run_needs_role') : busy ? none('run_busy') : begin)}${card(t('mode'), mode)}</div>
    <div class="col">${card(t('runs'), rows.length ? table(['run', 'scenario', 'state', 'span', 'result', 'empty'].map(key => t(`head_${key}`)), rows) : none('runs_none'))}</div></div>`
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
  return title(t('settings')) + `<div class="halves"><div class="col">${card(t('own'), look)}${card(t('choice'), `<p class="sub">${T('choice_about')}</p>${choose}<div class="row">${doing(['choices', '--reset'], t('choice_reset'), 'refresh')}</div>`)}${card(t('llm'), model)}</div>
    <div class="col">${card(t('messages'), messages ? `<div class="tall">${messages}</div>` : none('messages_none'), {aside: data.messages.some(item => item.unread) ? doing(['messages'], t('mark_read'), 'check') : ''})}${card(t('people'), `<p class="sub">${T('no_passwords')}</p>${table([t('name'), t('role'), ''], people)}${add}`, {aside: reading(['refusals'], t('refusals'))})}</div></div>`
}

export const PAGES = {overview, incidents, incident, maintenance, reviews, simulation, settings}

// --- the side panel

export function panel() {
  const head = (name, more = '') => `<div class="head"><h2 class="name">${esc(name)}</h2><button class="btn lite solo" data-close aria-label="${T('close')}">${ic('x')}</button></div>${more}`
  if (S.sheet) {
    const {title, found, members, states} = S.sheet
    return head(title) + (members ? members.map(id => `<button class="inc slim" data-r="${esc(id)}">${cell(states[id])}<span>${esc(nm(id))}</span></button>`).join('') : found ? lines(found) : `<p class="sub">${T('loading')}</p>`)
  }
  const data = S.detail, id = S.open
  if (!data || data.id != id) return head(nm(id))
  const around = S.data?.services, known = Array.isArray(around) ? Object.fromEntries(around.map(item => [item.service, S.data.state == 'closed' || !['failing', 'at_risk'].includes(item.state) ? null : item.state])) : around
  const all = {states: {...S.data?.states, [id]: data.state}, services: {...known, ...(data.service ? {[id]: data.service} : {})}, reach: S.data?.reach}
  const state = stateOf(id, all), [, domain] = type(id), [, kind, level, place] = resource(id)
  const list = (key, found) => found.length ? `<h3>${T(key, {count: found.length})}</h3>${found.slice().sort((a, b) => ORDER.indexOf(stateOf(a, all)) - ORDER.indexOf(stateOf(b, all))).slice(0, 8).map(one =>
    `<button class="inc slim" data-r="${esc(one)}">${S.data?.states ? cell(stateOf(one, all)) : ''}<span>${esc(nm(one))}</span></button>`).join('')}${found.length > 8 ? `<p class="sub small">${T('and_more', {count: found.length - 8})}</p>` : ''}` : ''
  return head(nm(id), `<p>${cell(state)} <b>${data.service ? T(data.service) : T(state)}</b> <span class="sub">${esc(level || '')}</span></p>
    <p class="sub small">${[S.names.types[kind]?.[0] || kind, place && nm(place), data.team, data.status].filter(Boolean).map(esc).join(comma())}<br>${esc(id)}</p>${data.incidents.length ? `<p>${incidentLinks(data.incidents)}</p>` : ''}
    ${data.charts.length ? data.charts.map(item => chart(item, 'drawer')).join('') : data.state == 'unknown' || !data.state ? `<p class="note">${T('no_readings')}</p>` : ''}${list('needs', data.needs)}${list('used', data.used)}
    <div class="row more">${reading(['impact', id], t('impact', {count: data.behind}), 'arrows-split-2')}${reading(['history', id], t('history'))}</div>
    ${type(id)[2] && may('work') && S.run == null ? fold(`report ${id}`, t('report'), form(['report', id, '--text=@text'], [area('text', t('report_text'), {required: true})], t('report'), {icon: 'flag'})) : ''}`)
}
