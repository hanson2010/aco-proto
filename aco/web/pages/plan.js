// The plans of the airport, drawn like a technical drawing: ground, runways, buildings and rooms, and the resources on
// them in the colors of their state. A shape looks like its type unless it names a look; shapes without a resource are scenery.
import {S, T, esc, nm, resource, type as typeOf} from './core.js'

const f = value => Math.round(value * 10) / 10
const rect = (x, y, w, h, rx, cls, more = '') => `<rect class="${cls}" x="${f(x)}" y="${f(y)}" width="${f(w)}" height="${f(h)}" rx="${f(rx)}"${more}/>`
const path = (d, cls) => `<path class="${cls}" d="${d}"/>`
const poly = (points, cls) => `<polyline class="${cls}" points="${points.map(f).join(' ')}"/>`
const polygon = (points, cls) => `<polygon class="${cls}" points="${points.map(f).join(' ')}"/>`
/** The fill of a look for a closed polygon (area), as its box would have; others take the fill of a building. */
const AREAS = {floor: 'floor', room: 'room'}

// --- small pictures, drawn on 24 × 24 around 12, 12

/** Line icons for the badges and devices: they take the color of the text. */
const ICONS = {
  screen: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  wifi: '<path d="M4.5 9.5a11 11 0 0 1 15 0M7.5 12.7a6.5 6.5 0 0 1 9 0M10.4 15.8a2 2 0 0 1 3.2 0M12 18.8v.1"/>',
  door: '<path d="M6 21V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17M4 21h16M14.5 12.5v.1"/>',
  card: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M3 10h18M7 14.5h3"/>',
  people: '<circle cx="9" cy="8" r="3"/><path d="M3.5 20a5.5 5.5 0 0 1 11 0"/><circle cx="17" cy="9" r="2.3"/><path d="M16 14.2a4.5 4.5 0 0 1 5.5 4.3"/>',
  flame: '<path d="M12 21c-3.9 0-6.5-2.6-6.5-6 0-3.4 2.6-5.3 3.6-8.6.4 1.7 1.3 2.8 2.2 3.4C11.7 6.7 13 4 15.6 3c-.4 2.8.6 4.7 1.7 6.4 1 1.5 1.7 3 1.7 5.1 0 3.6-2.8 6.5-7 6.5z"/>',
  bulb: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
  chip: '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>',
  scan: '<path d="M4 7V5a1 1 0 0 1 1-1h2M17 4h2a1 1 0 0 1 1 1v2M20 17v2a1 1 0 0 1-1 1h-2M7 20H5a1 1 0 0 1-1-1v-2M8 8v8M11 8v8M14 8v8M17 8v8"/>',
  antenna: '<circle cx="12" cy="10" r="2"/><path d="M12 12v9M8.5 6.5a5 5 0 0 0 0 7M15.5 6.5a5 5 0 0 1 0 7M5.6 3.6a9 9 0 0 0 0 12.8M18.4 3.6a9 9 0 0 1 0 12.8"/>',
  shield: '<path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z"/><path d="M9 12l2 2 4-4"/>',
  snow: '<path d="M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9M9.5 4.5 12 7l2.5-2.5M9.5 19.5 12 17l2.5 2.5"/>',
  pump: '<circle cx="11" cy="13" r="7"/><path d="M11 6V3h8M11 13l3.5-3.5"/>',
  steam: '<path d="M7 21c1-5 1-8.5-1-13h12c-2 4.5-2 8-1 13z"/><path d="M9 2.5c.8.8.8 1.7 0 2.5M12 2.5c.8.8.8 1.7 0 2.5M15 2.5c.8.8.8 1.7 0 2.5"/>',
  gen: '<circle cx="12" cy="12" r="8.5"/><path d="M13 6.8 9.4 12.5h5.2L11 17.2"/>',
  battery: '<rect x="3" y="7" width="16" height="10" rx="2"/><path d="M21.5 10.5v3M7 10v4M10.5 10v4"/>',
  coil: '<circle cx="9" cy="12" r="5.5"/><circle cx="15" cy="12" r="5.5"/>',
  plug: '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/>',
  fan: '<circle cx="12" cy="12" r="1.6"/><path d="M12 10.4C12 6 13 3.5 15.5 3.5c2 0 2.8 2.2 1.5 3.8-1.2 1.5-3.2 2.6-5 3.1M13.4 12.8c3.8 2.2 5.5 4.3 4.3 6.4-1 1.7-3.3 1.3-4-.6-.7-1.8-.7-4-.3-5.8M10.6 12.8c-3.8 2.2-6.4 2.6-7.6.5-1-1.7.5-3.5 2.6-3.2 1.9.3 3.8 1.5 5 2.7"/>',
  ports: '<rect x="3" y="7" width="18" height="10" rx="2"/><path d="M7 12v.1M10.3 12v.1M13.7 12v.1M17 12v.1"/>',
  brick: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 9.7h18M3 14.3h18M9 5v4.7M15 9.7v4.6M9 14.3V19"/>',
  disk: '<ellipse cx="12" cy="6" rx="7" ry="2.8"/><path d="M5 6v12c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8V6M5 12c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8"/>',
  server: '<rect x="4" y="4" width="16" height="7" rx="1.5"/><rect x="4" y="13" width="16" height="7" rx="1.5"/><path d="M8 7.5v.1M8 16.5v.1"/>',
  sort: '<path d="M3 12h6l5-6h7M9 12l5 6h7M18 3l3 3-3 3M18 15l3 3-3 3"/>',
  chute: '<path d="M5 4l7 8 7-8M12 12v8M8.5 16.5 12 20l3.5-3.5"/>',
  bag: '<rect x="5" y="8" width="14" height="12" rx="2.5"/><path d="M9 8V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V8M9 12v4M15 12v4"/>',
  escalator: '<path d="M3 19h4.5L16 8.5h5"/><circle cx="15" cy="4" r="1.5"/>',
  takeoff: '<path d="M3 20.5h18M4.6 14.2l3 1.4 11.3-5.4c1.2-.6 1.7-1.8 1.2-2.6-.5-.9-1.8-1-3-.4l-3.5 1.7-6.3-2.7-2 1 4.6 3.9-3.3 1.6-2.2-1-1.4.7z"/>',
  landing: '<path d="M3 20.5h18M3.8 8.6l1.5-.5 2.2 1.7 3 .3-2-5.2 2.1-.2 4.6 5.8 4.4 1c1.3.3 2 1.3 1.8 2.2-.3.9-1.4 1.3-2.7 1L6.3 12.2z"/>',
  plane: '<path d="M12 3c.9 0 1.5.9 1.5 2v4.5l6.5 4v2l-6.5-2v3.7l2 1.5V21L12 20l-3.5 1v-2.3l2-1.5v-3.7l-6.5 2v-2l6.5-4V5c0-1.1.6-2 1.5-2z"/>',
  bolt: '<path d="M13 3 5 13.5h6L10 21l8-10.5h-6z"/>',
  lift: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9.5 9.5 12 7l2.5 2.5M9.5 14.5 12 17l2.5-2.5"/>',
}

