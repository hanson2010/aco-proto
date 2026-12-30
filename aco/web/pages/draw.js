// Everything that is drawn: meters, flights, the failure path and charts. Plans are in plan.js.
import {S, t, T, esc, nf, nm, type, resource, metric, unit, clock, moment, seconds, comma, colon, tipped} from './core.js'

/** value and high: shares of the limit. */
/** The share of a limit from which a value, now or expected, is near the limit. */
export const NEAR = 0.9

/** Whether a value against a limit is near it, now or as expected. */
export const near = item => Math.max(item.value || 0, item.highest || 0) / item.limit >= NEAR

export function meter(id, text, value, high, more = '') {
  const widest = 1.25, at = share => `${Math.min(share / widest, 1) * 100}%`
  const state = value >= 1 ? 'bad' : Math.max(value || 0, high || 0) >= NEAR ? 'warn' : ''
  return `<div class="meter"><button class="plain" data-r="${esc(id)}">${esc(nm(id))}</button>${tipped(text, t('limits_tip'), 'num')}
    <div class="track" data-tip="${esc(t('limits_tip'))}"><i class="${state}" style="width:${at(value || 0)}"></i><u class="lim" style="left:${at(1)}"></u>${
    high == null ? '' : `<u style="left:${at(high)}"></u>`}</div>${more}</div>`
}

export function limits(found, withMeasures, empty = 'limits_none') {
  if (!found.length) return `<p class="sub">${T(empty)}</p>`
  return `<div class="small sub">${T('limits_marks')}</div>` + found.map(item => {
    const text = item.value == null ? T('unknown') : T('of_limit', {value: nf(item.value)})
    const facts = withMeasures ? [
      item.highest == null ? '' : T('expected_high', {value: `${nf(item.highest)}%`})].filter(Boolean) : []
    const more = withMeasures ? `${facts.length ? `<div class="small sub wide">${facts.join('<br>')}</div>` : ''}${
      item.measures.length ? `<ul class="small wide">${item.measures.map(text => `<li>${esc(text)}</li>`).join('')}</ul>` : ''}` : ''
    return meter(item.resource, text, item.value / item.limit, item.highest == null ? null : item.highest / item.limit, more)
  }).join('')
}

/** The gate chart: one row for each gate, by pier, and a bar for each aircraft from its arrival to its departure.
 * Gates stand in a column on the left; the time scrolls beside them at one scale, so that a longer period only scrolls further.
 * A bar is filled while a flight works at the gate (deboarding, boarding) and empty while the aircraft only stands there. */
export const PER_MINUTE = 8  // pixels
const HATCHES = ['alarm', 'maintenance'].map(kind => `<defs><pattern id="hatch-${kind}" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="8" height="8" class="hatch-ground ${kind}"/><path d="M0 0V8" class="hatch-line ${kind}"/></pattern></defs>`).join('')
const late = flight => flight ? Math.round((seconds(flight.expected) - seconds(flight.planned)) / 60) : 0

/** What a turn at a gate is: the gate, the flight that arrived and the one that departs, with times, delays and effects. */
function turnTip(turn) {
  const part = (flight, kind) => flight ? `${t(kind, {number: flight.number, time: clock(seconds(flight.expected))})}${late(flight) > 0 ? ` (${t('late', {count: late(flight)})})` : ''}${
    flight.effect ? `, ${t(`flight_${flight.effect}`)}` : ''}` : ''
  return [nm(turn.gate), part(turn.arrival, 'turn_arrival'), part(turn.departure, 'turn_departure')].filter(Boolean).join(' · ')
}

/** gate -> the tip of the aircraft that stands there at the time of the run, for the aircraft on the plans. */
export function aircraftTips(data) {
  const now = data.run?.at, found = {}
  for (const turn of data.turns || []) if (seconds(turn.since) <= now && now < seconds(turn.until)) found[turn.gate] = turnTip(turn)
  return found
}

