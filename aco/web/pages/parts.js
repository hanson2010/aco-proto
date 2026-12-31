// Parts that several pages share: buttons and forms that run a command, texts of commands, actions and work orders.
import {levelTip, levels, S, t, T, esc, ic, nm, nf, cell, may, when, moment, comma, colon} from './core.js'

const json = value => esc(JSON.stringify(value))

/** A button that runs a command. With `sheet` the answer is a long text and goes into the side panel. */
export const doing = (args, label, icon, {main, sheet, go} = {}) =>
  `<button class="btn ${main ? 'main' : ''}" data-do="${json(args)}" ${go ? 'data-go' : ''} ${sheet ? `data-answer="${esc(sheet)}"` : ''}>${icon ? ic(icon) : ''}${esc(label)}</button>`

/** A button that opens the text of a reading command in the side panel. */
export const reading = (args, label, icon = 'file-text') => `<button class="btn lite" data-sheet="${json(args)}" data-title="${esc(label)}">${ic(icon)}${esc(label)}</button>`
export const exporting = args => `<button class="btn" data-export="${json(args)}">${ic('download')}${T('export')}</button>`

/** "@name" in args stands for a field; an argument whose field is empty is left out. */
/** talk: it asks the LLM, in the panel. */
/** blocked: {texts, resources} of what would refuse it now; the button is then disabled and the reasons stand beside it. */
export function form(args, fields, label, {icon = 'check', main, sheet, run, go, talk, blocked} = {}) {
  const key = args.join(' ')
  const why = blocked ? `<div class="blocked small">${blocked.texts.map(text => `<p>${esc(text)}</p>`).join('')}${blocked.resources.length
    ? `<p>${blocked.resources.map(name => `<button type="button" class="plain link" data-r="${esc(name)}">${esc(nm(name))}</button>`).join(comma())}</p>` : ''}</div>` : ''
  return `<form class="form" data-key="${esc(key)}" data-args="${json(args)}" ${run ? 'data-run' : ''} ${talk ? `data-talk="${esc(label)}"` : ''} ${go ? 'data-go' : ''} ${sheet ? `data-answer="${esc(sheet)}"` : ''}>${fields.join('')}
    ${why}<div class="row"><button class="btn ${main ? 'main' : ''}" ${blocked ? 'disabled' : ''}>${ic(icon)}${esc(label)}</button></div></form>`
}
export const field = (name, label, {kind = 'text', required, value, hint, min, max, help} = {}) => `<label><span>${esc(label)}${help ? mark(help) : ''}</span><input name="${name}" type="${kind}" ${
  required ? 'required' : ''} ${value == null ? '' : `value="${esc(value)}"`} ${hint ? `placeholder="${esc(hint)}"` : ''} ${min == null ? '' : `min="${esc(min)}"`} ${max == null ? '' : `max="${esc(max)}"`}></label>`
export const area = (name, label, {required, hint} = {}) =>
  `<label><span>${esc(label)}</span><textarea name="${name}" ${required ? 'required' : ''} ${hint ? `placeholder="${esc(hint)}"` : ''}></textarea></label>`
const options = (choices, value) => choices.map(([key, text]) => `<option value="${esc(key)}" ${String(key) === String(value) ? 'selected' : ''}>${esc(text)}</option>`).join('')
/** groups: choices are pairs of a heading and its choices. */
export const pick = (name, label, choices, value, {empty, groups, help} = {}) => `<label><span>${esc(label)}${help ? mark(help) : ''}</span><select name="${name}">${empty ? `<option value="">${esc(empty)}</option>` : ''}${
  groups ? choices.map(([heading, inside]) => `<optgroup label="${esc(heading)}">${options(inside, value)}</optgroup>`).join('') : options(choices, value)}</select></label>`
/** A new password: the present one, and the new one twice. first: right after signing in with a one-time password. */
export const passwordForm = (first = false) => `<form class="form" data-password>${first ? '' : `<p class="sub small">${T('password_change_about')}</p>`}
  <label><span>${T('password_old')}</span><input name="old" type="password" autocomplete="current-password" required></label>
  <label><span>${T('password_new')}</span><input name="new" type="password" autocomplete="new-password" minlength="10" required></label>
  <label><span>${T('password_again')}</span><input name="again" type="password" autocomplete="new-password" minlength="10" required></label>
  <div class="row"><button class="btn main">${ic('check')}${T('password_change')}</button></div></form>`

