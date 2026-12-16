// Parts that several pages share: buttons and forms that run a command, texts of commands, actions and work orders.
import {S, t, T, esc, ic, nm, nf, cell, may, when, moment, comma, colon} from './core.js'

const json = value => esc(JSON.stringify(value))

/** A button that runs a command. With `sheet` the answer is a long text and goes into the side panel. */
export const doing = (args, label, icon, {main, sheet} = {}) =>
  `<button class="btn ${main ? 'main' : ''}" data-do="${json(args)}" ${sheet ? `data-answer="${esc(sheet)}"` : ''}>${icon ? ic(icon) : ''}${esc(label)}</button>`

/** A button that opens the text of a reading command in the side panel. */
export const reading = (args, label, icon = 'file-text') => `<button class="btn lite" data-sheet="${json(args)}" data-title="${esc(label)}">${ic(icon)}${esc(label)}</button>`
export const exporting = args => `<button class="btn" data-export="${json(args)}">${ic('download')}${T('export')}</button>`

/** "@name" in args stands for a field; an argument whose field is empty is left out. */
export function form(args, fields, label, {icon = 'check', main, sheet, run} = {}) {
  const key = args.join(' ')
  return `<form class="form" data-key="${esc(key)}" data-args="${json(args)}" ${run ? 'data-run' : ''} ${sheet ? `data-answer="${esc(sheet)}"` : ''}>${fields.join('')}
    <div class="row"><button class="btn ${main ? 'main' : ''}">${ic(icon)}${esc(label)}</button></div></form>`
}
export const field = (name, label, {kind = 'text', required, value, hint, min, max} = {}) => `<label><span>${esc(label)}</span><input name="${name}" type="${kind}" ${
  required ? 'required' : ''} ${value == null ? '' : `value="${esc(value)}"`} ${hint ? `placeholder="${esc(hint)}"` : ''} ${min == null ? '' : `min="${esc(min)}"`} ${max == null ? '' : `max="${esc(max)}"`}></label>`
export const area = (name, label, {required, hint} = {}) =>
  `<label><span>${esc(label)}</span><textarea name="${name}" ${required ? 'required' : ''} ${hint ? `placeholder="${esc(hint)}"` : ''}></textarea></label>`
const options = (choices, value) => choices.map(([key, text]) => `<option value="${esc(key)}" ${String(key) === String(value) ? 'selected' : ''}>${esc(text)}</option>`).join('')
/** groups: choices are pairs of a heading and its choices. */
export const pick = (name, label, choices, value, {empty, groups} = {}) => `<label><span>${esc(label)}</span><select name="${name}">${empty ? `<option value="">${esc(empty)}</option>` : ''}${
  groups ? choices.map(([heading, inside]) => `<optgroup label="${esc(heading)}">${options(inside, value)}</optgroup>`).join('') : options(choices, value)}</select></label>`
export const tick = (name, label, value, checked) => `<label class="tick"><input type="checkbox" name="${name}" value="${esc(value)}" ${checked ? 'checked' : ''}><span>${esc(label)}</span></label>`

/** Something that opens, and stays open when the page is drawn again. */
export const fold = (key, label, content) => `<details data-fold="${esc(key)}" ${S.opened.has(key) ? 'open' : ''}><summary>${esc(label)}</summary>${content}</details>`

export const card = (title, content, {aside = '', kind = ''} = {}) =>
  `<section class="card ${kind}">${title ? `<div class="head"><h2>${esc(title)}</h2>${aside}</div>` : ''}${content}</section>`
export const none = key => `<p class="sub">${T(key)}</p>`