/** Pictures of the scenery, flat as on a drawing. */
const PICTURES = {
  plane: `<path d="M10 8.4 1.5 13.2c-.6.3-.8.8-.8 1.3v1.3l9.3-2.1zM14 8.4l8.5 4.8c.6.3.8.8.8 1.3v1.3L14 13.7zM10.5 18.4 6.6 20.6c-.3.2-.4.4-.4.7v.9l4.3-.7zM13.5 18.4l3.9 2.2c.3.2.4.4.4.7v.9l-4.3-.7z"/>
    <rect x="5.4" y="10.6" width="2.4" height="4" rx="1.2"/><rect x="16.2" y="10.6" width="2.4" height="4" rx="1.2"/>
    <path d="M12 1c1.5 0 2.4 1.8 2.4 4.2v13.4c0 2.3-1 4-2.4 4s-2.4-1.7-2.4-4V5.2C9.6 2.8 10.5 1 12 1z"/>`,
  tree: '<circle cx="12" cy="12" r="10.5"/>',
  // a row of three seats on one beam, backs to the top
  bench: '<rect x="1" y="6.5" width="22" height="2.4" rx="1.2"/><rect x="2" y="9.4" width="5.6" height="7" rx="2"/><rect x="9.2" y="9.4" width="5.6" height="7" rx="2"/><rect x="16.4" y="9.4" width="5.6" height="7" rx="2"/>',
}

const icon = (name, x, y, size) => ICONS[name] ? `<g class="icon" transform="translate(${f(x - size / 2)} ${f(y - size / 2)}) scale(${f(size / 24 * 100) / 100})">${ICONS[name]}</g>` : ''
const picture = (name, x, y, size = 24, turn = 0) => PICTURES[name] ? `<g class="pic ${name}" transform="translate(${f(x)} ${f(y)})${turn ? ` rotate(${turn})` : ''} scale(${f(size / 24 * 100) / 100}) translate(-12 -12)">${PICTURES[name]}</g>` : ''

// --- what each type of resource looks like

const LOOK_OF = {
  runway: 'runway', taxiway: 'taxiway', gate: 'gate', terminal: 'building', area: 'floor', room: 'room', rack: 'rack',
  host: 'server', storage: 'storage', firewall: 'server', switch: 'switch', 'baggage-belt': 'carousel', escalator: 'escalator',
  lift: 'lift', conveyor: 'conveyor', display: 'screen', 'fence-section': 'fence', 'light-circuit': 'lights',
  'boarding-bridge': 'bridge', 'conveyor-line': 'belt', circuit: 'cable', 'network-link': 'fibre',
}
const ICON_OF = {
  display: 'screen', 'access-point': 'wifi', door: 'door', 'door-controller': 'card', 'people-counter': 'people',
  'fire-panel': 'flame', 'lighting-controller': 'bulb', controller: 'chip', 'bag-reader': 'scan', 'collection-point': 'antenna',
  'fence-controller': 'shield', chiller: 'snow', pump: 'pump', 'cooling-tower': 'steam', generator: 'gen', ups: 'battery',
  transformer: 'coil', 'power-supply': 'plug', 'air-handler': 'fan', 'light-regulator': 'bulb', switch: 'ports',
  firewall: 'brick', storage: 'disk', host: 'server', sorter: 'sort', 'sorting-exit': 'chute', 'baggage-belt': 'bag',
  lift: 'lift', escalator: 'escalator',
}
/** Devices on a wall or in a cabinet, drawn as a small box rather than a round badge. */
const CABINET = new Set(['switch', 'controller', 'door-controller', 'lighting-controller', 'fence-controller', 'fire-panel', 'collection-point'])
/** The box of a device drawn as a box rather than a round badge: left, top, width, height. A door stands on its sill, at the point. */
function boxOf(type, x, y) {
  const [w, h] = CABINET.has(type) ? [40, 30] : type == 'display' ? [36, 22] : type == 'door' ? [32, 30] : type == 'people-counter' ? [38, 22] : []
  return w ? [x - w / 2, type == 'door' ? y - h + 6 : y - h / 2, w, h] : null
}