export function flights(data) {
  if (!data.chart) return `<p class="sub">${T('flights_none')}</p>`
  const since = seconds(data.chart.since), until = seconds(data.chart.until), high = 28, head = 26, left = 150
  const width = Math.round((until - since) / 60 * PER_MINUTE), x = at => (Math.min(Math.max(at, since), until) - since) / 60 * PER_MINUTE
  // piers and their gates in the order in which they stand on the plans: top to bottom, then left to right
  const drawn_at = id => {
    for (const plan of S.names.plans) {
      const box = plan.shapes.find(shape => shape.r == id)?.box
      if (box) return [box[1], box[0]]
    }
    return [Infinity, Infinity]
  }
  const differ = (one, other) => one === other ? 0 : one - other  // also for two places that no plan shows
  const before = (a, b) => { const [one, other] = [drawn_at(a), drawn_at(b)]; return differ(one[0], other[0]) || differ(one[1], other[1]) }
  const pierOf = id => S.names.resources[id][3] || ''
  const gates = Object.keys(S.names.resources).filter(id => resource(id)[1] == 'gate')
    .sort((a, b) => before(pierOf(a), pierOf(b)) || pierOf(a).localeCompare(pierOf(b)) || before(a, b) || a.localeCompare(b, 'en', {numeric: true}))
  const bottom = head + gates.length * high
  const number = flight => flight.number.replace(/^\D+/, '')
  let names = '', body = ''
  // the closed hours, then the time: a line every 15 minutes, its time every 30, and the date where a day begins
  for (const [a, b] of data.chart.closed || []) body += `<rect x="${x(seconds(a))}" y="${head}" width="${x(seconds(b)) - x(seconds(a))}" height="${bottom - head}" class="closed"/>`
  let day = null
  for (let at = Math.ceil(since / 900) * 900; at <= until; at += 900) {
    const date = moment(at).slice(5, 10), whole = (at + S.names.offset) % 1800 == 0
    body += `<line x1="${x(at)}" x2="${x(at)}" y1="${head - 6}" y2="${bottom}" class="${(at + S.names.offset) % 3600 ? 'quarter' : 'hour'}"/>`
    if (whole) body += `<text x="${x(at) + 4}" y="12">${date != day ? `<tspan class="strong">${date}</tspan> ` : ''}${clock(at)}</text>`
    if (whole) day = date
  }
  // What changes what a gate can do, from its start to its end. It is drawn over the aircraft, which show through it; pointing
  // at a bar names the events at its gate in its time, and pointing at an empty part of a row the event there.
  const events = (data.chart.events || []).map(event => ({...event, a: seconds(event.since), b: seconds(event.until),
    about: `${event.kind == 'incident' ? `${t('incident')} ${event.number}${event.priority ? `, ${event.priority}` : ''}` : event.kind == 'alarm' ? t('chart_key_alarm')
      : `${t('chart_key_maintenance')}${event.note ? `${colon()}${event.note}` : ''}`}, ${clock(seconds(event.since))}–${clock(seconds(event.until))}`}))
  const at_gate = gate => events.filter(event => event.gates.includes(gate))
  gates.forEach((gate, row) => {
    const y = head + row * high, pier = pierOf(gate), first = row == 0 || pierOf(gates[row - 1]) != pier
    if (first && row) {
      names += `<line x1="0" x2="${left}" y1="${y}" y2="${y}" class="pier"/>`
      body += `<line x1="0" x2="${width}" y1="${y}" y2="${y}" class="pier"/>`
    }
    names += `${first ? `<text x="0" y="${y + 18}" class="strong">${esc(nm(pier))}</text>` : ''}<text x="${left - 10}" y="${y + 18}" text-anchor="end">${esc(nm(gate))}</text>`
    const here = at_gate(gate), band = event => `x="${x(event.a)}" y="${y + 1}" width="${Math.max(x(event.b) - x(event.a), 2)}" height="${high - 2}"`
    body += here.map(event => `<rect ${band(event)} class="event-hit" data-tip="${esc(`${nm(gate)} · ${event.about}`)}"/>`).join('')
    for (const turn of data.turns.filter(item => item.gate == gate)) {
      const {arrival, departure} = turn, begin = seconds(turn.since), end = seconds(turn.until)
      const affected = [arrival, departure].some(flight => flight?.effect == 'affected'), delayed = late(arrival) > 0 || late(departure) > 0
      const from = x(begin), to = x(end), wide = Math.max(to - from, 3), top = y + 4, tall = high - 8, cut = begin < since || end > until
      const during = here.filter(event => event.a < end && event.b > begin).map(event => event.about)
      const tip = [turnTip(turn), ...during].join(' · ')
      // each work window names its flight: number, time and delay
      const windows = [[arrival, 'in'], [departure, 'out']].filter(([flight]) => flight?.works).map(([flight, side]) => {
        const [a, b] = flight.works.map(seconds)
        if (b <= since || a >= until) return ''
        const left_x = x(a), right_x = x(b), room = right_x - left_x
        const text = `${side == 'in' ? '↘' : ''}${number(flight)} ${clock(seconds(flight.expected))}${late(flight) > 0 ? ` +${late(flight)}` : ''}${side == 'out' ? '↗' : ''}`
        const fits = text.length * 6.6 + 10 <= room
        return `<rect x="${left_x}" y="${top}" width="${Math.max(room, 1)}" height="${tall}" class="${late(flight) > 0 ? 'works late' : 'works'}"/>${fits
          ? `<text x="${side == 'in' ? left_x + 5 : right_x - 5}" y="${y + 18}" ${side == 'out' ? 'text-anchor="end"' : ''} class="sign">${esc(text)}</text>` : ''}`
      })
      body += `<g data-tip="${esc(tip)}"><rect x="${from}" y="${top}" width="${wide}" height="${tall}" rx="${cut ? 0 : 4}" class="stands"/>${windows.join('')}<rect x="${from}" y="${top}" width="${wide}" height="${tall}" rx="${
        cut ? 0 : 4}" class="outline${affected ? ' affected' : delayed ? ' late' : ''}"/></g>`
    }
    body += here.map(event => `<rect ${band(event)} class="event ${event.kind}"/>`).join('')
  })
  const now = x(data.run.at), present = data.run.at >= since && data.run.at <= until
  if (present) body += `<line x1="${now}" x2="${now}" y1="${head - 8}" y2="${bottom + 4}" class="now"/><text x="${now}" y="${bottom + 17}" text-anchor="middle" class="now">${T('now')}</text>`
  // below the gates, on the same time: the passengers who depart and arrive in each quarter hour
  // a figure on each part that is tall enough for it, and the total over each bar
  const slots = data.chart.traffic || [], top = bottom + 30, tall = 150, end = top + tall
  const total = slot => slot.departures + slot.arrivals, most = Math.max(1, ...slots.map(total))
  if (slots.length) {
    names += `<text x="0" y="${top + 18}" class="strong">${T('chart_passengers')}</text>`
    body += `<line x1="0" x2="${width}" y1="${end}" y2="${end}" class="hour"/>`
    for (const slot of slots) {
      const a = seconds(slot.at), left_x = x(a) + 1, wide = Math.max(x(a + 900) - x(a) - 2, 1), mid = left_x + wide / 2
      const up = slot.departures / most * (tall - 18), down = slot.arrivals / most * (tall - 18)
      const inside = (count, high, bottom_y) => count && high >= 15 ? `<text x="${mid}" y="${bottom_y - high / 2 + 4}" text-anchor="middle" class="inside">${nf(count)}</text>` : ''
      const tip = t('chart_passengers_tip', {from: clock(a), until: clock(a + 900), departing: nf(slot.departures), arriving: nf(slot.arrivals)})
      body += `<g data-tip="${esc(tip)}"><rect x="${left_x}" y="${top}" width="${wide}" height="${tall}" class="event-hit"/><rect x="${left_x}" y="${end - up}" width="${wide}" height="${up}" class="departing"/><rect x="${left_x}" y="${end - up - down}" width="${wide}" height="${down}" class="arriving"/>${
        inside(slot.departures, up, end)}${inside(slot.arrivals, down, end - up)}${total(slot) ? `<text x="${mid}" y="${end - up - down - 5}" text-anchor="middle" class="strong">${nf(total(slot))}</text>` : ''}</g>`
    }
    if (present) body += `<line x1="${now}" x2="${now}" y1="${top}" y2="${end}" class="now"/>`
  }
  const height = slots.length ? end + 6 : bottom + 20
  const spans = [[360, 'chart_span_6'], [1440, 'chart_span_24'], [4320, 'chart_span_72']]
  const move = (value, key) => `<button class="btn lite" data-chart="${value}" ${value == 'now' && !data.chart.from ? 'disabled' : ''}>${T(key)}</button>`
  const controls = `<div class="row chart-moves">${move(-86400, 'chart_back_day')}${move('now', 'chart_now')}${move(86400, 'chart_on_day')}<select data-span aria-label="${T('chart_span')}">${
    spans.map(([value, key]) => `<option value="${value}" ${value == data.chart.span ? 'selected' : ''}>${T(key)}</option>`).join('')}</select>
    <span class="sub small">${esc(`${moment(data.chart.since)} – ${moment(data.chart.until)}`)}</span></div>`
  const key = (cls, label) => `<span><svg width="26" height="12">${cls.startsWith('event') ? HATCHES : ''}<rect x="1" y="1" width="24" height="10" rx="2" class="${cls}"/></svg>${T(label)}</span>`
  const legend = `<div class="chart-key small sub">${key('works', 'chart_key_works')}${key('stands outline', 'chart_key_stands')}${key('works late', 'chart_key_late')}${
    key('stands outline affected', 'chart_key_affected')}${slots.length ? key('departing', 'chart_key_departing') + key('arriving', 'chart_key_arriving') : ''}${data.chart.closed?.length ? key('closed', 'chart_key_closed') : ''}${
    ['incident', 'alarm', 'maintenance'].filter(kind => (data.chart.events || []).some(event => event.kind == kind)).map(kind => key(`event ${kind}`, `chart_key_${kind}`)).join('')}</div>`
  return controls + `<div class="gantt"><svg class="draw names" width="${left}" height="${height}" viewBox="0 0 ${left} ${height}">${names}</svg>
    <div class="gantt-body" data-now="${present ? Math.round(now) : ''}"><svg class="draw" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">${HATCHES}${body}</svg></div></div>` + legend
}

