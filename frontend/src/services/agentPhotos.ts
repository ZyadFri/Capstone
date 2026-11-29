// Real stock photographs from Pexels (source linked on every card).
const ids: Record<string, number> = {
  "paper-dataset": 10041250,
  "signal-summary": 8547748,
  "compact-summary": 5708212,
  "polyglot": 6325923,
  "data-scout": 34804005,
  "vision-scan": 19559803,
  "pdf-studio": 34862446,
  "pixel-forge": 30986853,
  "data-clean": 34803966,
  "chart-craft": 34804005,
  "file-convert": 34804003,
  "code-check": 36496927,
  "qr-studio": 37045294,
  "voice-flow": 11449473,
  "math-solver": 6931032,
  "text-insight": 8572602,
  "doc-forge": 12911765,
  "unit-convert": 7651918,
  "data-mask": 6424590,
  "archive-pro": 10041250,
  "background-erase": 19969195,
  "audio-script": 10933702,
  "object-vision": 34010691,
  "sentiment-ai": 5257359,
  "deep-summary": 8547748,
  "smart-clean": 37085304,
  "fast-ocr": 16603873,
  "smart-ocr": 20762578
}
export function agentPhoto(id: string) {
  const photo = ids[id] || 10041250
  return {url: `https://images.pexels.com/photos/${photo}/pexels-photo-${photo}.jpeg?auto=compress&cs=tinysrgb&w=800`, source: `https://www.pexels.com/photo/${photo}/`}
}