/** A device at a point: a cabinet, a flight display, a people counter, a door with its swing, or a round badge with its icon. */
function point(type, x, y) {
  const box = boxOf(type, x, y)
  if (!box) return `<circle class="halo" cx="${x}" cy="${y}" r="13"/><circle class="badge" cx="${x}" cy="${y}" r="9"/>${icon(ICON_OF[type] || 'chip', x, y, 11)}`
  const [left, top, w, h] = box, around = rect(left - 5, top - 5, w + 10, h + 10, 8, 'halo') + rect(left, top, w, h, 3, 'badge')
  if (type == 'display') {
    let rows = ''
    for (const at of [top + 7, top + 11, top + 15]) rows += `M${f(left + 6)} ${f(at)}H${f(left + (at == top + 11 ? 22 : 30))}`
    return around + rect(left + 3, top + 3, w - 6, h - 6, 1, 'face') + path(rows, 'facerows')
  }
  if (type == 'people-counter') {  // a ceiling sensor with two lenses that see in depth
    const middle = top + h / 2
    return around + [left + 10, left + w - 10].map(cx => `<circle class="lens" cx="${f(cx)}" cy="${f(middle)}" r="5.5"/><circle class="pupil" cx="${f(cx)}" cy="${f(middle)}" r="2"/>`).join('')
      + `<circle class="led" cx="${f(x)}" cy="${f(middle)}" r="1.6"/>`
  }
  if (type == 'door') {
    const hinge = left + 6, sill = top + h - 6, leaf = w - 12
    return around + path(`M${f(left + 2)} ${f(sill)}H${f(hinge)}M${f(hinge + leaf)} ${f(sill)}H${f(left + w - 2)}`, 'jamb')
      + path(`M${f(hinge)} ${f(sill)}V${f(sill - leaf)}`, 'leaf') + path(`M${f(hinge)} ${f(sill - leaf)}A${f(leaf)} ${f(leaf)} 0 0 1 ${f(hinge + leaf)} ${f(sill)}`, 'swing')
  }
  return around + path(`M${f(x - 13)} ${f(y + 11)}h26`, 'vent') + icon(ICON_OF[type] || 'chip', x, y - 2, 18)
    + `<circle class="led" cx="${f(x + 15)}" cy="${f(y - 10)}" r="1.6"/>`
}

/** Looks with dark ground, on which names are written light. */
const DARK = new Set(['runway', 'taxiway', 'tarmac'])

/** Draws a look along the longer side: turned a quarter when the box is upright. */
function along(x, y, w, h, draw) {
  return w >= h ? draw(x, y, w, h) : `<g transform="translate(${f(x + w)} ${f(y)}) rotate(90)">${draw(0, 0, h, w)}</g>`
}

/** Rows of ports from left to right, in groups of twelve. */
function ports(left, right, top, rows, high) {
  const groups = Math.max(1, Math.floor((right - left) / 80)), each = 12, gap = 4
  const pitch = (right - left - (groups - 1) * gap) / (groups * each), size = Math.max(Math.min(pitch - 1.2, 6), 1.5)
  let drawn = ''
  for (let row = 0; row < rows; row++) {
    for (let group = 0; group < groups; group++) {
      for (let one = 0; one < each; one++) {
        drawn += rect(left + group * (each * pitch + gap) + one * pitch, top + row * (high + 1.5), size, high, 0.6, 'port')
      }
    }
  }
  return drawn
}