/** The label under the name of a box. */
/** The state of an airport service in an incident, with the minutes that it did not work. */
export const serviceState = ({state, minutes}, open) => t(open ? state : `was_${state}`) + (minutes ? `${comma()}${t('minutes', {count: nf(minutes)})}` : '')

function about(box, number, data) {
  if (number == 0) return t('cause')
  const service = data.services.find(item => item.service == box.resources[0])
  if (service) return serviceState(service, data.state == 'open')
  if (box.state) return t(box.state)
  const other = data.others[box.resources[0]]
  return other ? t('other_incident', {number: other}) : t(data.states[box.resources[0]] || 'unknown')
}

export const nameOf = box => {
  const [first] = box.resources
  return box.resources.length == 1 ? nm(first) : `${type(first)[0]} ×${box.resources.length}`
}

/** Boxes in columns. An edge that passes a column goes through a gap between its boxes. */
export function diagram(data) {
  const {boxes, edges} = data.diagram, columns = []
  for (const [number, box] of boxes.entries()) (columns[box.column] ||= [])[box.row] = number
  const wide = columns.length > 4 ? 134 : 178, total = 1010, most = Math.max(...columns.map(column => column.length))
  const high = Math.max(170, most * 70), step = columns.length > 1 ? Math.min((total - wide) / (columns.length - 1), 420) : 0
  const spread = column => Math.min(high / column.length, 96)
  const place = [], gaps = columns.map(column => {
    const distance = spread(column), top = high / 2 - (column.length - 1) / 2 * distance
    column.forEach((number, row) => { place[number] = [boxes[number].column * step, top + row * distance] })
    return Array.from({length: column.length + 1}, (_, row) => top + (row - 0.5) * distance - (row == 0 ? -10 : row == column.length ? 10 : 0))
  })
  const hot = number => ['abnormal', 'failing'].includes(boxes[number].state)
  const lines = edges.map(([from, to]) => {
    const [x1, y1] = [place[from][0] + wide, place[from][1]], [x2, y2] = [place[to][0] - 7, place[to][1]]
    const [a, b] = [boxes[from].column, boxes[to].column]
    let path = `M${x1},${y1}`, [x, y] = [x1, y1]
    const on = (nextX, nextY) => { const half = (nextX - x) / 2; path += ` C${x + half},${y} ${nextX - half},${nextY} ${nextX},${nextY}`; [x, y] = [nextX, nextY] }
    for (let column = a + 1; column < b; column++) {
      const straight = y1 + (y2 - y1) * (column - a) / (b - a)
      const gap = gaps[column].reduce((best, one) => Math.abs(one - straight) < Math.abs(best - straight) ? one : best)
      on(column * step - 4, gap)
      path += ` L${x = column * step + wide + 4},${gap}`
    }
    on(x2, y2)
    const strong = hot(from) && hot(to)
    return `<path class="edge ${strong ? 'hot' : ''}" marker-end="url(#${strong ? 'hot' : 'calm'})" d="${path}"/>`
  })
  const nodes = boxes.map((box, number) => {
    const [x, y] = place[number], label = about(box, number, data), many = box.resources.length > 1
    return `<g class="node ${hot(number) ? 'abnormal' : 'reached'} ${number ? '' : 'cause'}" ${many ? `data-box="${number}"` : `data-r="${esc(box.resources[0])}"`}
      data-tip="${esc(many ? box.resources.map(nm).join(', ') : `${nm(box.resources[0])}: ${label}`)}" tabindex="0" role="button" aria-label="${esc(nameOf(box))}: ${esc(label)}">
      ${many ? `<rect x="${x + 4}" y="${y - 23}" width="${wide}" height="54" rx="6"/>` : ''}<rect x="${x}" y="${y - 27}" width="${wide}" height="54" rx="6"/>
      <foreignObject x="${x}" y="${y - 27}" width="${wide}" height="54"><div xmlns="http://www.w3.org/1999/xhtml"><span>${esc(nameOf(box))}</span><small>${esc(label)}</small></div></foreignObject></g>`
  })
  const tip = (id, colour) => `<marker id="${id}" viewBox="0 0 8 8" refX="5" refY="4" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto"><path d="M0,0L8,4L0,8z" fill="var(${colour})"/></marker>`
  return `<div class="scroll"><svg class="draw" viewBox="-2 0 ${total + 8} ${high + 4}"><defs>${tip('calm', '--bad')}${tip('hot', '--bad')}</defs>${lines.join('')}${nodes.join('')}</svg></div>`
}

