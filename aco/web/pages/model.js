// The model of the airport as an ontology: its concepts, types, relations and rules on the help page, and the relations around one resource.
import {S, t, T, esc, nf, nm, resource, comma, colon, unit} from './core.js'
import {card, fold} from './parts.js'

const SHOWN = 6  // boxes of one relation before the others fold
const natural = (a, b) => a.localeCompare(b, S.lang, {numeric: true})
const typeName = kind => S.names.types[kind]?.[0] || kind
const LANES = ['IT', 'MEC', 'places', 'services']
const laneOf = ([, domain, service]) => service ? 'services' : domain == 'APT' ? 'places' : domain
const counted = kind => Object.values(S.names.resources).filter(item => item[1] == kind).length
const total = found => found.reduce((sum, count) => sum + count, 0)

// --- the relations around one thing

/** [[thing, relation], ...] as one group for each relation. */
export function grouped(found) {
  const groups = new Map()
  for (const [thing, relation] of found) groups.set(relation, [...groups.get(relation) || [], thing])
  return [...groups].map(([label, things]) => ({label, things}))
}

/** What the arrows of a diagram mean: reads, along which a relation is read, and fails, along which a failure spreads. */
export const legend = (...kinds) => `<p class="legend-arrows small sub">${kinds.map(kind =>
  `<span><svg class="relates" width="34" height="10" aria-hidden="true"><path d="M1,5H25" class="${kind}"/><path d="M33,5l-9,-4v8z" class="${kind}-tip"/></svg>${T(`arrow_${kind}`)}</span>`).join('')}</p>`

/** What relies on the thing in the middle stands above it, and what it relies on below. Every relation is named from the middle, and
 * its arrow leads from there to the others; no arrow here stands for a failure, which often runs the other way (see diagram in
 * draw.js). Relations along which no failure spreads hang on a dashed line. Each part is a list of {label, things}; box: draws a
 * thing; far: {count, content} of what a failure reaches only through others. key: tells the folds of two diagrams apart. */
export function around(key, middle, {needs, used, linked, far}, box) {
  const count = groups => total(groups.map(group => group.things.length))
  const branches = (side, groups) => groups.map((group, at) => `<div class="branch ${at ? '' : 'first'} ${at == groups.length - 1 ? 'last' : ''}"><span class="relation">${esc(group.label)}</span>
    <div class="things">${group.things.slice(0, SHOWN).map(box).join('')}</div>${group.things.length > SHOWN
    ? fold(`around ${key} ${side} ${group.label}`, t('and_more', {count: group.things.length - SHOWN}), `<div class="things">${group.things.slice(SHOWN).map(box).join('')}</div>`) : ''}</div>`).join('')
  if (!needs.length && !used.length && !linked.length) return ''
  return `<div class="around">${far?.count ? `<h3>${T('far', {count: far.count})}</h3><div class="things far">${far.content}</div><div class="joint"></div>` : ''}
    ${used.length ? `<h3>${T('used', {count: count(used)})}</h3><div class="up">${branches('used', used)}</div>` : ''}
    <div class="middle">${middle}</div>
    ${needs.length ? `<div class="down"><h3>${T('needs', {count: count(needs)})}</h3>${branches('needs', needs)}</div>` : ''}
    ${linked.length ? `<h3>${T('linked', {count: count(linked)})}</h3><div class="beside">${branches('linked', linked)}</div>` : ''}</div>`
}

/** What a failure reaches only through others: airport services by name, the others by type. found: [[resource, those between], ...],
 * with those in trouble first; box: draws a resource with a tip; mark: the state of a resource. */