const BOXES = {
  grass: (x, y, w, h) => rect(x, y, w, h, 0, 'grass'),
  apron: (x, y, w, h) => rect(x, y, w, h, 2, 'apron') + rect(x, y, w, h, 2, 'slabs', ' fill="url(#pl-slab)"'),
  tarmac: (x, y, w, h) => rect(x, y, w, h, 2, 'tarmac'),
  building: (x, y, w, h) => rect(x, y, w, h, 2, 'roof'),
  panel: (x, y, w, h) => rect(x, y, w, h, 1, 'panel'),
  floor: (x, y, w, h) => rect(x, y, w, h, 2, 'floor'),
  room: (x, y, w, h) => rect(x, y, w, h, 2, 'floor room'),
  plantroom: (x, y, w, h) => rect(x, y, w, h, 2, 'floor room') + rect(x, y, w, h, 2, 'hatch', ' fill="url(#pl-hatch)"'),
  tiles: (x, y, w, h) => rect(x, y, w, h, 2, 'floor room') + rect(x, y, w, h, 2, 'tiles', ' fill="url(#pl-tile)"'),
  desk: (x, y, w, h) => {
    let screens = ''
    for (let at = x + 8; at + 16 <= x + w - 6; at += 28) screens += rect(at, y + 3, 16, 3, 0.5, 'monitor')
    return rect(x, y, w, h, 2, 'desk') + screens
  },
  runway: (x, y, w, h) => along(x, y, w, h, (x, y, w, h) => {
    const key = Math.min(w * 0.035, 30), across = h * 0.7 / 6
    let keys = '', aims = ''
    for (let bar = 0; bar < 6; bar++) {
      const top = y + h * 0.15 + bar * across + across * 0.2
      keys += rect(x + 6, top, key, across * 0.6, 0, 'paint') + rect(x + w - 6 - key, top, key, across * 0.6, 0, 'paint')
    }
    for (const at of [x + w * 0.13, x + w * 0.87 - w * 0.05]) for (const top of [y + h * 0.2, y + h * 0.68]) aims += rect(at, top, w * 0.05, h * 0.12, 0, 'paint')
    return rect(x, y, w, h, 0, 'tarmac') + rect(x + 2.5, y + 2.5, w - 5, h - 5, 0, 'edgeline') + keys + aims
      + path(`M${f(x + key + 20)} ${f(y + h / 2)}H${f(x + w - key - 20)}`, 'centerline')
  }),
  taxiway: (x, y, w, h) => along(x, y, w, h, (x, y, w, h) => rect(x, y, w, h, 0, 'tarmac')
    + path(`M${f(x + 3)} ${f(y + h / 2)}H${f(x + w - 3)}`, 'taxiline')),
  stand: (x, y, w, h) => rect(x, y, w, h, 0, 'stand') + path(`M${f(x + w / 2)} ${f(y + 2)}V${f(y + h - 8)}`, 'taxiline')
    + path(`M${f(x + w / 2 - 9)} ${f(y + h - 8)}H${f(x + w / 2 + 9)}`, 'stopbar'),
  gate: (x, y, w, h) => {
    let seats = ''
    for (const row of [y + 28, y + 37]) for (let at = x + 12; at + 7 <= x + w - 10; at += 9) seats += rect(at, row, 7, 6, 1, 'chair')
    return rect(x, y, w, h, 2, 'carpet') + seats + rect(x + w / 2 - 15, y + h - 28, 30, 9, 1, 'desk')
  },
  carousel: (x, y, w, h) => rect(x, y, w, h, h / 2, 'metal') + rect(x + 9, y + 9, w - 18, h - 18, (h - 18) / 2, 'ring')
    + rect(x + 9, y + 9, w - 18, h - 18, (h - 18) / 2, 'slats') + rect(x + 16, y + 16, w - 32, h - 32, (h - 32) / 2, 'island'),
  escalator: (x, y, w, h) => along(x, y, w, h, (x, y, w, h) => {
    let steps = ''
    for (let at = x + 9; at < x + w - 6; at += 7) steps += `M${f(at)} ${f(y + 5)}V${f(y + h - 5)}`
    const middle = x + w / 2, level = y + h / 2
    return rect(x, y, w, h, 1, 'metal') + path(steps, 'stepline')
      + path(`M${f(x + 2)} ${f(y + 2.5)}H${f(x + w - 2)}M${f(x + 2)} ${f(y + h - 2.5)}H${f(x + w - 2)}`, 'rail')
      + path(`M${f(middle - 4)} ${f(level - 6)}L${f(middle + 4)} ${f(level)}L${f(middle - 4)} ${f(level + 6)}`, 'arrow')
  }),
  lift: (x, y, w, h) => rect(x, y, w, h, 1, 'metal') + path(`M${f(x + 5)} ${f(y + 5)}L${f(x + w - 5)} ${f(y + h - 5)}M${f(x + w - 5)} ${f(y + 5)}L${f(x + 5)} ${f(y + h - 5)}`, 'liftcross'),
  rackframe: (x, y, w, h) => {
    let holes = ''
    for (let at = y + 10; at < y + h - 6; at += 7) holes += `M${f(x + 5)} ${f(at)}h2M${f(x + w - 7)} ${f(at)}h2`
    return rect(x, y, w, h, 1, 'rack') + rect(x + 2, y + 2, 8, h - 4, 0, 'railside') + rect(x + w - 10, y + 2, 8, h - 4, 0, 'railside') + path(holes, 'hole')
  },
  rack: (x, y, w, h) => BOXES.rackframe(x, y, w, h),
  // a patch panel: numbered jacks in groups of six
  patchpanel: (x, y, w, h) => {
    let jacks = ''
    for (let one = 0; one < 24; one++) jacks += rect(x + 10 + one * ((w - 20) / 24) + Math.floor(one / 6) * 0, y + h / 2 - 2.5, (w - 20) / 24 - 2, 5, 0.6, 'jack')
    return rect(x, y, w, h, 1, 'panel') + jacks
  },
  // a cable manager: a row of slots for the cords
  manager: (x, y, w, h) => {
    let slots = ''
    for (let at = x + 10; at + 10 <= x + w - 8; at += 14) slots += rect(at, y + 3, 10, h - 6, 2, 'slot')
    return rect(x, y, w, h, 1, 'panel') + slots
  },
  blank: (x, y, w, h) => rect(x, y, w, h, 1, 'blank'),
  // an island of passenger counters: desks on both long sides of a bag belt
  counters: (x, y, w, h) => along(x, y, w, h, (x, y, w, h) => {
    let desks = '', rollers = ''
    for (let at = x + 6; at + 18 <= x + w - 4; at += 24) desks += rect(at, y + 2, 18, h * 0.24, 1, 'desk') + rect(at, y + h - 2 - h * 0.24, 18, h * 0.24, 1, 'desk')
    for (let at = x + 6; at < x + w - 4; at += 8) rollers += `M${f(at)} ${f(y + h * 0.36)}V${f(y + h * 0.64)}`
    return rect(x, y, w, h, 2, 'floor room') + rect(x + 2, y + h * 0.34, w - 4, h * 0.32, 1, 'beltbox') + path(rollers, 'roller') + desks
  }),
  // a lane on the way to the gates: a belt for the bags and an arch that people walk through
  lane: (x, y, w, h) => along(x, y, w, h, (x, y, w, h) => {
    let rollers = ''
    for (let at = x + 4; at < x + w - 2; at += 7) rollers += `M${f(at)} ${f(y + 3)}V${f(y + h * 0.4 - 2)}`
    return rect(x, y, w, h * 0.4, 1, 'beltbox') + path(rollers, 'roller') + rect(x + w * 0.42, y + h * 0.5, w * 0.16, h * 0.42, 1.5, 'arch')
      + path(`M${f(x)} ${f(y + h)}H${f(x + w)}`, 'divider')
  }),
  server: (x, y, w, h) => {
    let bays = ''
    for (let at = x + 6; at + 5 < x + w * 0.62; at += 7) bays += rect(at, y + 5, 5, h - 10, 0.6, 'bay')
    return rect(x, y, w, h, 1, 'panel') + bays + `<circle class="led" cx="${f(x + w - 6)}" cy="${f(y + 6)}" r="1.8"/>`
  },
  storage: (x, y, w, h) => {
    let bays = ''
    for (let row = 0; row < 2; row++) for (let at = x + 6; at + 12 < x + w * 0.6; at += 14) bays += rect(at, y + 5 + row * (h - 10) / 2, 12, (h - 10) / 2 - 1.5, 0.6, 'bay')
    return rect(x, y, w, h, 1, 'panel') + bays + `<circle class="led" cx="${f(x + w - 6)}" cy="${f(y + 6)}" r="1.8"/>`
  },
  switch: (x, y, w, h, item) => {
    const named = item.label && item.label != 'right', wide = w > 160
    const left = named ? x + w * 0.46 : x + (item.label ? 16 : 8), right = named || item.label ? x + w - (wide ? 46 : 8) : x + w * 0.58
    const rows = h >= 30 ? 2 : 1, high = Math.min((h - (h < 24 ? 8 : 14)) / rows - 1.5, 6), top = y + h / 2 - (rows * (high + 1.5) - 1.5) / 2
    let uplinks = ''
    if (wide) for (let one = 0; one < rows * 2; one++) uplinks += rect(x + w - 40 + (one % 2) * 14, top + Math.floor(one / 2) * (high + 1.5), 11, high, 0.6, 'sfp')
    return rect(x, y, w, h, 1, 'panel') + (named ? path(`M${f(left - 8)} ${f(y + 5)}V${f(y + h - 5)}`, 'divider') : '')
      + ports(left, right, top, rows, high) + uplinks + `<circle class="led" cx="${f(x + 7)}" cy="${f(y + 7)}" r="1.8"/>`
  },
  conveyor: (x, y, w, h) => along(x, y, w, h, (x, y, w, h) => {
    let rollers = ''
    for (let at = x + 6; at < x + w - 4; at += 8) rollers += `M${f(at)} ${f(y + 3)}V${f(y + h - 3)}`
    return rect(x, y, w, h, 1, 'beltbox') + path(rollers, 'roller')
  }),
  // a video wall seen from the front: tiled panels with thin seams, each showing rows like a flight board
  screen: (x, y, w, h) => {
    const strip = h >= 34 ? 13 : 3, cols = Math.max(Math.round(w / 50), 1), rows = Math.max(Math.round((h - strip - 3) / 15), 1)
    const left = x + 3, top = y + 3, pw = (w - 6) / cols, ph = (h - strip - 3) / rows
    let panels = '', lines = ''
    for (let row = 0; row < rows; row++) for (let col = 0; col < cols; col++) {
      const px = left + col * pw, py = top + row * ph
      panels += rect(px + 0.6, py + 0.6, pw - 1.2, ph - 1.2, 0.5, 'tile')
      for (let at = py + 4; at + 2 <= py + ph - 3; at += 4) lines += `M${f(px + 4)} ${f(at)}H${f(px + pw * ((at * 7 + col * 5) % 3 == 0 ? 0.55 : 0.8))}`
    }
    return rect(x, y, w, h, 1.5, 'panel') + panels + path(lines, 'wallrows')
      + path(`M${f(x + w * 0.3)} ${f(y + h)}v3M${f(x + w * 0.7)} ${f(y + h)}v3`, 'mount')
  },
  unit: (x, y, w, h, item, type) => {
    const {size, cx, cy} = spot(x, y, w, h, item)
    if (item.bare) return rect(x, y, w, h, 2, 'unit') + tagText(item.tag, x + w / 2, y + h / 2)
    return rect(x, y, w, h, 2, 'unit') + (ICON_OF[type] ? icon(ICON_OF[type], cx, cy, size * 0.8) : '')
      + (item.tag ? tagText(item.tag, x + size + 10 + (w - size - 10) / 2, y + h / 2) : '')
  },
}