// --- charts

/** Seconds between two readings, as words. */
const every = seconds => seconds % 60 ? t('every_s', {count: seconds}) : t('every_min', {count: seconds / 60})

/** What a chart shows, from the definition of its metric: for its tip. */
function chartTip(item) {
  const [name, measure, interval, abnormal, wear, calculated] = metric(item.resource, item.metric), [at, last] = item.points.at(-1)
  const amount = value => nf(value) + unit(measure)
  return [t('chart_tip', {value: amount(last), time: clock(at, true), every: every(interval)}), calculated ? t('chart_tip_calculated') : '',
    t(`chart_tip_${abnormal}`), item.limit == null ? '' : t(`chart_limit_${abnormal}`, {value: amount(item.limit)}),
    item.low != null || item.high != null && item.high !== item.limit ? t('chart_tip_usual') : '', item.change ? t('chart_tip_change') : '',
    wear ? t('chart_tip_wear') : '', t('chart_tip_point')].filter(Boolean).join(' ')
}

export const chart = (item, place) => {
  const [name, measure] = metric(item.resource, item.metric), value = nf(item.points.at(-1)[1]) + unit(measure)
  return `<div class="chart"><h3>${tipped(esc(`${place == 'drawer' ? '' : nm(item.resource) + colon()}${name}`), chartTip(item))} <span class="num">${esc(value)}</span></h3>
    <div class="plot" data-place="${place}" data-chart="${esc(`${item.resource}|${item.metric}`)}" role="img" aria-label="${esc(`${name}: ${value}`)}"></div></div>`
}