export function farther(key, found, box, mark) {
  const via = Object.fromEntries(found), services = [], kinds = new Map()
  for (const [id] of found) {
    const kind = resource(id)[1]
    if (S.names.types[kind]?.[2]) services.push(id)
    else kinds.set(kind, [...kinds.get(kind) || [], id])
  }
  const one = id => box(id, t('far_through', {names: via[id].map(nm).join(' → ')}))
  const more = services.slice(SHOWN), groups = [...kinds], rest = groups.slice(SHOWN)
  const group = ([kind, ids]) => ids.length == 1 ? one(ids[0]) : fold(`far ${key} ${kind}`, `${typeName(kind)} ×${ids.length}`,
    `<div class="things">${ids.map(one).join('')}</div>`, '', mark(ids[0]))
  return services.slice(0, SHOWN).map(one).join('') + (more.length ? fold(`far ${key} services`, t('far_services', {count: more.length}), `<div class="things">${more.map(one).join('')}</div>`) : '')
    + groups.slice(0, SHOWN).map(group).join('') + (rest.length ? fold(`far ${key} types`, t('and_more', {count: total(rest.map(([, ids]) => ids.length))}),
      `<div class="things">${rest.map(group).join('')}</div>`) : '')
}

/** The attributes of a resource: what its type says about it, with its values. */
export const attributes = found => `<dl class="fields">${found.map(([name, value]) => `<dt>${esc(name)}</dt><dd>${esc(value)}</dd>`).join('')}</dl>`

// --- the concepts, on the topic about the model

/** One resource and one of its relations: above in general, as types, below as they are in this airport. */
function example(model) {
  const found = model.example
  if (!found) return ''
  const {source, target} = found, [name, , affected] = S.names.relations[found.relation], kinds = [source, target].map(id => resource(id)[1])
  const general = kind => `<div class="concept general"><small>${T('concept_type')}</small><b>${esc(typeName(kind))}</b>${
    attributes(model.kinds[kind].fields.map(([field, of, required]) => [field, `${t(`kind_${of}`)}${required ? comma() + t('field_required') : ''}`]))}</div>`
  const single = (id, fields) => `<button class="concept single" data-r="${esc(id)}"><small>${T('concept_resource')}</small><b>${esc(nm(id))}</b>${attributes(fields)}</button>`
  const link = label => `<div class="joins"><small>${esc(label)}</small><span>${esc(name)}</span></div>`
  const is = `<div class="is"><span>${T('is_a')}</span></div>`
  const [cause, reached] = affected == 'source' ? [target, source] : [source, target], act = model.kinds[kinds[0]].runbooks[0]
  const facts = [[t('concept_rule'), affected == 'none' ? t('example_no_rule') : t('example_rule', {cause: nm(cause), reached: nm(reached)})],
    ...act ? [[t('concept_action'), t('example_action', {name: act, type: typeName(kinds[0])})]] : []]
  return card(t('ontology_example'), `<div class="scroll"><div class="example">${general(kinds[0])}${link(t('concept_relation'))}${general(kinds[1])}
    ${is}<div></div>${is}${single(source, found.fields)}${link(t('concept_relation'))}${single(target, found.other)}</div></div>
    <dl class="terms facts">${facts.map(([term, text]) => `<dt>${esc(term)}</dt><dd>${esc(text)}</dd>`).join('')}</dl>`)
}

/** The six concepts, each with how many the airport has, and leading to its topic. */
function concepts(data) {
  const {kinds, links} = data.model, fields = total(Object.values(kinds).map(kind => kind.fields.length))
  const metrics = total(Object.values(S.names.metrics).map(found => Object.keys(found).length))
  const found = [['types', 'model_types', nf(Object.keys(kinds).length)], ['resources', 'model_resources', nf(Object.keys(S.names.resources).length)],
    ['fields', 'model_types', nf(fields + metrics)], ['relations', 'model_relations', nf(total(links.map(link => link[3])))],
    ['rules', 'model_rules', nf(Object.values(RULES).flat().length)], ['actions', 'model_actions', nf(data.runbooks)]]
  return card(t('ontology_concepts'), `<div class="concepts">${found.map(([key, topic, count]) => `<a class="concept" href="#/help/${topic}"><small>${T(`concept_${key}_word`)}</small>
    <span class="head"><b>${T(`concept_${key}`)}</b><b class="num">${count}</b></span><span class="sub">${T(`concept_${key}_about`, {fields, metrics})}</span></a>`).join('')}</div>`)
}