const LINES = {
  fence: points => poly(points, 'wire') + poly(points, 'posts'),
  lights: points => poly(points, 'lamps'),
  taxilights: points => poly(points, 'lamps green'),
  bridge: points => poly(points, 'bridge') + poly(points, 'bridgefloor'),
  belt: points => poly(points, 'beltline'),
  cable: points => poly(points, 'cable') + ends(points),
  fibre: points => poly(points, 'fibre') + ends(points),
  patch: points => poly(points, 'patch'),
  road: points => poly(points, 'road') + poly(points, 'roadmark'),
  pipe: points => poly(points, 'pipe'),
  wall: points => poly(points, 'wall'),
}
const ends = points => [0, points.length - 2].map(at => `<circle class="joint" cx="${f(points[at])}" cy="${f(points[at + 1])}" r="3"/>`).join('')

/** Where the icon of a device goes: beside its name or tag in a wide box, above the name in a tall one, else in the middle. */
function spot(x, y, w, h, item) {
  const beside = item.label ? w > h * 2 : Boolean(item.tag && !item.bare), above = item.label && !beside && h >= 56
  const size = above ? 18 : Math.max(Math.min(h - 14, 18), 8)
  return {size, beside, above, cx: beside ? x + 7 + size / 2 : x + w / 2, cy: above ? y + h * 0.36 : y + h / 2}
}

