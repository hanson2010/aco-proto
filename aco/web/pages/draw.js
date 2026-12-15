// Everything that is drawn: meters, flights, the failure path, plans and charts.
import {S, t, T, esc, nf, nm, type, metric, unit, clock, seconds, colon} from './core.js'

/** value and high: shares of the limit. */
export function meter(id, text, value, high, more = '') {
  const widest = 1.25, at = share => `${Math.min(share / widest, 1) * 100}%`
  const state = value >= 1 ? 'bad' : Math.max(value || 0, high || 0) >= 0.9 ? 'warn' : ''
  return `<div class="meter"><button class="plain" data-r="${esc(id)}">${esc(nm(id))}</button><span class="num">${text}</span>
    <div class="track"><i class="${state}" style="width:${at(value || 0)}"></i><u class="lim" style="left:${at(1)}"></u>${
    high == null ? '' : `<u style="left:${at(high)}"></u>`}</div>${more}</div>`
}

export function limits(found, withMeasures) {
  if (!found.length) return `<p class="sub">${T('limits_none')}</p>`
  return `<div class="small sub">${T('limits_marks')}</div>` + found.map(item => {
    const text = item.value == null ? T('unknown') : item.unit == 'people'
      ? T('of_people', {value: nf(item.value), limit: nf(item.limit)}) : T('of_limit', {value: nf(item.value)})
    const facts = withMeasures ? [
      item.highest == null ? '' : T('expected_high', {value: nf(item.highest) + (item.unit == '%' ? '%' : '')}),
      item.queue == null ? '' : T('in_queue', {count: nf(item.queue), minutes: nf(item.waiting)})].filter(Boolean) : []
    const more = withMeasures ? `${facts.length ? `<div class="small sub wide">${facts.join('<br>')}</div>` : ''}${
      item.measures.length ? `<ul class="small wide">${item.measures.map(text => `<li>${esc(text)}</li>`).join('')}</ul>` : ''}` : ''
    return meter(item.resource, text, item.value / item.limit, item.highest == null ? null : item.highest / item.limit, more)
  }).join('')
}

export function flights(data) {
  if (!data.flights.length) return `<p class="sub">${T('flights_none')}</p>`
  const since = data.run.at - 900, until = data.run.at + 5400, width = 1040, left = 138
  const x = at => left + (at - since) / (until - since) * (width - left - 92)
  const lanes = [...new Set(data.flights.map(item => item.pier))].sort().flatMap(pier => ['departure', 'arrival'].map(kind => [pier, kind]))
  const bottom = 18 + lanes.length * 37
  let drawn = ''
  for (let at = Math.ceil(since / 900) * 900; at <= until; at += 900) {
    drawn += `<line x1="${x(at)}" x2="${x(at)}" y1="18" y2="${bottom}" stroke="var(--line)"/><text x="${x(at)}" y="11" text-anchor="middle">${clock(at)}</text>`
  }
  lanes.forEach(([pier, kind], lane) => {
    const y = 24 + lane * 37
    let last = -99
    drawn += `<text x="0" y="${y + 12}" class="strong">${esc(nm(pier))}</text><text x="0" y="${y + 27}">${T(kind)}</text>`
    const found = data.flights.filter(item => item.pier == pier && item.kind == kind).sort((a, b) => seconds(a.expected) - seconds(b.expected))
    for (const item of found) {
      const late = Math.round((seconds(item.expected) - seconds(item.planned)) / 60), wide = late > 0 ? 74 : 46
      const from = Math.max(x(seconds(item.expected)) - 2, last + 3)
      last = from + wide
      const tip = [item.number, nm(item.gate), clock(item.expected), late > 0 ? t('late', {count: late}) : '', item.effect ? t(`flight_${item.effect}`) : '']
      drawn += `<g data-tip="${esc(tip.filter(Boolean).join(', '))}"><rect x="${from}" y="${y}" width="${wide}" height="27" rx="4" fill="var(${
        late > 0 ? '--warnwash' : '--soft'})" stroke="var(${late > 0 ? '--warn' : '--line'})"/><text x="${from + 7}" y="${y + 18}" class="strong sign">${
        esc(item.number.replace(/^\D+/, ''))}${late > 0 ? ` +${late}` : ''}</text></g>`
    }
  })
  const now = x(data.run.at)
  return `<div class="scroll"><svg class="draw" viewBox="0 0 ${width} ${bottom + 18}">${drawn}<line x1="${now}" x2="${now}" y1="18" y2="${bottom + 3}" stroke="var(--accent)" stroke-width="2"/>
    <text x="${now}" y="${bottom + 16}" text-anchor="middle" class="strong">${T('now')}</text></svg></div>`
}

/** The label under the name of a box. */
function about(box, number, data) {
  if (number == 0) return t('cause')
  if (box.state) return t(data.state == 'open' ? box.state : {failing: 'was_failing', at_risk: 'was_at_risk'}[box.state] || box.state)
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
  return `<div class="scroll"><svg class="draw" viewBox="-2 0 ${total + 8} ${high + 4}"><defs>${tip('calm', '--ok')}${tip('hot', '--bad')}</defs>${lines.join('')}${nodes.join('')}</svg></div>`
}

// --- plans

/** One plan of the airport. states: of each resource, places with the worst of what is in them. */
export function plan(found, states, dim) {
  const [width, height] = found.size
  const shapes = found.shapes.map(item => {
    const [x, y, wide, high] = item.box || []
    const form = item.box ? `<rect x="${x}" y="${y}" width="${wide}" height="${high}" rx="4"/>`
      : item.line ? `<polyline points="${item.line.join(' ')}"/>` : `<circle cx="${item.dot[0]}" cy="${item.dot[1]}" r="8"/>`
    if (!item.r) return `<g class="ground">${form}</g>`
    const state = states[item.r] || 'unknown', about = `${nm(item.r)}: ${T(state)}`
    const label = item.box && item.label ? `<text x="${x + wide / 2}" y="${item.label == 'top' ? y + 18 : y + high / 2}">${esc(nm(item.r))}</text>` : ''
    return `<g class="spot ${item.box ? 'area' : item.line ? 'run' : 'point'} ${state} ${dim(item.r)}" ${item.plan ? `data-plan="${esc(item.plan)}"` : `data-r="${esc(item.r)}"`}
      data-tip="${esc(about)}" tabindex="0" role="button" aria-label="${esc(about)}">${form}${label}</g>`
  })
  return `<div class="scroll"><svg class="plan" viewBox="0 0 ${width} ${height}">${shapes.join('')}</svg></div>`
}

// --- charts

export const chart = (item, place) => {
  const [name, measure] = metric(item.resource, item.metric), value = nf(item.points.at(-1)[1]) + unit(measure)
  return `<div class="chart"><h3>${esc(`${place == 'drawer' ? '' : nm(item.resource) + colon()}${name}`)} <span class="num">${esc(value)}</span></h3>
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