export const tick = (name, label, value, checked, help, about = '') => `<label class="tick" ${about}><input type="checkbox" name="${name}" value="${esc(value)}" ${checked ? 'checked' : ''}><span>${esc(label)}${help ? mark(help) : ''}</span></label>`
// a mark inside a label: field() already has a parameter named hint, for the placeholder
const mark = place => hint(place)

/** Something that opens, and stays open when the page is drawn again. */
/** tip: shown when the pointer rests on the label. */
/** mark: HTML after the label, such as what is wrong in what folds. */
export const fold = (key, label, content, tip = '', mark = '') => `<details data-fold="${esc(key)}" ${S.opened.has(key) ? 'open' : ''}><summary>${tip ? `<span class="tipped" data-tip="${esc(tip)}">${esc(label)}</span>` : esc(label)}${mark}</summary>${content}</details>`

export const table = (heads, rows) => `<div class="scroll"><table><thead><tr>${heads.map(head => `<th>${esc(head)}</th>`).join('')}</tr></thead><tbody>${
  rows.map(row => `<tr>${row.map(part => `<td>${part}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`

/** help: the place, for an ⓘ mark with its explanation (see HELP). */
export const card = (title, content, {aside = '', kind = '', help} = {}) =>
  `<section class="card ${kind}">${title ? `<div class="head"><h2>${esc(title)}${help ? hint(help) : ''}</h2>${aside}</div>` : ''}${content}</section>`
/** A card whose title is the text of this key, with the explanation of the same name. */
export const cardOf = (key, content, options = {}) => card(t(key), content, {help: key, ...options})

// --- help: places with an explanation -> the topic of the help page that tells more
export const HELP_GROUPS = {
  model: ['ontology', 'model_types', 'model_resources', 'model_relations', 'model_rules', 'model_events', 'data_sources'],
  incidents: ['loop', 'incidents', 'priority', 'model_actions', 'model_decisions'],
  airport: ['plans', 'safety', 'maintenance', 'flights'],
  working: ['views', 'simulation', 'reviews', 'llm'],
}
export const TOPICS = ['start', ...Object.values(HELP_GROUPS).flat()]
export const HELP = {
  open_incidents: 'incidents', acted: 'model_actions', all_resources: 'model_resources', group: 'model_resources', plan: 'plans', plan_business: 'plans', gate_chart: 'flights', alarms: 'safety',
  lane_services: 'model_resources', near_limits: 'flights', data_sources: 'data_sources', path: 'incidents', evidence: 'incidents', timeline: 'loop',
  possible_causes: 'incidents', proposal: 'model_actions', close_incident: 'incidents', similar: 'incidents', llm: 'llm', llm_says: 'llm', agent: 'llm', orders: 'model_actions',
  maintenance_windows: 'maintenance', limits: 'flights', condition: 'maintenance', inspections: 'safety', cooling: 'flights',
  closed_incidents: 'reviews', review: 'reviews', records: 'reviews', reports: 'reviews', follow_ups: 'reviews', proposals: 'model_decisions', figures: 'reviews', summary: 'reviews', runbooks: 'model_actions', run_new: 'simulation',
  runs: 'simulation', story: 'simulation', mode: 'model_actions', own: 'views', choice: 'priority', messages: 'priority', people: 'model_decisions', steps: 'loop',
  action: 'model_actions', order: 'model_actions', simulated: 'simulation', scenario: 'simulation', speed: 'simulation', seed: 'simulation',
  ask: 'simulation', suggested: 'incidents', decisions: 'model_decisions', staff_work: 'model_actions',
  // what of the model each page shows, beside its title, and the resource panel
  page_overview: 'ontology', page_supervisor: 'model_decisions', page_engineer: 'model_decisions', page_simulation: 'ontology',
  page_incident: 'ontology', page_reviews: 'ontology', page_review: 'ontology', page_settings: 'ontology', resource: 'model_resources',
}
/** The ⓘ mark of a place: its explanation on pointing or focus, its topic on a click. */
export function hint(place) {
  const text = S.texts[`explain.tip.${place}`]
  return text ? `<button type="button" class="hint" data-help="${HELP[place]}" data-tip="${esc(`${text} ${t('help_more')}`)}" aria-label="${esc(text)}">${ic('info-circle')}</button>` : ''
}
/** Text that leads to a type on the help page, with the same mark. */
export const toHelp = (text, kind, tip) => `<button type="button" class="hint named" data-kind="${esc(kind)}" data-tip="${esc(tip)}">${esc(text)}${ic('info-circle')}</button>`
export const none = key => `<p class="sub">${T(key)}</p>`

/** A whole page with nothing to show yet: a heading, a sentence, actions or a command. Short, so it is centered. */
/** code: one command, or several to type one after the other. */
export const blank = ({title, text, actions, code}) => `<div class="blank"><h1>${esc(title)}</h1>${text ? `<p class="sub">${esc(text)}</p>` : ''}${
  actions ? `<div class="row">${actions}</div>` : ''}${[code || []].flat().map(line => `<code>${esc(line)}</code>`).join('')}</div>`

/** A whole page that could not be shown, with its reasons. They are read line by line, so they stay left-aligned.
 *  A command at the end of a reason is set apart, as it is typed. */
export const notice = (title, reasons) => `<div class="notice"><h1>${esc(title)}</h1>${reasons.map(reason => {
  const [, text, command] = reason.match(/^(.*?)[:：]\s*(aco \S.*)$/s) || [, reason]
  return `<p>${esc(text)}</p>${command ? `<code>python -m ${esc(command)}</code>` : ''}`
}).join('')}</div>`

/** Buttons that record whether an answer of the LLM was right. */
export const judging = number => `<div class="row">${doing(['judge', `${number}`, '--right'], t('right'), 'check')}${doing(['judge', `${number}`, '--wrong'], t('wrong'), 'x')}</div>`

/** Lines of a command as (level, text). */
export function lines(found, {title = true} = {}) {
  return `<div class="lines">${found.map(([level, text], number) => {
    if (!number && !title) return ''
    const judged = text.match(/aco judge (\d+) --right/)
    if (judged) return may('work') ? judging(judged[1]) : ''
    const next = found[number + 1], heading = !level && next && next[0] > 0
    return heading ? `<h3>${levels(text.replace(/[:：]$/, ''))}</h3>` : `<p style="margin-left:${Math.max(0, level - 1) * 16}px">${levels(text)}</p>`
  }).join('')}</div>`
}

/** The text of a reading command as a part of the page. It is fetched after the page was drawn. */
/** part: takes the lines to show from those of the command. */
export function embed(args, {part = found => found, ...options} = {}) {
  const key = JSON.stringify(args), found = S.lines[key] ||= {args, stale: true}
  found.used = true
  if (found.refused) return found.refused.map(text => `<p class="note">${esc(text)}</p>`).join('')
  return found.lines ? lines(part(found.lines), options) : `<p class="sub">${T('loading')}</p>`
}

export const priority = (name, big) => name ? `<span class="p ${esc(name)} ${big ? 'big' : ''}" ${levelTip(name)} ${big ? 'tabindex="0"' : ''}>${esc(name)}</span>` : ''

/** What waits inside an open incident: the reason to open it. */
const nextOf = item => {
  const found = item.next, parts = found ? [found.actions && t('next_actions', {count: found.actions}), found.confirm && t('next_confirm'),
    found.orders && t('next_orders', {count: found.orders}), found.close && t('next_close')].filter(Boolean) : []
  return parts.length ? `<br><span class="next small">${parts.map(esc).join(comma())}</span>` : ''
}
/** An entry of a list that opens a page: the whole line is the link, with › at its end. */
export const GO = '<span class="go" aria-hidden="true">›</span>'

/** business: what the incident means for the airport instead of its cause. */
export function incidentLine(item, business = false) {
  const name = `${t('incident')} ${item.number}${colon()}`
  if (business && item.services) {
    const named = item.services.length ? item.services.slice(0, 2).map(one => `${nm(one.service)}${colon()}${t(one.state)}`).join(comma()) + (item.services.length > 2 ? ` +${item.services.length - 2}` : '') : t('no_service_affected')
    const now = item.state == 'open' && item.services.some(one => one.state == 'failing')  // as on the page of the incident
    const facts = [item.cause ? t('inc_cause', {cause: nm(item.cause)}) : '', item.flights ? t(now ? 'flights_affected' : 'flights_depended', {flights: nf(item.flights), passengers: nf(item.passengers)}) : '', item.taken_by ? t('in_charge', {person: item.taken_by}) : t(item.escalated ? 'with_duty' : 'nobody')].filter(Boolean)
    return `<a class="inc" href="#/incident/${item.number}"><span>${priority(item.priority)}</span><span><b>${esc(name + named)}</b><br><span class="sub">${facts.map(esc).join(t('stop'))}</span>${nextOf(item)}</span>${GO}</a>`
  }
  const facts = [t('opened', {time: when(item.opened)}), t('alerts', {count: item.alerts}), item.state == 'open' ? item.taken_by ? t('in_charge', {person: item.taken_by}) : t(item.escalated ? 'with_duty' : 'nobody') : t(`incident_${item.state}`, {number: item.merged_into})]
  return `<a class="inc" href="#/incident/${item.number}"><span>${priority(item.priority)}</span><span><b>${esc(name + (item.cause ? nm(item.cause) + comma() + item.kind : t('cause_unknown')))}</b><br>
    <span class="sub">${facts.map(esc).join(t('stop'))}</span>${nextOf(item)}</span>${GO}</a>`
}

/** The link to the incident at the end of a title line. */
const toIncident = (number, withIncident) => withIncident && number ? `<a class="to-inc small" href="#/incident/${number}">${T('incident')} ${number} ›</a>` : ''

/** What ACO proposes, with everything that a decision needs. */
export function action(item, withIncident) {
  const facts = [[item.steps.length > 1 ? t('steps') : t('step'), item.steps]]
  if (item.risk && item.state != 'advised') facts.push([t('risk'), [t(`risk_${item.risk.level}`)]])
  if (item.rehearsal) facts.push([t('rehearsal'), [item.rehearsal.outside ? t('rehearsal_bad', {readings: item.rehearsal.readings, count: item.rehearsal.outside}) : t('rehearsal_good', {readings: item.rehearsal.readings})]])
  if (item.undo.length) facts.push([t('undo'), item.undo])
  if (item.risk?.interrupts.length) facts.push([t('interrupts'), item.risk.interrupts.map(nm)])
  if (item.approvals.length) facts.push([t('approved_by'), [item.approvals.map(one => one.person || one).join(comma())]])
  const decide = item.waits && may('decide', item)
  return card(`${t('action')} ${item.number}`, `<div class="sub small">${esc(item.state_name)}</div>
    <h2 class="name">${esc(item.name)}</h2><dl>${facts.map(([name, found]) => `<dt>${esc(name)}</dt><dd>${found.map(esc).join('<br>')}</dd>`).join('')}</dl>
    ${item.state == 'advised' ? `<p class="note">${T('only_advice')}</p>` : ''}${item.waits && !decide ? `<p class="note">${T('admins_decide')}</p>` : decide && item.against ? `<p class="note">${esc(item.against)}</p>` : ''}
    ${decide ? `<div class="row">${item.against ? '' : doing(['approve', `${item.number}`], t('approve'), 'check', {main: true})}</div>${
      fold(`reject ${item.number}`, t('reject'), form(['reject', `${item.number}`, '--reason=@reason'], [area('reason', t('reason'), {required: true})], t('reject'), {icon: 'x'}))}` : ''}
    ${may('decide', item) ? item.blocked.map(id => `<p class="note">${T('blocked', {name: nm(id)})}</p>${fold(`clear ${id}`, t('clear'), form(['clear', id, '--note=@note'], [area('note', t('clear_note'), {required: true})], t('clear')))}`).join('') : ''}
    <div class="row more">${reading(['action', `${item.number}`], t('details'))}</div>`, {kind: item.waits ? 'decision' : '', help: 'action', aside: toIncident(item.incident, withIncident)})
}

export function order(item, withIncident) {
  const open = item.state == 'open', number = `${item.number}`
  const fields = [area('note', t('order_note'), {required: true})]
  if (item.check) fields.unshift(pick('cause', t('check_result'), [['right', t('check_right', {name: nm(item.resource)})], ['unknown', t('check_unknown')],
    ...item.check.others.map(id => [id, t('check_other', {name: nm(id)})])], '', {empty: t('check_choose')}))
  if (item.failures.length) fields.push(pick('found', t('order_found'), item.failures, '', {empty: item.must_find ? null : t('not_stated')}))
  fields.push(field('replaced', t('order_replaced')))
  if (item.check?.more) fields.push(pick('rest', t('order_rest'), [['--keep-open', t('order_rest_open')]], '', {empty: t('order_rest_done')}))
  const finish = open && may('site', item) ? form(['finish', number, '--cause=@cause', '--note=@note', '--found=@found', '--replaced=@replaced', '@rest'], fields, t(item.check?.more ? 'check_save' : 'order_finish'), {go: !!item.check}) : ''
  return card(`${t('order')} ${number}`, `<div class="sub small">${
    open ? T(item.overdue ? 'order_overdue' : 'order_due', {time: when(item.due)}) : T('order_closed', {person: item.closed_by, time: when(item.closed_at)})}</div>
    <h2 class="name">${esc(nm(item.resource))}</h2><p>${esc(item.reason)}</p>${item.team ? `<p class="sub small">${esc(item.team)}</p>` : ''}
    ${item.steps.length ? `<ol class="small">${item.steps.map(step => `<li>${esc(step)}</li>`).join('')}</ol>` : ''}
    ${item.changes.length > 1 ? fold(`changes ${number}`, t('order_changes', {count: item.changes.length - 1}), item.changes.map(one => `<div class="line small"><span class="num sub">${when(one.at)}</span><span class="grow">${esc(one.text)}</span></div>`).join('')) : ''}
    ${item.note ? `<p class="note original">${esc(item.note)}</p>` : ''}${item.finding ? `<p class="small">${T('order_found')}: ${esc(item.finding)}</p>` : ''}
    <div class="row more">${reading(['work-order', number], t('details'))}</div>
    ${finish && (item.check?.waits ? finish : fold(`finish ${number}`, t(item.check ? 'check_enter' : 'order_finish'), finish))}`, {kind: `order ${item.overdue ? 'late' : ''}`, help: 'order', aside: toIncident(item.incident, withIncident)})
}

/** The cause that the ranking and earlier incidents point to, for the person who has to confirm it or sends staff to check it. */
/** second: what the LLM says about it. */
export const suggested = ({number, priority: level, suggestion, escalated}, withIncident, second = '') => suggestion ? card(withIncident ? `${t('incident')} ${number}${colon()}${t('suggested')}` : t('suggested'), `<h2 class="name">${esc(suggestion.text)}</h2><ul class="small">${suggestion.reasons.map(text => `<li>${esc(text)}</li>`).join('')}</ul>${second}
  <p class="note">${suggestion.check ? T('check_going', {name: nm(suggestion.check.resource), time: when(suggestion.check.due), order: suggestion.check.order}) : T('suggested_check')}</p>${
    may('work', {escalated}) && suggestion.cause ? `<div class="row">${doing(['confirm-cause', `${number}`, suggestion.cause], t('suggested_confirm'), 'check', {main: true})}${
      suggestion.check ? '' : doing(['check-cause', `${number}`, suggestion.cause], t('check_send'), 'user', {go: true})}</div>` : ''}`, {kind: 'decision', help: 'suggested', aside: withIncident ? `<span>${priority(level)} <a class="to-inc small" href="#/incident/${number}">${T('open')} ›</a></span>` : ''}) : ''

export const service = (id, state, sub, about = '') => `<button class="svc ${state}" data-r="${esc(id)}" ${about ? `data-tip="${esc(about)}"` : ''}>${cell(state)}<span>${esc(nm(id))}<small>${sub}</small></span></button>`
export {moment}