/** A whole page with nothing to show yet: a heading, a sentence, actions or a command. Short, so it is centered. */
export const blank = ({title, text, actions, code}) => `<div class="blank"><h1>${esc(title)}</h1>${text ? `<p class="sub">${esc(text)}</p>` : ''}${
  actions ? `<div class="row">${actions}</div>` : ''}${code ? `<code>${esc(code)}</code>` : ''}</div>`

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
    return heading ? `<h3>${esc(text.replace(/[:：]$/, ''))}</h3>` : `<p style="margin-left:${Math.max(0, level - 1) * 16}px">${esc(text)}</p>`
  }).join('')}</div>`
}

/** The text of a reading command as a part of the page. It is fetched after the page was drawn. */
export function embed(args, options) {
  const key = JSON.stringify(args), found = S.lines[key] ||= {args, stale: true}
  found.used = true
  if (found.refused) return found.refused.map(text => `<p class="note">${esc(text)}</p>`).join('')
  return found.lines ? lines(found.lines, options) : `<p class="sub">${T('loading')}</p>`
}

export const priority = (name, big) => name ? `<span class="p ${esc(name)} ${big ? 'big' : ''}">${esc(name)}</span>` : ''

/** business: what the incident means for the airport instead of its cause. */
export function incidentLine(item, business = false) {
  if (business && item.services) {
    const named = item.services.length ? item.services.slice(0, 2).map(one => `${nm(one.service)}${colon()}${t(one.state)}`).join(comma()) + (item.services.length > 2 ? ` +${item.services.length - 2}` : '') : t('no_service_affected')
    const now = item.state == 'open' && item.services.some(one => one.state == 'failing')  // as on the page of the incident
    const facts = [`${t('incident')} ${item.number}`, item.flights ? t(now ? 'flights_affected' : 'flights_depended', {flights: nf(item.flights), passengers: nf(item.passengers)}) : '', item.taken_by ? t('in_charge', {person: item.taken_by}) : t('nobody')].filter(Boolean)
    return `<a class="inc" href="#/incident/${item.number}"><span>${priority(item.priority)}</span><span><b>${esc(named)}</b><br><span class="sub">${facts.map(esc).join(t('stop'))}</span></span></a>`
  }
  const facts = [t('opened', {time: when(item.opened)}), t('alerts', {count: item.alerts}), item.state == 'open' ? item.taken_by ? t('in_charge', {person: item.taken_by}) : t('nobody') : t(`incident_${item.state}`, {number: item.merged_into})]
  return `<a class="inc" href="#/incident/${item.number}"><span>${priority(item.priority)}</span><span><b>${item.cause ? `${esc(nm(item.cause))}: ${esc(item.kind)}` : T('cause_unknown')}</b><br>
    <span class="sub">${[`${t('incident')} ${item.number}`, ...facts].map(esc).join(t('stop'))}</span></span></a>`
}

/** What ACO proposes, with everything that a decision needs. */
export function action(item, withIncident) {
  const facts = [[item.steps.length > 1 ? t('steps') : t('step'), item.steps]]
  if (item.risk && item.state != 'advised') facts.push([t('risk'), [t(`risk_${item.risk.level}`)]])
  if (item.rehearsal) facts.push([t('rehearsal'), [item.rehearsal.outside ? t('rehearsal_bad', {readings: item.rehearsal.readings, count: item.rehearsal.outside}) : t('rehearsal_good', {readings: item.rehearsal.readings})]])
  if (item.undo.length) facts.push([t('undo'), item.undo])
  if (item.risk?.interrupts.length) facts.push([t('interrupts'), item.risk.interrupts.map(nm)])
  if (item.approvals.length) facts.push([t('approved_by'), [item.approvals.map(one => one.person || one).join(comma())]])
  const decide = item.waits && may('decide')
  return `<section class="card ${item.waits ? 'decision' : ''}"><div class="sub small">${withIncident && item.incident ? `<a href="#/incident/${item.incident}">${T('incident')} ${item.incident}</a>${comma()}` : ''}${T('action')} ${item.number}${comma()}${esc(item.state_name)}</div>
    <h2 class="name">${esc(item.name)}</h2><dl>${facts.map(([name, found]) => `<dt>${esc(name)}</dt><dd>${found.map(esc).join('<br>')}</dd>`).join('')}</dl>
    ${item.state == 'advised' ? `<p class="note">${T('only_advice')}</p>` : ''}${item.waits && !decide ? `<p class="note">${T('admins_decide')}</p>` : decide && item.against ? `<p class="note">${esc(item.against)}</p>` : ''}
    ${decide ? `<div class="row">${item.against ? '' : doing(['approve', `${item.number}`], t('approve'), 'check', {main: true})}</div>${
      fold(`reject ${item.number}`, t('reject'), form(['reject', `${item.number}`, '--reason=@reason'], [area('reason', t('reason'), {required: true})], t('reject'), {icon: 'x'}))}` : ''}
    ${may('decide') ? item.blocked.map(id => `<p class="note">${T('blocked', {name: nm(id)})}</p>${fold(`clear ${id}`, t('clear'), form(['clear', id, '--note=@note'], [area('note', t('clear_note'), {required: true})], t('clear')))}`).join('') : ''}
    <div class="row more">${reading(['action', `${item.number}`], t('details'))}</div></section>`
}

export function order(item, withIncident) {
  const open = item.state == 'open', number = `${item.number}`
  const fields = [area('note', t('order_note'), {required: true})]
  if (item.failures.length) fields.push(pick('found', t('order_found'), item.failures, '', {empty: item.must_find ? null : t('not_stated')}))
  fields.push(field('replaced', t('order_replaced')))
  return `<section class="card ${item.overdue ? 'late' : ''}"><div class="sub small">${withIncident && item.incident ? `<a href="#/incident/${item.incident}">${T('incident')} ${item.incident}</a>${comma()}` : ''}${T('order')} ${number}${comma()}${
    open ? T(item.overdue ? 'order_overdue' : 'order_due', {time: when(item.due)}) : T('order_closed', {person: item.closed_by, time: when(item.closed_at)})}</div>
    <h2 class="name">${esc(nm(item.resource))}</h2><p>${esc(item.reason)}</p>${item.team ? `<p class="sub small">${esc(item.team)}</p>` : ''}
    ${item.steps.length ? `<ol class="small">${item.steps.map(step => `<li>${esc(step)}</li>`).join('')}</ol>` : ''}
    ${item.note ? `<p class="note original">${esc(item.note)}</p>` : ''}${item.finding ? `<p class="small">${T('order_found')}: ${esc(item.finding)}</p>` : ''}
    ${open && may('work') ? fold(`finish ${number}`, t('order_finish'), form(['finish', number, '--note=@note', '--found=@found', '--replaced=@replaced'], fields, t('order_finish'))) : ''}</section>`
}

export const service = (id, state, sub, about = '') => `<button class="svc ${state}" data-r="${esc(id)}" ${about ? `data-tip="${esc(about)}"` : ''}>${cell(state)}<span>${esc(nm(id))}<small>${sub}</small></span></button>`
export {moment}