/** The short name of equipment, as on technical drawings: ES-01, LF-03, AHU EAST-1, CV-T3-001. */
const PREFIX = {'air-handler': 'AHU ', 'sorting-exit': 'EXIT ', firewall: 'FW ', storage: 'STOR ', 'conveyor-line': 'LINE '}
const tagOf = (id, type) => (PREFIX[type] || '') + id.split(':').pop().toUpperCase()
const wideOf = text => [...text].reduce((sum, sign) => sum + (sign.charCodeAt() > 255 ? 12 : 6), 0)
const tagWide = text => text.length * 6
/** A name on one line, or on two when it is wider than room: at the space nearest the middle, or in the middle of a name without spaces. */
function wrap(name, room) {
  if (wideOf(name) <= room) return [name]
  const spaces = [...name].map((sign, at) => sign == ' ' ? at : -1).filter(at => at > 0)
  const at = spaces.length ? spaces.reduce((best, place) => Math.abs(place - name.length / 2) < Math.abs(best - name.length / 2) ? place : best)
    : Math.ceil(name.length / 2)
  return [name.slice(0, at).trim(), name.slice(at).trim()]
}
const tagText = (text, x, y, more = '') => `<text class="tag" x="${f(x)}" y="${f(y)}"${more}>${esc(text)}</text>`

/** Where the tag of an unnamed box goes, and how much room it has there. */
const TAG_AT = {
  escalator: (x, y, w, h) => w < h ? [x + w / 2, y + h / 2, h - 12, -90] : [x + w / 2, y + h / 2, w - 12, 0],
  lift: (x, y, w, h) => [x + w / 2, y + h / 2, w - 4, 0],
  conveyor: (x, y, w, h) => [x + w / 2, y + h / 2, w - 12, 0],
  screen: (x, y, w, h) => h >= 34 ? [x + w / 2, y + h - 7, w - 8, 0] : [x + w / 2, y + h / 2, w - 8, 0],
  server: (x, y, w, h) => [x + w * 0.78, y + h / 2, w * 0.36, 0],
  storage: (x, y, w, h) => [x + w * 0.78, y + h / 2, w * 0.36, 0],
  switch: (x, y, w, h) => w > 160 ? [x + (w * 0.6 + w - 44) / 2, y + h / 2, w * 0.4 - 44, 0] : [x + w * 0.78, y + h / 2, w * 0.36, 0],
}

function boxTag(item, look, type, x, y, w, h) {
  if (item.label || !TAG_AT[look]) return ''
  const text = tagOf(item.r, type), [cx, cy, room, turn] = TAG_AT[look](x, y, w, h)
  if (tagWide(text) > room) return ''
  return turn ? `<text class="tag" transform="translate(${f(cx)} ${f(cy)}) rotate(${turn})">${esc(text)}</text>` : tagText(text, cx, cy)
}

/** Where the tag of a line goes: above its start, on its middle, or beside an upright one. */
const LINE_TAG = {'conveyor-line': 'above', 'network-link': 'on', circuit: 'beside', 'fence-section': 'on'}

function lineTag(item, type) {
  const how = LINE_TAG[type], [x1, y1, x2, y2] = item.line
  if (!how) return ''
  const text = tagOf(item.r, type), upright = Math.abs(x2 - x1) < Math.abs(y2 - y1), long = Math.hypot(x2 - x1, y2 - y1)
  if (tagWide(text) > long - 8) return ''
  if (how == 'above') return tagText(text, x1 + 10, y1 - 22, ' style="text-anchor:start"')
  const cx = (x1 + x2) / 2 + (how == 'beside' ? 10 : 0), cy = (y1 + y2) / 2
  return upright ? `<text class="tag" transform="translate(${f(cx)} ${f(cy)}) rotate(-90)">${esc(text)}</text>` : tagText(text, cx, cy)
}

/** Name of the resource, where it fits. */
function label(item, look, x, y, w, h, type) {
  if (!item.label) return ''
  const place = look == 'unit' && ICON_OF[type] ? spot(x, y, w, h, item) : {}
  const left = place.beside ? x + place.size + 10 : x, right = look == 'switch' ? x + w * 0.46 - 8 : x + w
  if (item.label == 'right') return `<text x="${f(x + w + 20)}" y="${f(y + h / 2)}" style="text-anchor:start">${esc(nm(item.r))}</text>`
  const name = nm(item.r), level = item.label == 'top' ? y + 13 : place.above ? y + h * 0.72 : y + h / 2
  const middle = left + (right - left) / 2, room = right - left - (ICONS[item.icon] ? 30 : 12)
  const lines = wrap(name, room), widest = Math.max(...lines.map(wideOf))
  const text = at => lines.length == 1 ? `<text x="${f(at)}" y="${f(level)}">${esc(name)}</text>`
    : `<text x="${f(at)}" y="${f(level - 7)}">${lines.map((line, place) => `<tspan x="${f(at)}" dy="${place ? 14 : 0}">${esc(line)}</tspan>`).join('')}</text>`
  if (!ICONS[item.icon]) return text(middle)
  return `${icon(item.icon, middle - widest / 2 - 3, level, 11)}${text(middle + 7)}`
}