// --- types

/** Every type by domain, and what the model says about the chosen one. */
function types({model}) {
  const kinds = Object.entries(S.names.types).sort(([, a], [, b]) => natural(a[0], b[0]))
  const chosen = model.kinds[S.kind] ? S.kind : model.example ? resource(model.example.source)[1] : kinds[0]?.[0]
  if (!chosen) return ''
  const list = LANES.map(lane => `<div class="lane"><h3>${T(`lane_${lane}`)}</h3><div class="kinds">${kinds.filter(([, item]) => laneOf(item) == lane).map(([kind, item]) =>
    `<button class="plain" data-kind="${esc(kind)}" aria-pressed="${kind == chosen}">${esc(item[0])} <b class="num">${counted(kind)}</b></button>`).join('')}</div></div>`).join('')
  return card(t('ontology_types'), list) + typeCard(chosen, model)
}

function typeCard(kind, model) {
  const about = model.kinds[kind], sides = {needs: [], used: [], linked: []}
  for (const [source, relation, target, count] of model.links) {
    const [name, reverse, affected] = S.names.relations[relation]
    if (source == kind) sides[affected == 'source' ? 'needs' : affected == 'target' ? 'used' : 'linked'].push([[target, count], name])
    if (target == kind) sides[affected == 'target' ? 'needs' : affected == 'source' ? 'used' : 'linked'].push([[source, count], reverse])
  }
  const metrics = Object.values(S.names.metrics[kind] || {}), members = Object.keys(S.names.resources).filter(id => resource(id)[1] == kind).sort((a, b) => natural(nm(a), nm(b)))
  const part = (key, content) => content ? `<h3>${T(key)}</h3>${content}` : ''
  const fields = attributes(about.fields.map(([name, of, required, choices]) => [name,
    `${choices.length ? choices.join(' / ') : t(`kind_${of}`)}${required ? comma() + t('field_required') : ''}`]))
  const rules = [about.safety && t('type_safety'), about.place && t('type_place'), ...about.ranges.map(([low, high]) => t('type_range', {low, high}))].filter(Boolean)
  const list = found => found.length ? `<ul>${found.map(text => `<li>${esc(text)}</li>`).join('')}</ul>` : ''
  const things = found => `<div class="things">${found.map(id => `<button class="thing" data-r="${esc(id)}">${esc(nm(id))}</button>`).join('')}</div>`
  const drawn = around(`type ${kind}`, `<b>${esc(typeName(kind))}</b>`, Object.fromEntries(Object.entries(sides).map(([side, found]) => [side, grouped(found)])),
    ([other, count]) => `<button class="thing" data-kind="${esc(other)}">${esc(typeName(other))} <b class="num">×${nf(count)}</b></button>`)
  return card(typeName(kind), `<div class="halves"><div>${part('type_fields', about.fields.length ? fields : `<p class="sub">${T('type_no_fields')}</p>`)}${
    part('type_metrics', metrics.length ? attributes(metrics.map(([name, measure]) => [name, unit(measure).trim() || t('kind_number')])) : '')}${part('type_rules', list(rules))}${part('type_actions', list(about.runbooks))}</div>
    <div>${drawn || `<p class="sub">${T('type_no_relations')}</p>`}</div></div>
    <h3>${T('type_members', {count: members.length})}</h3>${things(members.slice(0, 12))}${members.length > 12
      ? fold(`members ${kind}`, t('and_more', {count: members.length - 12}), things(members.slice(12))) : ''}`, {kind: 'type'})
}

// --- relations

