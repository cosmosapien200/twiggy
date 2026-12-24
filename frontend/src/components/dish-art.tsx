import { cn } from 'cn'
import type { ReactNode } from 'react'

/*
  A picture for every kind of dish. Images in src/assets/dishes are used first, matched by file name:
  "masala-dosa.webp" for every Masala Dosa, or "dosa.webp" for any other dosa. More photos of the same
  dish are "masala-dosa-2.webp" and so on. Dishes with no image get a drawing.
*/
const slug = (name: string) => name.toLowerCase().replace(/\(.*/, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
const byDish = new Map<string, string[]>()
for (const [path, url] of Object.entries(
  import.meta.glob<string>('@/assets/dishes/*.{webp,avif,jpg,jpeg,png}', { eager: true, import: 'default', query: '?url' }),
).sort(([a], [b]) => a.length - b.length || a.localeCompare(b))) { // the one without a number comes first
  const word = slug(path.split('/').at(-1)!.replace(/(-\d+)?\.\w+$/, ''))
  byDish.set(word, [...(byDish.get(word) ?? []), url])
}
const PHOTOS = [...byDish].sort(([a], [b]) => b.length - a.length) // the most exact name wins
// Kinds of dish that would otherwise borrow a photo with egg or meat in it, even for a vegetarian.
const KINDS: Record<string, string> = {
  biryani: 'veg-dum-biryani', 'fried-rice': 'schezwan-fried-rice', paneer: 'paneer-butter-masala',
}
/** The same dish always has the same photo. Ids on one menu are in a row, so its dishes rarely share one. */
export const photoOf = (name: string, id = '') => {
  const wanted = KINDS[slug(name)] ?? slug(name)
  // The second case lets the "Dosa" picture use "masala-dosa.webp", the plainest name that fits.
  const photos = (PHOTOS.find(([word]) => wanted.includes(word)) ?? PHOTOS.findLast(([word]) => word.includes(wanted)))?.[1]
  return photos?.[Number(id.replace(/\D/g, '')) % photos.length]
}

type Kind =
  | 'curry' | 'rice' | 'noodles' | 'dosa' | 'rounds' | 'bread' | 'buns' | 'roll' | 'squares'
  | 'salad' | 'thali' | 'fish' | 'chaat'
interface Look { kind: Kind; bg: string; main: string; bits?: string; extra?: string; count?: number; hole?: boolean }

const MANGO = '#ffd15c', PEACH = '#ffdcab', LEAF = '#dfe6ad', HONEY = '#ffe7a3', WHITE = '#fffaf0'
const HERB = '#4f8a2f'

// Matched against the dish's name in this order, so longer names come first.
const LOOKS: [string, Look][] = [
  ['mysore masala dosa', { kind: 'dosa', bg: MANGO, main: '#d9731f', bits: '#c23b16' }],
  ['dosa', { kind: 'dosa', bg: HONEY, main: '#e59a35', bits: '#d99a22' }],
  ['idli', { kind: 'rounds', bg: PEACH, main: '#fffdf4', count: 3, extra: '#d9731f' }],
  ['medu vada', { kind: 'rounds', bg: MANGO, main: '#c9792b', count: 3, hole: true, extra: '#fffdf4' }],
  ['upma', { kind: 'rice', bg: HONEY, main: '#f6dc9a', bits: HERB, extra: '#b5651d' }],
  ['lemon rice', { kind: 'rice', bg: LEAF, main: '#ffd94f', bits: '#b5651d', extra: HERB }],
  ['jeera rice', { kind: 'rice', bg: MANGO, main: '#fffdf4', bits: '#7a4a22', extra: HERB }],
  ['egg fried rice', { kind: 'rice', bg: PEACH, main: '#f3cf86', bits: '#ffdf4a', extra: HERB }],
  ['schezwan', { kind: 'rice', bg: HONEY, main: '#ea8a3c', bits: '#c23b16', extra: HERB }],
  ['chicken biryani', { kind: 'rice', bg: MANGO, main: '#f7c65b', bits: '#a9531c', extra: HERB }],
  ['mutton biryani', { kind: 'rice', bg: PEACH, main: '#f0b84d', bits: '#7a3514', extra: HERB }],
  ['paneer biryani', { kind: 'rice', bg: LEAF, main: '#f7c65b', bits: '#fff6df', extra: HERB }],
  ['egg biryani', { kind: 'rice', bg: HONEY, main: '#f7b94d', bits: '#fffdf4', extra: '#ffb81f' }],
  ['biryani', { kind: 'rice', bg: MANGO, main: '#f9cf6a', bits: HERB, extra: '#d9731f' }],
  ['khichdi', { kind: 'curry', bg: LEAF, main: '#f2c14e', bits: '#e0a030', extra: HERB }],
  ['noodles', { kind: 'noodles', bg: MANGO, main: '#e9a53f', bits: HERB, extra: '#d9571f' }],
  ['manchurian', { kind: 'rounds', bg: HONEY, main: '#8f3f17', count: 6, extra: HERB }],
  ['kung pao', { kind: 'curry', bg: PEACH, main: '#a8431a', bits: '#e0a45e', extra: '#5d9a37' }],
  ['chilli paneer', { kind: 'curry', bg: LEAF, main: '#c9561f', bits: '#fff3d6', extra: '#5d9a37' }],
  ['paneer tikka salad', { kind: 'salad', bg: MANGO, main: '#8bb84a', bits: '#ef9a3c', extra: '#fff3d6' }],
  ['kadai paneer', { kind: 'curry', bg: MANGO, main: '#c45a1c', bits: '#fff3d6', extra: '#5d9a37' }],
  ['fried rice', { kind: 'rice', bg: HONEY, main: '#ea8a3c', bits: '#c23b16', extra: HERB }],
  ['paneer butter', { kind: 'curry', bg: LEAF, main: '#ee7f2b', bits: '#fff3d6', extra: WHITE }],
  ['butter chicken', { kind: 'curry', bg: HONEY, main: '#ea6c22', bits: '#b8561d', extra: WHITE }],
  ['dal makhani', { kind: 'curry', bg: PEACH, main: '#7a3a1c', bits: '#5c2811', extra: WHITE }],
  ['rogan josh', { kind: 'curry', bg: MANGO, main: '#a5351a', bits: '#6d2a12', extra: HERB }],
  ['chettinad', { kind: 'curry', bg: HONEY, main: '#8d4318', bits: '#c9792b', extra: HERB }],
  ['chole bhature', { kind: 'bread', bg: LEAF, main: '#eeb04c', bits: '#a8561d' }],
  ['paratha', { kind: 'bread', bg: PEACH, main: '#e3a857', bits: '#fff6df' }],
  ['pani puri', { kind: 'rounds', bg: LEAF, main: '#e6a441', count: 6, hole: true, extra: '#7c9d36' }],
  ['pav bhaji', { kind: 'buns', bg: MANGO, main: '#e0913a', bits: '#d1551d' }],
  ['vada pav', { kind: 'buns', bg: HONEY, main: '#e6a441', bits: '#ffcf4a' }],
  ['dabeli', { kind: 'buns', bg: PEACH, main: '#d98430', bits: '#a8431a' }],
  ['bhel', { kind: 'chaat', bg: MANGO, main: '#f3cf86', bits: '#c9561f', extra: HERB }],
  ['sprouts', { kind: 'chaat', bg: PEACH, main: '#b6cc62', bits: '#e0762b', extra: '#fff6df' }],
  ['kathi roll', { kind: 'roll', bg: LEAF, main: '#ecb765', bits: '#a9531c' }],
  ['quinoa', { kind: 'salad', bg: HONEY, main: '#a8c65a', bits: '#e0762b', extra: '#f6e3b4' }],
  ['grilled chicken', { kind: 'salad', bg: PEACH, main: '#93bb4d', bits: '#b8641f', extra: '#fffdf4' }],
  ['thali', { kind: 'thali', bg: MANGO, main: '#fffdf4', bits: '#e0762b', extra: '#93bb4d' }],
  ['salad', { kind: 'salad', bg: HONEY, main: '#a8c65a', bits: '#e0762b', extra: '#f6e3b4' }],
  ['fish', { kind: 'fish', bg: LEAF, main: '#d97f2a', bits: '#ffe25a' }],
  ['prawn', { kind: 'curry', bg: MANGO, main: '#e5802c', bits: '#ffb48a', extra: HERB }],
  ['crab', { kind: 'curry', bg: PEACH, main: '#c65c20', bits: '#f0935a', extra: HERB }],
  ['gulab jamun', { kind: 'rounds', bg: HONEY, main: '#8f4318', count: 4, extra: '#ffcf6b' }],
  ['rasmalai', { kind: 'rounds', bg: PEACH, main: '#fff1b8', count: 4, extra: HERB }],
  ['brownie', { kind: 'squares', bg: PEACH, main: '#5c2811', bits: '#8a4a26' }],
  ['chikki', { kind: 'squares', bg: LEAF, main: '#d1882e', bits: '#f3d08c' }],
  ['custard', { kind: 'chaat', bg: LEAF, main: '#ffe28a', bits: '#f28c28', extra: '#7fae3f' }],
]
const PLAIN: Look = { kind: 'curry', bg: MANGO, main: '#e5802c', bits: '#fff3d6', extra: HERB }

const lookOf = (name: string) => LOOKS.find(([word]) => name.toLowerCase().includes(word))?.[1] ?? PLAIN

/** Points spread evenly over a disc, always the same ones. */
const spread = (count: number, radius: number, turn = 0) =>
  Array.from({ length: count }, (_, i) => {
    const angle = i * 2.39996 + turn, distance = radius * Math.sqrt((i + 0.5) / count)
    return { x: 80 + Math.cos(angle) * distance, y: 52 + Math.sin(angle) * distance, turn: (i * 67) % 180 }
  })
const ring = (count: number, radius: number) =>
  Array.from({ length: count }, (_, i) => {
    const angle = (i / count) * Math.PI * 2 - Math.PI / 2
    return { x: 80 + Math.cos(angle) * radius, y: 52 + Math.sin(angle) * radius }
  })

const Plate = ({ color = WHITE, r = 40 }) => (
  <>
    <ellipse cx="82" cy="58" rx={r + 1} ry={r - 1} fill="#7a3a0c" opacity=".16" />
    <circle cx="80" cy="52" r={r} fill={color} />
    <circle cx="80" cy="52" r={r - 5} fill="#7a3a0c" opacity=".07" />
  </>
)
const Leaf = ({ x, y, turn = 0, color = HERB }: { x: number; y: number; turn?: number; color?: string }) => (
  <path d="M0 0C3-5 9-5 12 0 9 5 3 5 0 0Z" fill={color} transform={`translate(${x} ${y}) rotate(${turn})`} />
)

function Food({ look: { kind, main, bits = WHITE, extra = HERB, count = 4, hole } }: { look: Look }): ReactNode {
  switch (kind) {
    case 'curry':
      return (
        <>
          <Plate color="#9a4f1d" />
          <circle cx="80" cy="52" r="33" fill={main} />
          <path d="M53 44a30 30 0 0 1 42-19" fill="none" stroke="#fff" strokeWidth="3" strokeLinecap="round" opacity=".3" />
          {extra === WHITE && <path d="M62 52c4-14 30-14 32 0s-22 14-22 3 14-9 13-1" fill="none" stroke={WHITE} strokeWidth="3.2" strokeLinecap="round" />}
          {spread(7, 24).map((p, i) => <rect key={i} x={p.x - 5.5} y={p.y - 4.5} width="11" height="9" rx="3" fill={bits} transform={`rotate(${p.turn} ${p.x} ${p.y})`} />)}
          {extra !== WHITE && spread(5, 25, 2).map((p, i) => <Leaf key={i} {...p} color={extra} />)}
          <Leaf x={76} y={52} turn={-30} /><Leaf x={81} y={53} turn={40} />
        </>
      )
    case 'rice':
      return (
        <>
          <Plate />
          <circle cx="80" cy="52" r="31" fill={main} />
          {spread(46, 30).map((p, i) => <rect key={i} x={p.x - 3.4} y={p.y - 1.1} width="6.800" height="2.200" rx="1.1" fill={i % 3 ? '#fff' : '#8a4a10'} opacity={i % 3 ? 0.65 : 0.22} transform={`rotate(${p.turn} ${p.x} ${p.y})`} />)}
          {spread(6, 22, 1).map((p, i) => <ellipse key={i} cx={p.x} cy={p.y} rx="5.500" ry="4" fill={bits} transform={`rotate(${p.turn} ${p.x} ${p.y})`} />)}
          {spread(5, 24, 3).map((p, i) => <Leaf key={i} {...p} color={extra} />)}
        </>
      )
    case 'noodles':
      return (
        <>
          <Plate color="#9a4f1d" />
          <circle cx="80" cy="52" r="33" fill="#c97a24" />
          {[30, 25, 20, 15, 10, 5].map((r, i) => <ellipse key={r} cx={80 + (i % 2 ? 2 : -1)} cy={52 + (i % 2 ? -1 : 1)} rx={r} ry={r * 0.86} fill="none" stroke={i % 2 ? '#f6c566' : main} strokeWidth="3.600" transform={`rotate(${i * 34} 80 52)`} />)}
          {spread(7, 24, 1).map((p, i) => <rect key={i} x={p.x - 5} y={p.y - 1.5} width="10" height="3" rx="1.5" fill={i % 2 ? bits : extra} transform={`rotate(${p.turn} ${p.x} ${p.y})`} />)}
          <path d="m96 38 44-30M101 42l44-26" stroke="#7a3a0c" strokeWidth="3" strokeLinecap="round" />
        </>
      )
    case 'dosa':
      return (
        <>
          <ellipse cx="82" cy="60" rx="62" ry="33" fill="#7a3a0c" opacity=".16" />
          <ellipse cx="80" cy="54" rx="62" ry="33" fill={WHITE} />
          <path d="M31 50 118 27c6-1 10 11 4 14L40 69c-9 2-15-15-9-19Z" fill={main} />
          <path d="M34 55 119 31M38 62l83-26" stroke="#fff" strokeWidth="2" opacity=".35" strokeLinecap="round" />
          {[['#fffdf4', 72], [bits, 92], ['#7c9d36', 112]].map(([color, x], i) => (
            <g key={x}><circle cx={x} cy={71 - i * 5} r="9.500" fill="#9a4f1d" /><circle cx={x} cy={71 - i * 5} r="7" fill={color as string} /></g>
          ))}
        </>
      )
    case 'rounds':
      return (
        <>
          <Plate />
          {ring(count, count > 4 ? 22 : 17).map((p, i) => (
            <g key={i}>
              <circle cx={p.x + 1} cy={p.y + 2} r={count > 4 ? 10 : 14} fill="#7a3a0c" opacity=".25" />
              <circle cx={p.x} cy={p.y} r={count > 4 ? 10 : 14} fill={main} />
              {hole && <circle cx={p.x} cy={p.y} r={count > 4 ? 5 : 4.5} fill={extra} />}
              <path d={`M${p.x - 7} ${p.y - 3}a8 8 0 0 1 7-5`} fill="none" stroke="#fff" strokeWidth="2.200" strokeLinecap="round" opacity=".5" />
              {!hole && <Leaf x={p.x - 3} y={p.y} turn={i * 50} color={extra} />}
            </g>
          ))}
        </>
      )
    case 'bread':
      return (
        <>
          <Plate r={42} />
          <circle cx="70" cy="48" r="26" fill={main} />
          <path d="M50 40c12-14 30-14 40 0" fill="none" stroke="#fff" strokeWidth="3" opacity=".4" strokeLinecap="round" />
          {spread(9, 20).map((p, i) => <circle key={i} cx={p.x - 10} cy={p.y - 4} r={1.5 + (i % 3)} fill="#a8561d" opacity=".55" />)}
          <circle cx="100" cy="68" r="15" fill="#9a4f1d" /><circle cx="100" cy="68" r="11.500" fill={bits} />
          <Leaf x={95} y={68} turn={-20} />
        </>
      )
    case 'buns':
      return (
        <>
          <Plate r={42} />
          {[[62, 50], [97, 54]].map(([x, y]) => (
            <g key={x}>
              <rect x={x - 17} y={y - 4} width="34" height="16" rx="7" fill="#c9792b" />
              <rect x={x - 19} y={y - 3} width="38" height="8" rx="4" fill={bits} />
              <path d={`M${x - 18} ${y - 2}c0-24 36-24 36 0Z`} fill={main} />
              <path d={`M${x - 10} ${y - 13}q5-5 12-4`} stroke="#fff" strokeWidth="2.500" fill="none" strokeLinecap="round" opacity=".6" />
            </g>
          ))}
          <Leaf x={74} y={76} turn={-20} /><Leaf x={82} y={78} turn={30} />
        </>
      )
    case 'roll':
      return (
        <>
          <Plate r={42} />
          {[-10, 14].map((y) => (
            <g key={y} transform={`rotate(-22 80 52) translate(0 ${y})`}>
              <rect x="44" y="40" width="70" height="19" rx="9.500" fill={main} />
              <rect x="44" y="40" width="30" height="19" rx="6" fill={WHITE} />
              <path d="M52 40v19M60 40v19" stroke="#f58a0b" strokeWidth="2" />
              <ellipse cx="111" cy="49.500" rx="5" ry="9" fill={bits} /><circle cx="111" cy="46" r="2" fill={HERB} />
            </g>
          ))}
        </>
      )
    case 'squares':
      return (
        <>
          <Plate r={42} />
          {[[60, 38], [84, 42], [70, 62]].map(([x, y], i) => (
            <g key={i} transform={`rotate(${i * 14 - 12} ${x} ${y})`}>
              <rect x={x - 11} y={y - 7} width="26" height="24" rx="4" fill="#7a3a0c" opacity=".3" />
              <rect x={x - 12} y={y - 10} width="26" height="24" rx="4" fill={main} />
              {[[-6, -4], [2, -1], [7, 6], [-3, 7], [8, -5]].map(([dx, dy], n) => <ellipse key={n} cx={x + dx} cy={y + dy} rx="3" ry="2.200" fill={bits} />)}
            </g>
          ))}
        </>
      )
    case 'salad':
      return (
        <>
          <Plate color="#9a4f1d" />
          <circle cx="80" cy="52" r="33" fill={extra} />
          <path d="M80 52V19a33 33 0 0 1 28 50Z" fill={main} />
          <path d="M80 52 52 69a33 33 0 0 1 28-50Z" fill="#fff" opacity=".35" />
          {spread(6, 13).map((p, i) => <rect key={i} x={p.x - 20} y={p.y - 14} width="11" height="9" rx="3" fill={bits} transform={`rotate(${p.turn} ${p.x - 14} ${p.y - 9})`} />)}
          {spread(6, 12, 1).map((p, i) => <Leaf key={i} x={p.x + 10} y={p.y - 8} turn={p.turn} />)}
          {[66, 78, 90].map((x) => <g key={x}><circle cx={x} cy="75" r="6" fill="#e8622a" /><circle cx={x} cy="75" r="3.600" fill="#f79a5c" /></g>)}
        </>
      )
    case 'thali':
      return (
        <>
          <Plate color="#d9b27a" r={43} />
          <circle cx="80" cy="54" r="14" fill={main} />
          {spread(14, 12).map((p, i) => <rect key={i} x={p.x - 3} y={p.y + 1} width="5" height="2" rx="1" fill="#d9b27a" transform={`rotate(${p.turn} ${p.x} ${p.y})`} />)}
          {ring(6, 28).map((p, i) => <g key={i}><circle cx={p.x} cy={p.y} r="10" fill="#9a4f1d" /><circle cx={p.x} cy={p.y} r="7.600" fill={[bits, extra, '#ffd94f', '#a8431a', '#fffdf4', '#c97a24'][i]} /></g>)}
        </>
      )
    case 'fish':
      return (
        <>
          <Plate r={42} />
          {[[38, -8], [62, 6]].map(([y, turn]) => (
            <g key={y} transform={`rotate(${turn} 76 ${y})`}>
              <path d={`M46 ${y}c14-15 40-13 50 0l14-9c-2 6-2 12 0 18l-14-9c-10 13-36 15-50 0Z`} fill={main} />
              <path d={`M62 ${y - 7}l5 14M72 ${y - 8}l5 15M82 ${y - 7}l4 12`} stroke="#8d4318" strokeWidth="2.200" strokeLinecap="round" />
              <circle cx="54" cy={y - 2} r="1.8" fill="#3a1508" />
            </g>
          ))}
          <circle cx="108" cy="72" r="8" fill={bits} /><circle cx="108" cy="72" r="5.500" fill="#fff6b0" /><Leaf x={50} y={80} turn={-20} />
        </>
      )
    case 'chaat':
      return (
        <>
          <Plate color="#9a4f1d" />
          <circle cx="80" cy="52" r="33" fill={main} />
          {spread(26, 29).map((p, i) => <circle key={i} cx={p.x} cy={p.y} r={2.6 + (i % 3)} fill={[bits, '#fff6df', extra][i % 3]} />)}
          <Leaf x={74} y={50} turn={-30} /><Leaf x={81} y={52} turn={30} />
        </>
      )
  }
}

/** Decorative: the dish's name is always beside it. Without an id, it is the first photo of that kind of dish. */
export function DishArt({ name, id, className }: { name: string; id?: string; className?: string }) {
  const photo = photoOf(name, id)
  if (photo) return <img src={photo} alt="" loading="lazy" className={cn('block w-full object-cover', className)} />
  const look = lookOf(name)
  return (
    <svg viewBox="0 0 160 104" preserveAspectRatio="xMidYMid slice" aria-hidden className={cn('block w-full', className)} style={{ background: look.bg }}>
      <circle cx="80" cy="52" r="62" fill="#fff" opacity=".26" />
      <Food look={look} />
    </svg>
  )
}
