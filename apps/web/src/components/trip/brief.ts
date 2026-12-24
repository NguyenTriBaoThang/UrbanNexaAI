/** Kinds of detail a trip request can carry. Each one has its own colour (`data-hue`) everywhere in the UI. */
export type BriefKind = 'days' | 'time' | 'budget' | 'people' | 'food' | 'culture' | 'nature' | 'night' | 'move'
export type BriefPart = { text: string; kind?: BriefKind }

export const BRIEF_HUE: Record<BriefKind, string> = {
  days: 'cobalt', time: 'gold', budget: 'green', people: 'plum', food: 'orange', culture: 'pink', nature: 'green', night: 'plum', move: 'teal',
}

// Alternatives inside a kind go longest first. The guards stop "2 người" matching inside a longer word.
const CLOCK = String.raw`\d{1,2}(?::\d{2}|h\d{0,2}| ?giờ(?: \d{2})?| ?[ap]m)`
const KINDS: Record<BriefKind, string> = {
  time: String.raw`(?:từ |from )?${CLOCK}(?: ?(?:đến|tới|to|-|–) ?${CLOCK})?|buổi sáng|buổi trưa|buổi chiều|sáng mai|chiều mai|morning|afternoon`,
  days: String.raw`\d+ ?(?:ngày|đêm|days?|nights?)|cuối tuần(?: này)?|ngày mai|hôm nay|this weekend|weekend|tomorrow|today`,
  budget: String.raw`\d+(?:[.,]\d+)* ?(?:triệu|nghìn|ngàn|million(?: vnd)?|m vnd|tr|k|đồng|₫|vnd)`,
  people: String.raw`\d+ ?(?:người|khách|people|persons?|adults?|guests?)|gia đình|trẻ nhỏ|trẻ em|family|kids|children`,
  food: String.raw`ẩm thực|ăn uống|món ăn|cà phê|cafe|café|coffee|food|phở|bánh mì|cơm tấm|hải sản|street food`,
  culture: String.raw`lịch sử|văn hóa|văn hoá|bảo tàng|kiến trúc|di tích|nghệ thuật|thủ công|history|culture|museums?|architecture|art|crafts?`,
  nature: String.raw`thiên nhiên|công viên|sông nước|ngoài trời|nature|parks?|outdoors?`,
  night: String.raw`về đêm|buổi tối|tối mai|nightlife|evening`,
  move: String.raw`xe máy|đi bộ|ô tô|taxi|xe buýt|metro|motorbike|motorcycle|walking|by car|on foot`,
}
const PATTERN = new RegExp(
  String.raw`(?<![\p{L}\p{N}])(?:` + Object.entries(KINDS).map(([kind, source]) => `(?<${kind}>${source})`).join('|') + String.raw`)(?![\p{L}\p{N}])`,
  'giu',
)

/** Splits a request into plain text and recognised details. Joining the parts gives the input back. */
export function readBrief(input: string): BriefPart[] {
  const parts: BriefPart[] = []
  let at = 0
  const text = input.normalize('NFC')
  for (const match of text.matchAll(PATTERN)) {
    if (match.index > at) parts.push({ text: text.slice(at, match.index) })
    const kind = Object.entries(match.groups!).find(([, value]) => value != null)![0] as BriefKind
    parts.push({ text: match[0], kind })
    at = match.index + match[0].length
  }
  if (at < text.length) parts.push({ text: text.slice(at) })
  return parts
}
