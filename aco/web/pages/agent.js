// The agent of ACO, in the side panel of every page: people ask, and an LLM answers from records and documents. And what the LLM says about an incident.
import {S, t, T, esc, ic, nm, may, moment, comma, colon} from './core.js'
import {doing, judging, fold, cardOf, hint, form, field, pick} from './parts.js'

/** The mark beside everything that comes from the LLM. */
export const mark = () => `<span class="ai">${ic('sparkles')}${T('llm')}</span>`

/** What the person looks at, which goes with a question: the incident of the page and the resource shown before in the panel. */
export function context() {
  const {page, id} = S.route || {}, before = S.trail[S.at - (S.sheet?.agent ? 1 : 0)]
  return {incident: ['incident', 'review'].includes(page) && Number(id) || null, resource: before?.open || null, run: S.run}
}

/** A button that asks the LLM and shows its answer in the panel. args: the command, or null for a question. */
export const asking = (args, label, icon = 'sparkles', lite) =>
  `<button class="btn agent ${lite ? 'lite' : ''}" data-agent="${esc(JSON.stringify({args, label}))}">${ic(icon)}${esc(label)}</button>`

/** Tasks and questions that fit what is shown. */
function offers(on) {
  const {incident, resource} = context(), found = [], question = (key, values) => found.push([null, t(key, values)])
  if (resource) question('agent_resource', {name: nm(resource)}), question('agent_depends', {name: nm(resource)})
  if (incident) {
    const open = S.data?.state == 'open'
    if (on && may('work', S.data)) found.push([['explain', `${incident}`], t('llm_explain')],
      [['suggest', `${incident}`], t(open ? 'llm_suggest' : 'llm_runbook')])
    if (on && may('work', S.data) && !open) found.push([['draft-report', `${incident}`, '--view', S.view == 'technical' ? 'technical' : 'business'], t('llm_report')])
    question('agent_prevent')
  }
  if (!resource && !incident) question('agent_now'), question('agent_did')
  return found
}

/** Tasks on the page of the reviews: a runbook from one closed incident, and work from all since a date. */
const tasks = () => (S.data?.reviews?.length ? fold('agent suggest', t('llm_runbook'), form(['suggest', '@incident'], [pick('incident', t('incident'), S.data.reviews.map(item => [item.incident, `${item.incident}${item.cause ? `${colon()}${nm(item.cause)}` : ''}`]))], t('llm_runbook'), {icon: 'sparkles', talk: true})) : '')
  + fold('agent lessons', t('llm_lessons'), form(['lessons', '--since=@since'], [field('since', t('closed_since'), {kind: 'date', required: true})], t('llm_lessons'), {icon: 'sparkles', talk: true}))

/** One question with its answer. The lines are those of the command: statements, and under each the sources. */
function exchange(item, uses) {
  const use = item.number && uses.find(one => one.number == item.number)
  const said = (item.lines || []).filter(([, text]) => !/aco judge \d+ --right/.test(text)).map(([level, text]) =>
    /aco accept-draft \d+/.test(text) ? `<p class="note">${T('llm_draft_waits')} <a href="#/reviews">${T('reviews')}</a></p>` : level ? `<p class="small sub" style="margin-left:${level * 14}px">${esc(text)}</p>` : /[:：]$/.test(text) ? `<h3>${esc(text)}</h3>` : `<p>${esc(text.replace(/^- /, ''))}</p>`).join('')
  const right = use?.judged ? `<p class="small sub">${esc(use.state)}</p>` : item.number && may('work') ? judging(item.number) : ''
  return `<div class="asked">${esc(item.question)}</div><div class="answer">${item.waits ? `<p class="busy"><span class="pulse"></span>${T('agent_waits')}</p>`
    : item.refused ? item.refused.map(text => `<p class="note">${esc(text)}</p>`).join('') : said + right}</div>`
}

/** The panel. found: whether an LLM answers, and earlier answers. */
export function agent(found) {
  const {incident, resource} = context(), on = found.assistant == 'on', waits = S.talk.some(item => item.waits)
  const about = [resource && nm(resource), incident && `${t('incident')} ${incident}`].filter(Boolean)
  const earlier = found.uses.filter(item => !S.talk.some(one => one.number == item.number))
  return `<p class="sub small">${on ? `${mark()} ${T('agent_about', {model: found.model})}` : T(`agent_${found.assistant}`)}${hint('agent')}</p>
    ${earlier.length ? fold('agent earlier', t('answers'), earlier.map(item => `<div class="line"><button class="plain grow" data-sheet="${esc(JSON.stringify(['answers', `${item.number}`]))}" data-title="${esc(item.task)}">${esc(item.task)} ${esc(item.subject)}</button>
      <span class="sub small">${moment(item.at)}${comma()}${esc(item.own ? t('llm_own') : item.person)}${comma()}${esc(item.state)}</span></div>`).join('')) : ''}
    <div class="talk">${S.talk.map(item => exchange(item, found.uses)).join('')}</div>
    ${about.length ? `<p class="small sub">${T('agent_context')}${colon()}${esc(about.join(comma()))}</p>` : ''}
    ${waits ? '' : `<div class="offers">${offers(on).map(([args, label]) => asking(args, label, 'sparkles', true)).join('')}</div>${on && S.route?.page == 'reviews' && may('work') ? tasks() : ''}`}
    <form class="form" data-key="agent" data-talk><label><span>${T('llm_question')}</span><textarea name="question" required placeholder="${T('agent_hint')}"></textarea></label>
    <div class="row"><button class="btn main" ${waits ? 'disabled' : ''}>${ic('message-circle')}${T('llm_ask')}</button>${S.talk.length && !waits ? `<button type="button" class="btn" data-anew>${ic('refresh')}${T('agent_anew')}</button>` : ''}</div></form>`
}

