import type { ReactNode } from 'react'

type Field = { key:string; label:string; choices?:string[]; placeholder?:string }
const fields: Record<string,Field[]> = {
  pdf_split:[{key:'start',label:'First page',placeholder:'1'},{key:'end',label:'Last page (blank = last)',placeholder:'Last page'}],
  image_resize:[{key:'width',label:'Maximum width (px)',placeholder:'800'},{key:'height',label:'Maximum height (px)',placeholder:'800'},{key:'format',label:'Output format',choices:['PNG','JPEG','WEBP']}],
  image_compress:[{key:'format',label:'Output format',choices:['JPEG','WEBP','PNG']},{key:'quality',label:'JPEG/WebP quality (10–100)',placeholder:'75'}],
  image_convert:[{key:'format',label:'Output format',choices:['PNG','JPEG','WEBP']}],
  clean_csv:[{key:'missing',label:'Missing values',choices:['keep','drop','impute']}],
  chart_csv:[{key:'chart',label:'Chart type',choices:['bar','line','scatter','histogram']},{key:'x',label:'X column (optional)',placeholder:'First column'},{key:'y',label:'Numeric Y column (optional)',placeholder:'First numeric column'},{key:'title',label:'Chart title',placeholder:'Auto'}],
  convert_table:[{key:'format',label:'Output format',choices:['JSON','CSV','XLSX']}],
  math:[{key:'operation',label:'Math operation',choices:['evaluate','solve','derivative','integral']}],
  make_document:[{key:'format',label:'Document format',choices:['DOCX','PDF']},{key:'title',label:'Document title',placeholder:'Document'}],
  review_uiux:[{key:'brief',label:'Review focus (optional)',placeholder:'Checkout usability and WCAG accessibility'}],
  plan_meals:[{key:'ingredients',label:'Ingredients or recipe theme (optional)',placeholder:'chickpeas, tomatoes, rice'}],
}
export function UtilityOptions({capability,agentId,values,onChange}:{capability:string;agentId:string;values:Record<string,string>;onChange:(next:Record<string,string>)=>void}){
  const list=fields[capability]||[]
  if(!list.length)return null
  return <div className="grid gap-3 rounded-xl border border-[#e8dce0] bg-[#fcfafb] p-4 sm:grid-cols-2"><h3 className="text-sm font-semibold sm:col-span-2">Execution options</h3>{list.map(field=><label key={field.key} className="space-y-1 text-xs font-semibold text-slate-600"><span>{field.label}</span>{field.choices?<select className="w-full rounded-lg border bg-white p-2 text-sm" value={values[field.key]||''} onChange={e=>onChange({...values,[field.key]:e.target.value})}><option value="">Default ({capability==='clean_csv'&&agentId==='smart-clean'?'impute':field.choices[0]})</option>{field.choices.map(c=><option key={c}>{c}</option>)}</select>:<input className="w-full rounded-lg border bg-white p-2 text-sm" value={values[field.key]||''} placeholder={field.placeholder} onChange={e=>onChange({...values,[field.key]:e.target.value})}/>}</label>)}</div>
}
export const fileAccept: Record<string,string> = {pdf:'.pdf',csv:'.csv',table:'.csv,.json,.xlsx',image:'.png,.jpg,.jpeg,.webp',audio:'.wav,.mp3,.m4a,.flac,.ogg',zip:'.zip',file:''}
export const hints: Record<string,string> = {math:'Use x^2=4 for equations, x^3 for derivatives/integrals, or 2+3 for arithmetic. Select the operation below.',unit_convert:'Example: 10 km to miles',qr_code:'Enter the exact URL or text to encode.',check_code:'Paste Python source code. It will only be checked, never executed.',generate_code_project:'Describe the project, language, constraints and expected behavior. Code is generated and reviewed but never executed.',audit_seo:'Include one public HTTP or HTTPS webpage URL. Local, private and oversized resources are blocked.',analyze_competitors:'Include company names and, when useful, their public website URLs.',pdf_merge:'Upload a ZIP archive containing only PDFs, in the desired order.',make_document:'Paste the text you want to put in the document.',ocr:'Upload an image containing English text.',review_uiux:'Upload a clear interface screenshot. Add an optional review focus below.'}
type Artifact={name:string;mime:string;base64:string}
function dataUrl(file:Artifact){return 'data:'+file.mime+';base64,'+file.base64}
function download(file:Artifact){
  const raw=atob(file.base64);const bytes=new Uint8Array(raw.length);for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i)
  const url=URL.createObjectURL(new Blob([bytes],{type:file.mime}));const a=document.createElement('a');a.href=url;a.download=file.name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
export function Artifacts({files}:{files?:Artifact[]}){
  if(!files?.length)return null
  return <div className="space-y-4"><h3 className="font-semibold">Generated files</h3>{files.map((file,i)=><div key={i} className="rounded-xl border border-[#e8dce0] p-4">{['image/png','image/jpeg','image/webp'].includes(file.mime)&&<img src={dataUrl(file)} alt={file.name} className="mb-3 max-h-[460px] max-w-full rounded-lg object-contain"/>}{file.mime==='audio/wav'&&<audio className="mb-3 w-full" controls src={dataUrl(file)}/>}<button type="button" className="rounded-lg border px-4 py-2 text-sm font-semibold text-[#8b1730]" onClick={()=>download(file)}>Download {file.name}</button></div>)}</div>
}