/** Scenery: a shape that stands for no resource. A box or dot may carry a caption (mark). */
function scenery(item) {
  if (item.box) {
    const [x, y, w, h] = item.box
    return (BOXES[item.look] || BOXES.floor)(x, y, w, h, item, '') + (item.mark ? `<text class="caption" x="${f(x + 8)}" y="${f(y + 10)}">${esc(item.mark)}</text>` : '')
  }
  if (item.line) return (LINES[item.look] || (points => poly(points, 'runline')))(item.line)
  const [x, y] = item.dot, turn = item.turn ? ` rotate(${item.turn})` : ''
  if (item.mark && item.look == 'caption') return `<text class="caption" transform="translate(${f(x)} ${f(y)})${turn}">${esc(item.mark)}</text>`
  if (item.mark) return `<text class="painted" transform="translate(${f(x)} ${f(y)})${turn}">${esc(item.mark)}</text>`
  return picture(item.look, x, y, item.size, item.turn)
}

/** The extent of the shapes that open a plan. */
function extent(shapes, opened) {
  const xs = [], ys = []
  for (const item of shapes.filter(shape => shape.plan == opened)) {
    if (item.box) xs.push(item.box[0], item.box[0] + item.box[2]), ys.push(item.box[1], item.box[1] + item.box[3])
    else if (item.line || item.area) (item.line || item.area).forEach((value, at) => (at % 2 ? ys : xs).push(value))
    else xs.push(item.dot[0] - 20, item.dot[0] + 20), ys.push(item.dot[1] - 15, item.dot[1] + 15)
  }
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]
}

/** One plan of the airport. states: of each resource, places with the worst of what is in them. With mini, a small map without
 * names, on which the part that the plans of here (plan ids, from the top) show is framed and the rest is veiled. With parked (gate ids),
 * a picture of a gate is shown only while its gate is among them. */
/* own: the states of the resources themselves. A place whose worst state comes from what is inside it shows that state by its
   outline only (inside): it is filled for its own problems. */
/** The middle of a shape on its plan. */
function middle(item) {
  if (item.box) return [item.box[0] + item.box[2] / 2, item.box[1] + item.box[3] / 2]
  if (item.dot) return item.dot
  const points = (item.area || item.line).flat(), xs = points.filter((_, at) => at % 2 == 0), ys = points.filter((_, at) => at % 2)
  return [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2]
}

/** A mark for each incident where its cause is, or on the place that contains it: [{number, priority, cause}]. */
function marked(found, marks) {
  const [width] = found.size, r = width / 45, placed = {}, out = []
  for (const item of marks) {
    let id = item.cause, shape = null
    for (let depth = 0; id && !shape && depth < 12; id = resource(id)?.[3], depth++) shape = found.shapes.find(one => one.r == id)
    if (!shape) continue
    const [x, y] = middle(shape), key = `${f(x)} ${f(y)}`, shift = (placed[key] = (placed[key] ?? -1) + 1) * r * 2.3
    out.push(`<g class="wmark ${esc(item.priority || '')}" transform="translate(${f(x + shift)} ${f(y)})"><circle r="${f(r)}"/><text style="font-size:${f(r * 0.8)}px">#${esc(String(item.number))}</text></g>`)
  }
  return out.join('')
}

/** The places of a plan whose contents are all on it too. */
function shownWhole(found) {
  const drawn = new Set(found.shapes.map(item => item.r)), whole = new Set(), missing = new Set()
  for (const id of Object.keys(S.names.resources)) (drawn.has(id) ? whole : missing).add(resource(id)[3])
  return new Set([...whole].filter(place => place && !missing.has(place) && drawn.has(place)))
}

