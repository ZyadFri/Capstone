import { chromium } from 'playwright'
import assert from 'node:assert/strict'
import { spawn, execFileSync } from 'node:child_process'
import { mkdirSync, readFileSync } from 'node:fs'

const agents=JSON.parse(execFileSync('python3',['-c',`
import ast,json
tree=ast.parse(open('../backend/app/services/agent_orchestrator.py').read())
registry=next(n.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='REGISTRY' for t in n.targets))
agents=[]
for c in registry.elts:
    v=[ast.literal_eval(a) for a in c.args]
    i,name,desc,caps,accepts,produces,price,quality,latency,accent,*category=v
    available=i not in {'vision-scan','fast-ocr','smart-ocr','background-erase','audio-script','object-vision'}
    agents.append(dict(id=i,name=name,description=desc,capabilities=caps,accepts=accepts,produces=produces,credit_cost=price/10,quality_estimate=quality,latency=f'~{latency} sec',accent=accent,category=category[0] if category else 'documents',available=available,setup=None if available else 'Install the optional local engine.',trial_available=True))
print(json.dumps(agents))
`],{encoding:'utf8'}))
const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5173','--strictPort'],{stdio:'inherit'})
let browser
try {
  for(let i=0;i<60;i++){try{if((await fetch('http://127.0.0.1:5173')).ok)break}catch{};await new Promise(r=>setTimeout(r,500))}
  browser=await chromium.launch({headless:true})
  const page=await browser.newPage({viewport:{width:1648,height:928},deviceScaleFactor:1})
  const user={id:1,email:'demo@example.com',full_name:'John',has_avatar:false}
  await page.route('**/api/**',route=>{
    const path=new URL(route.request().url()).pathname
    const payload=path.endsWith('/workspace')?{stats:{total_workflows:0,completed:0,in_progress:0,not_started:0,individual_runs:0,credits_spent:0,balance:198.6},history:[]}:path.endsWith('/auth/me')?user:path.endsWith('/marketplace/wallet')?{balance:198.6,initial_balance:200}:(path.endsWith('/marketplace/agents')||path.endsWith('/marketplace/catalog'))?agents:null
    return route.fulfill({status:payload?200:404,contentType:'application/json',body:JSON.stringify(payload||{})})
  })
  const errors=[]
  const whiteShell=async()=>{for(const selector of ['.workspace-main','.workspace-navbar-inner']){assert.equal(await page.locator(selector).evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(255, 255, 255)',selector+' should be white')} }
  page.on('pageerror',e=>errors.push(e.message))
  await page.goto('http://127.0.0.1:5173/')
  await page.getByRole('heading',{name:'Your marketplace for AI agents'}).waitFor()
  await page.getByTestId('landing-agent').first().waitFor()
  assert.equal(await page.locator('.landing-page').evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(255, 255, 255)')
  assert.equal(await page.getByTestId('landing-agent').count(),4)
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'No homepage desktop overflow')
  mkdirSync('visual-output',{recursive:true})
  await page.screenshot({path:'visual-output/home-desktop.png',fullPage:true})
  await page.setViewportSize({width:390,height:844})
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'No homepage mobile overflow')
  await page.screenshot({path:'visual-output/home-mobile.png',fullPage:true})
  await page.setViewportSize({width:1648,height:928})
  await page.getByRole('link',{name:'Launch Orchestrator'}).first().click()
  await page.getByRole('heading',{name:'Log in'}).waitFor()
  assert.match(page.url(),/next=%2Fmarketplace/)
  await page.evaluate(user=>localStorage.setItem('promptly-auth',JSON.stringify({state:{token:'visual-test-token',user},version:0})),user)
  await page.goto('http://127.0.0.1:5173/')
  await page.getByRole('heading',{name:'My Workspace'}).waitFor()
  await page.getByRole('heading',{name:'No workflows yet'}).waitFor()
  await whiteShell()
  await page.getByRole('button',{name:'Search workspace'}).click()
  await page.getByLabel('Global search').fill('CodeCheck')
  await page.getByRole('dialog').getByRole('button',{name:/CodeCheck/}).click()
  await page.getByLabel('Search agents').waitFor()
  assert.equal(await page.getByLabel('Search agents').inputValue(),'CodeCheck')
  await page.getByRole('link',{name:'Promptly home'}).click()
  await page.getByRole('heading',{name:'My Workspace'}).waitFor()
  await page.getByRole('button',{name:'Recent activity'}).click()
  await page.getByText('No activity yet.',{exact:true}).waitFor()
  await page.keyboard.press('Escape')
  await page.screenshot({path:'visual-output/workspace-empty.png',fullPage:true})
  await page.getByRole('link',{name:'New workflow',exact:true}).first().click()
  await page.getByLabel('Your request').waitFor()
  await whiteShell()
  await page.screenshot({path:'visual-output/orchestrator-neutral.png',fullPage:true})
  await page.getByRole('link',{name:'Promptly home'}).click()
  await page.getByRole('heading',{name:'My Workspace'}).waitFor()
  await page.getByRole('link',{name:'Explore agents'}).click()

  await page.getByRole('heading',{name:'Agent registry'}).waitFor()
  await page.getByTestId('registry-card').first().waitFor()
  await whiteShell()
  assert.equal(await page.locator('.registry-card').first().evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(255, 255, 255)')
  await page.evaluate(()=>document.fonts.ready)
  await page.locator('.registry-photo img').first().evaluate(img=>img.decode().catch(()=>{}))
  await page.waitForTimeout(1200)
  assert.equal(await page.getByTestId('registry-card').count(),agents.length)
  const cards=await page.getByTestId('registry-card').evaluateAll(nodes=>nodes.slice(0,6).map(n=>{const b=n.getBoundingClientRect();return {x:b.x,y:b.y,w:b.width,h:b.height,bottom:b.bottom}}))
  assert(Math.abs(cards[0].y-cards[1].y)<2&&Math.abs(cards[0].y-cards[2].y)<2,'Three desktop columns required')
  assert(cards[3].y>cards[0].y,'Registry must wrap into a second row')
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'No desktop horizontal overflow')
  mkdirSync('visual-output',{recursive:true})
  await page.screenshot({path:'visual-output/registry-desktop.png'})
  await page.screenshot({path:'visual-output/registry-desktop.jpg',type:'jpeg',quality:72})
  console.log('DESKTOP_LAYOUT '+JSON.stringify(cards))
  const preview=readFileSync('visual-output/registry-desktop.jpg').toString('base64')
  for(let i=0;i<preview.length;i+=3000)console.log('REGISTRY_PREVIEW '+preview.slice(i,i+3000))
  await page.getByRole('button',{name:'Code',exact:true}).click()
  assert(await page.getByTestId('registry-card').count()<agents.length)
  await page.getByRole('button',{name:'All',exact:true}).click()
  await page.getByRole('button',{name:'Save Paper to Dataset'}).click()
  await page.getByRole('button',{name:'Saved',exact:true}).click()
  assert.equal(await page.getByTestId('registry-card').count(),1)
  await page.getByRole('button',{name:'Saved',exact:true}).click()
  await page.getByRole('button',{name:'List view'}).click()
  assert.equal(await page.locator('.registry-list').count(),1)
  await page.getByRole('button',{name:'Grid view'}).click()
  await page.setViewportSize({width:390,height:844})
  await page.waitForTimeout(150)
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'No mobile horizontal overflow')
  await page.screenshot({path:'visual-output/registry-mobile.png'})
  await page.getByLabel('Search agents').fill('CodeCheck')
  assert.equal(await page.getByTestId('registry-card').count(),1)
  await page.getByRole('link',{name:'Use agent'}).click()
  await page.getByLabel('Your request').waitFor()
  assert.match(await page.getByLabel('Your request').inputValue(),/Python/)
  assert.deepEqual(errors,[])
  console.log('Desktop/mobile registry and interactive controls passed.')
} finally {
  await browser?.close()
  server.kill()
}