let plots = []
export function mount() {
  plots.forEach(plot => plot.destroy())
  const style = getComputedStyle(document.documentElement), colour = name => style.getPropertyValue(name).trim()
  plots = [...document.querySelectorAll('.plot')].map(element => {
    const from = element.dataset.place == 'drawer' ? S.detail : S.data
    const item = from?.charts?.find(item => `${item.resource}|${item.metric}` == element.dataset.chart)
    return item && plot(element, item, colour)
  }).filter(Boolean)
}

function plot(element, item, colour) {
  const times = item.points.map(point => point[0]), values = item.points.map(point => point[1])
  const highest = Math.max(...values, item.high ?? -Infinity), lowest = Math.min(...values, item.low ?? Infinity)
  // A limit far away from all readings would press them to the edge.
  const near = item.limit != null && item.limit <= Math.max(highest, 0) * 1.6 + 1e-9 && item.limit >= lowest * 0.5
  const top = Math.max(highest, near ? item.limit : -Infinity), bottom = Math.min(lowest, near ? item.limit : Infinity)
  const zero = bottom >= 0 && bottom < top * 0.6 || top == bottom, space = (top - (zero ? 0 : bottom)) * 0.16 || 1
  const under = chart => {
    const {ctx, bbox: box} = chart, ratio = devicePixelRatio, y = value => Math.min(Math.max(chart.valToPos(value, 'y', true), box.top), box.top + box.height)
    const write = (text, left, at, base) => { ctx.fillStyle = colour('--ink2'); ctx.textBaseline = base; ctx.fillText(text, left, at) }
    ctx.save()
    ctx.font = `${12 * ratio}px ${colour('--text')}`
    ctx.textAlign = 'left'
    const usual = item.low != null || item.high != null && item.high !== item.limit
    if (usual) {
      const upper = item.high == null ? box.top : y(item.high), lower = item.low == null ? box.top + box.height : y(item.low)
      ctx.fillStyle = colour('--band')
      ctx.fillRect(box.left, upper, box.width, lower - upper)
      write(t('usual_range'), box.left + 6 * ratio, item.high == null ? lower + 3 * ratio : upper - 3 * ratio, item.high == null ? 'top' : 'bottom')
    }
    const line = (x1, y1, x2, y2, dash) => {
      ctx.strokeStyle = colour('--ink2'); ctx.lineWidth = 1.5 * ratio; ctx.setLineDash(dash.map(part => part * ratio))
      ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke()
    }
    if (near) {
      line(box.left, y(item.limit), box.left + box.width, y(item.limit), [2, 3])
      write(t('limit'), box.left + box.width + 5 * ratio, y(item.limit), 'middle')
    }
    if (item.change && item.change >= times[0] && item.change <= times.at(-1)) {
      const x = chart.valToPos(item.change, 'x', true)
      line(x, box.top, x, box.top + box.height, [6, 4])
      ctx.textAlign = 'right'
      write(`${t('change')} ${clock(item.change)}`, x - 6 * ratio, box.top + 2 * ratio, 'top')
    }
    ctx.restore()
  }
  const axis = {stroke: colour('--ink2'), font: `12px ${colour('--text')}`, grid: {stroke: colour('--line'), width: 1}, ticks: {show: false}}
  return new uPlot({
    width: element.clientWidth, height: 150, padding: [12, 34, 0, 0], legend: {show: false}, tzDate: at => new Date((at + S.names.offset) * 1000 + new Date(at * 1000).getTimezoneOffset() * 60000),
    cursor: {sync: {key: element.dataset.place}, y: false, points: {size: 9}, drag: {x: false, y: false}},
    hooks: {drawAxes: [under], init: [chart => chart.over.addEventListener('mousemove', event => {
      event.stopPropagation()
      const at = chart.cursor.idx
      tip(at == null ? '' : `${clock(chart.data[0][at], true)}  ${nf(chart.data[1][at])}${unit(metric(item.resource, item.metric)[1])}`, event)
    })]},
    scales: {y: {range: () => [zero ? 0 : bottom - space, top + space]}},
    series: [{}, {stroke: colour('--accent'), width: 2, points: {show: false}}],
    axes: [{...axis, grid: {show: false}, size: 26, values: (_, found) => found.map(at => clock(at))},
      {...axis, size: 56, values: (_, found) => found.map(nf), space: 32}],
  }, [times, values], element)
}

export function tip(text, event) {
  const box = document.querySelector('#tip')
  box.hidden = !text
  box.textContent = text || ''
  box.style.left = `${Math.max(4, Math.min(event.clientX + 12, innerWidth - 296))}px`
  box.style.top = `${event.clientY + 16 + box.offsetHeight > innerHeight ? event.clientY - box.offsetHeight - 10 : event.clientY + 16}px`
}