export function plan(found, states, dim, {mini = false, here = [], parked = null, own = null, marks = null, aircraft = {}} = {}) {
  // a place whose contents are all drawn on the same plan, like the perimeter with its fence, leaves their states to them
  const whole = own ? shownWhole(found) : new Set()
  states = whole.size ? Object.fromEntries(Object.entries(states).map(([id, state]) => [id, whole.has(id) ? own[id] || 'unknown' : state])) : states
  const inside = id => own && states[id] != (own[id] || 'unknown') && ['abnormal', 'reached'].includes(states[id]) ? 'inside' : ''
  // place -> type -> how many in it are in trouble, for the tip of a place whose state comes from what is inside it
  const troubled = {}
  for (const [id, state] of Object.entries(own || {})) {
    if (!['abnormal', 'reached'].includes(state) || typeOf(id)[2]) continue
    for (let place = resource(id)[3], depth = 0; place && depth < 12; place = resource(place)[3], depth++) {
      const kinds = troubled[place] ??= {}
      kinds[resource(id)[1]] = (kinds[resource(id)[1]] || 0) + 1
    }
  }
  const within = id => Object.entries(troubled[id] || {}).sort((a, b) => b[1] - a[1])
    .map(([kind, count]) => `${S.names.types[kind]?.[0] || kind} ×${count}`).join(', ')
  const [width, height] = found.size
  const shapes = found.shapes.filter(item => !item.gate || !parked || parked.includes(item.gate)).map(item => {
    // an aircraft at a gate tells which flights it is
    if (!item.r && item.gate && aircraft[item.gate] && !mini) return `<g class="ground aircraft" data-tip="${esc(aircraft[item.gate])}" tabindex="0" aria-label="${esc(aircraft[item.gate])}">${scenery(item)}</g>`
    if (!item.r) return item.plan ? `<g class="ground opens" data-plan="${esc(item.plan)}">${scenery(item)}</g>` : `<g class="ground">${scenery(item)}</g>`
    const type = resource(item.r)[1], look = item.look || LOOK_OF[type] || (item.box || item.area ? 'unit' : item.line ? 'plain' : 'badge')
    const state = states[item.r] || 'unknown', about = `${nm(item.r)}: ${T(state)}${inside(item.r) && within(item.r) ? ` · ${T('plan_inside', {things: within(item.r)})}` : ''}`
    let drawn
    if (item.box) {
      const [x, y, w, h] = item.box
      const tag = tagOf(item.r, type), fits = look == 'unit' && !item.label && ICON_OF[type]
      const tagged = fits && w - Math.min(h - 14, 18) - 18 >= tagWide(tag) ? {...item, tag} : fits && w - 8 >= tagWide(tag) ? {...item, tag, bare: true} : item
      drawn = (BOXES[look] || BOXES.unit)(x, y, w, h, tagged, type) + rect(x, y, w, h, look == 'carousel' ? h / 2 : 2, 'rim')
        + label(item, look, x, y, w, h, type) + boxTag(item, look, type, x, y, w, h)
    } else if (item.area) {
      drawn = polygon(item.area, AREAS[look] || 'roof') + polygon(item.area, 'rim')
    } else if (item.line) {
      drawn = poly(item.line, 'halo') + (LINES[look] || (points => poly(points, 'runline')))(item.line) + lineTag(item, type)
    } else {
      const [x, y] = item.dot
      drawn = point(type, x, y) + (type == 'switch' ? tagText(tagOf(item.r, type), x - 26, y, ' style="text-anchor:end"') : '')
    }
    // a stand without an aircraft: its state concerns no flight now, so it is not painted like a warning
    const empty = look == 'stand' && parked && !parked.includes(item.r) ? 'empty' : ''
    const placed = typeOf(item.r)[1] == 'APT' && !typeOf(item.r)[2] ? 'place' : ''  // a place, not an airport service
    return `<g class="spot ${placed} ${item.box || item.area ? 'area' : item.line ? 'run' : 'point'} ${DARK.has(look) ? 'dark' : ''} ${state} ${empty} ${inside(item.r)} ${dim(item.r)}" ${item.plan ? `data-plan="${esc(item.plan)}"` : `data-r="${esc(item.r)}"`}
      data-tip="${esc(about)}" tabindex="0" role="button" aria-label="${esc(about)}">${drawn}</g>`
  })
  const defs = `<defs><pattern id="pl-slab" width="40" height="40" patternUnits="userSpaceOnUse"><path class="slabline" d="M40 0H0V40"/></pattern>
    <pattern id="pl-tile" width="20" height="20" patternUnits="userSpaceOnUse"><path class="tileline" d="M20 0H0V20"/></pattern>
    <pattern id="pl-hatch" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><path class="hatchline" d="M0 0V10"/></pattern></defs>`
  if (!mini) return `<div class="scroll"><svg class="plan" viewBox="0 0 ${width} ${height}">${defs}${shapes.join('')}${marks ? marked(found, marks) : ''}</svg></div>`
  const shown = [...here].reverse().find(id => id != found.id && found.shapes.some(item => item.plan == id))
  let frame = ''
  // alarms stay bright above the veil
  const alarms = found.shapes.filter(item => item.r && ['abnormal', 'reached'].includes(states[item.r])).map(item => {
    const cls = `alarm ${states[item.r]} ${inside(item.r)}`
    if (item.box) return rect(...item.box, item.look == 'carousel' ? item.box[3] / 2 : 2, cls)
    if (item.line) return poly(item.line, cls)
    if (item.area) return polygon(item.area, cls)
    const [x, y] = item.dot
    const box = boxOf(resource(item.r)[1], x, y)
    return box ? rect(box[0] - 1, box[1] - 1, box[2] + 2, box[3] + 2, 4, cls) : `<circle class="${cls}" cx="${x}" cy="${y}" r="12"/>`
  }).join('')
  if (shown) {
    const [x0, y0, x1, y1] = extent(found.shapes, shown).map((value, at) => at < 2 ? Math.max(value - 8, 0) : Math.min(value + 8, at == 2 ? width : height))
    frame = `<path class="veil" fill-rule="evenodd" d="M0 0H${width}V${height}H0ZM${f(x0)} ${f(y0)}H${f(x1)}V${f(y1)}H${f(x0)}Z"/>${rect(x0, y0, x1 - x0, y1 - y0, 3, 'frame')}`
  }
  return `<svg class="plan mini" viewBox="0 0 ${width} ${height}">${defs.replaceAll('id="pl-', 'id="mini-')}${shapes.join('').replaceAll('url(#pl-', 'url(#mini-')}${frame}${shown ? alarms : ''}</svg>`
}