/** A and B with the name of the relation, and in red which way a failure runs. */
function drawing(name, affected) {
  const end = (x, letter) => `<rect x="${x}" y="13" width="30" height="30" rx="6" class="end"/><text x="${x + 15}" y="32" class="strong">${letter}</text>`
  const red = affected == 'none' ? '' : affected == 'target' ? '<path d="M36,36H198" class="fails"/><path d="M206,36l-9,-4v8z" class="fails-tip"/>' : '<path d="M44,36H206" class="fails"/><path d="M36,36l9,-4v8z" class="fails-tip"/>'
  return `<svg class="relates" viewBox="0 0 244 48" width="244" height="48" aria-hidden="true">${end(2, 'A')}${end(210, 'B')}<text x="121" y="15">${esc(name)}</text>
    <path d="M36,22H198" class="reads"/><path d="M206,22l-9,-4v8z" class="reads-tip"/>${red}</svg>`
}

function relations({model}) {
  const between = name => {
    const found = model.links.filter(link => link[1] == name).sort((a, b) => b[3] - a[3])
    const pair = ([source, , target, count]) => `<li>${esc(typeName(source))} → ${esc(typeName(target))} <b class="num">×${nf(count)}</b></li>`
    return `<b class="num">${nf(total(found.map(link => link[3])))}</b>${found.length ? `<ul class="pairs">${found.slice(0, 3).map(pair).join('')}</ul>` : ''}${found.length > 3
      ? fold(`between ${name}`, t('and_more', {count: found.length - 3}), `<ul class="pairs">${found.slice(3).map(pair).join('')}</ul>`) : ''}`
  }
  const heads = ['ontology_name', 'ontology_reverse', 'ontology_spreads', 'ontology_between']
  return card(t('ontology_loaded'), `${legend('reads', 'fails')}<div class="scroll"><table class="top"><thead><tr>${heads.map(head => `<th>${T(head)}</th>`).join('')}</tr></thead><tbody>${
    Object.entries(S.names.relations).map(([key, [name, reverse, affected]]) => `<tr><td>${drawing(name, affected)}<span class="unseen">A ${esc(name)} B</span></td><td>${esc(reverse)}</td>
      <td>${T(`spreads_${affected}`)}</td><td>${between(key)}</td></tr>`).join('')}</tbody></table></div>`)
}

// --- rules

/** What must hold, what follows from the model, and what limits the actions. */
const RULES = {
  checked: ['type', 'needed', 'fields', 'range', 'critical', 'place', 'ends'],
  concluded: ['spread', 'location', 'service', 'certain'],
  acting: ['advice', 'approval', 'cause', 'alarm'],
}

/** The rules of a group, each with what it means in the loaded airport where that is known. */
const ruleList = (group, facts = {}) => `<p class="sub">${T(`rules_${group}_about`)}</p><ul class="rules">${RULES[group].map(key =>
  `<li>${T(`rule_${key}`)}${facts[key] ? `<br><span class="small sub">${T('ontology_here')}${colon()}${esc(facts[key])}</span>` : ''}</li>`).join('')}</ul>`

function rules({model}) {
  const kinds = Object.entries(model.kinds), fields = kinds.flatMap(([, kind]) => kind.fields), names = test => kinds.filter(([, kind]) => test(kind)).map(([kind]) => typeName(kind)).sort(natural).join(comma())
  const relationNames = Object.values(S.names.relations).filter(([, , affected]) => affected != 'none').map(([name]) => name).join(comma())
  // what the rule means in the loaded airport, for those that depend on it
  const facts = {
    type: t('fact_types', {count: kinds.length}), fields: t('fact_fields', {count: fields.filter(field => field[2]).length, all: fields.length}),
    range: kinds.flatMap(([, kind]) => kind.ranges).map(([low, high]) => `${low} < ${high}`).join(comma()),
    critical: names(kind => kind.safety), place: names(kind => kind.place), ends: t('fact_links', {count: nf(total(model.links.map(link => link[3])))}),
    spread: relationNames, certain: t('fact_limit', {value: nf(model.confidence_limit)}), advice: t('fact_safety', {count: model.safety_critical}),
  }
  return Object.keys(RULES).map(group => card(t(`rules_${group}`), ruleList(group, facts))).join('')
}

/** What a topic about the model shows of the loaded airport, as cards. */
export const MODEL = {ontology: data => example(data.model) + concepts(data), model_types: types, model_relations: relations, model_rules: rules}