// --- what the LLM says about an incident

const names = use => use.cause ? `${nm(use.cause)}${colon()}${use.kind}` : t('llm_no_cause')
/** How its cause compares with the one that ACO calculated: the one that a person has to confirm now, or else the one of that time. */
const compared = (use, calculated = use.first) => !use.cause ? '' : calculated == null ? t('llm_new') : calculated == use.cause ? t('llm_same') : t('llm_other', {name: nm(calculated)})
const statements = found => found.map(item => `<li>${esc(item.text)}${item.unsupported ? ` <span class="warn">(${T('llm_unsupported')})</span>` : ''}</li>`).join('')
const foot = use => `<div class="sub small">${[use.own ? t('llm_own') : t('llm_by', {person: use.person}), use.model].map(esc).join(comma())}${use.judged ? comma() + esc(use.state) : ''}</div>
  <div class="row more"><button class="btn lite" data-sheet="${esc(JSON.stringify(['answers', `${use.number}`]))}" data-title="${T('llm_sources')}">${ic('file-text')}${T('llm_sources')}</button>${use.judged || !may('work') ? '' : judging(use.number)}</div>`

/** One line about the cause that the LLM names, for the card of a decision. */
export const second = ({llm: use, suggestion}) => use?.answered ? `<p class="second">${mark()} ${esc(names(use))}${use.cause ? `. ${esc(compared(use, suggestion?.cause ?? undefined))}` : ''}</p>` : ''

function explained(use, data) {
  if (!use.answered) return `<p class="note">${T('llm_no_answer')}${colon()}${esc(use.state)}</p>`
  const others = data.state == 'open' && !data.confirmed && use.cause && may('work', data) && use.cause != data.suggestion?.cause
  return `<h2 class="name">${esc(names(use))}</h2>${use.cause ? `<p>${esc(compared(use, data.suggestion?.cause ?? undefined))}</p>` : ''}<ul class="small">${statements(use.supports)}</ul>
    ${use.check ? `<p class="note">${T('llm_check')}${colon()}${esc(use.check)}</p>` : ''}${use.against.length || use.missing.length ? fold(`llm ${use.number}`, t('llm_doubts'), `<ul class="small">${statements(use.against)}${use.missing.map(text => `<li>${T('llm_missing')}${colon()}${esc(text)}</li>`).join('')}</ul>`) : ''}
    ${others ? `<div class="row">${doing(['confirm-cause', `${data.number}`, use.cause], t('suggested_confirm'), 'check')}${data.suggestion && !data.suggestion.check ? doing(['check-cause', `${data.number}`, use.cause], t('check_send'), 'user', {go: true}) : ''}</div>` : ''}${foot(use)}`
}

function advised(use) {
  if (!use.answered) return `<p class="note">${T('llm_no_answer')}${colon()}${esc(use.state)}</p>`
  const what = use.runbook ? use.runbook : use.draft ? t('llm_drafted', {number: use.draft}) : t('llm_no_action')
  return `<h2 class="name">${esc(what)}</h2><ul class="small">${statements(use.reasons)}</ul>${use.refused ? `<p class="note">${T('llm_not_used')}${colon()}${esc(use.refused)}</p>`
    : use.draft ? `<p class="note">${T('llm_draft_waits')} <a href="#/reviews">${T('reviews')}</a></p>` : use.runbook ? `<p class="note">${T(use.exists ? 'llm_exists' : 'llm_requested')}</p>` : ''}${foot(use)}`
}

/** The card on the page of an incident. */
export function says(data) {
  const {explain, suggest} = data.llm, now = S.asking?.incident == data.number, on = data.assistant && may('work', data)
  if (!explain && !suggest && !on) return ''
  const open = data.state == 'open', number = `${data.number}`
  const buttons = on && !now ? `<div class="row">${asking(['explain', number], t(explain ? 'llm_explain_again' : 'llm_explain'))}${
    open ? asking(['suggest', number], t('llm_suggest')) : asking(['draft-report', number, '--view', S.view == 'technical' ? 'technical' : 'business'], t('llm_report'))}</div>` : ''
  return cardOf('llm_says', `${now ? `<p class="busy"><span class="pulse"></span>${T(`asking_${S.asking.task}`, {number})}</p>` : ''}${explain ? explained(explain, data) : ''}${suggest ? `<h3>${T('llm_action')}</h3>${advised(suggest)}` : ''}${
    !explain && !suggest && !now ? `<p class="sub small">${T('llm_not_asked')}</p>` : ''}${buttons}`, {kind: 'llm', aside: mark()})
}

/** What ACO asked the LLM by itself about an incident, as a line of what ACO did. */
export const consulted = item => {
  const parts = [item.explain && (item.explain.answered ? `${t('asked_cause')}${colon()}${names(item.explain)}` : `${t('llm_no_answer')}${colon()}${item.explain.state}`),
    item.suggest?.answered && `${t('asked_action')}${colon()}${item.suggest.runbook || (item.suggest.draft ? t('llm_drafted', {number: item.suggest.draft}) : t('llm_no_action'))}`].filter(Boolean)
  return `<div class="line"><span class="grow">${mark()} ${parts.map(esc).join('<br>')}</span><a href="#/incident/${item.incident}">${T('incident')} ${item.incident}</a></div>`
}
