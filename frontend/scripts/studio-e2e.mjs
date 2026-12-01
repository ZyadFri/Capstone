import {chromium} from 'playwright'
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {mkdtempSync,mkdirSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'

const dir=mkdtempSync(join(tmpdir(),'promptly-studio-'))
const backend=spawn('python',['-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8001'],{
  cwd:'../backend',stdio:'inherit',env:{...process.env,DATABASE_URL:'sqlite:///'+join(dir,'test.db'),
  SECRET_KEY:'ci-studio-only-signing-key-not-for-production',OPENAI_API_KEY:'',APP_ENV:'development'}
})
const frontend=spawn(process.execPath,['node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5174','--strictPort'],{
  stdio:'inherit',env:{...process.env,VITE_PROXY_TARGET:'http://127.0.0.1:8001'}
})
async function ready(url){
  for(let i=0;i<100;i++){try{if((await fetch(url)).ok)return}catch{};await new Promise(r=>setTimeout(r,300))}
  throw Error('Server did not become ready: '+url)
}
let browser
try {
  await Promise.all([ready('http://127.0.0.1:8001/api/health'),ready('http://127.0.0.1:5174/api/health')])
  browser=await chromium.launch({headless:true})
  const page=await browser.newPage({viewport:{width:1440,height:980},acceptDownloads:true})
  const errors=[];page.on('pageerror',e=>errors.push(e.message))
  const url='http://127.0.0.1:5174'
  mkdirSync('visual-output',{recursive:true})
  // Direct workspace navigation survives registration, then uses real API.
  await page.goto(url+'/workflow')
  await page.getByRole('heading',{name:'Log in'}).waitFor()
  await page.getByRole('link',{name:'Create one'}).click()
  await page.getByLabel('Full name',{exact:true}).fill('Studio Tester')
  await page.getByLabel('Email address',{exact:true}).fill('studio-e2e@example.com')
  await page.getByLabel('Password',{exact:true}).fill('example-password-123')
  await page.getByLabel('Confirm password',{exact:true}).fill('example-password-123')
  await page.getByRole('button',{name:'Create account'}).click()
  await page.getByRole('heading',{name:'Workflow Studio'}).waitFor()
  await page.getByRole('button',{name:'Validate & save plan'}).waitFor()
  await page.getByRole('button',{name:'Validate & save plan'}).click({timeout:15000})
  await page.getByRole('button',{name:'Approve 5.4 credits'}).waitFor()
  await page.getByRole('button',{name:'Approve 5.4 credits'}).click()
  await page.getByRole('button',{name:'Run remaining nodes'}).click()
  await page.getByText('Plan completed',{exact:true}).waitFor({timeout:30000})
  assert.equal(await page.getByRole('link',{name:'Open full result'}).count(),4)
  const planId=new URL(page.url()).searchParams.get('plan')
  assert(planId)
  await page.screenshot({path:'visual-output/workflow-completed.png',fullPage:true})
  // Reload and prove the completed plan is saved with no repeated charge.
  await page.reload()
  await page.getByText('Plan completed',{exact:true}).waitFor()
  assert.equal(await page.getByRole('link',{name:'Open full result'}).count(),4)
  await page.getByRole('link',{name:'Open full result'}).last().click()
  await page.getByRole('button',{name:'Download document.pdf'}).waitFor()
  const dl=page.waitForEvent('download')
  await page.getByRole('button',{name:'Download document.pdf'}).click()
  assert.equal((await dl).suggestedFilename(),'document.pdf')
  await page.getByRole('link',{name:'Back to studio plan'}).first().click()
  await page.getByText('Plan completed',{exact:true}).waitFor()
  assert.equal(new URL(page.url()).searchParams.get('plan'),planId)

  // Same real text input, separate outputs and independent user feedback.
  await page.getByRole('link',{name:'Agent Arena',exact:true}).click()
  await page.getByRole('heading',{name:'Agent Arena'}).waitFor()
  await page.getByRole('button',{name:'Prepare comparison'}).click({timeout:15000})
  await page.getByRole('button',{name:'Approve 2.9 credits'}).click()
  await page.getByRole('button',{name:'Run remaining nodes'}).click()
  await page.getByText('Plan completed',{exact:true}).waitFor({timeout:30000})
  await page.getByRole('button',{name:'Signal Summary rate 5 out of 5'}).click()
  await page.getByText('5/5',{exact:true}).waitFor()
  await page.getByRole('button',{name:'Compact Summary rate 3 out of 5'}).click()
  await page.getByText('3/5',{exact:true}).waitFor()
  await page.screenshot({path:'visual-output/arena-completed.png',fullPage:true})
  const token=await page.evaluate(()=>JSON.parse(localStorage.getItem('promptly-auth')).state.token)
  const headers={Authorization:'Bearer '+token}
  const wallet=await (await page.request.get(url+'/api/marketplace/wallet',{headers})).json()
  assert.equal(wallet.balance,191.7)
  const stats=await (await page.request.get(url+'/api/marketplace/learning',{headers})).json()
  assert.equal(stats.attempts,6);assert.equal(stats.ratings,2);assert.equal(stats.updates,2)

  // Actual server-computed frontier under a restrictive budget.
  await page.getByRole('link',{name:'Optimization Lab',exact:true}).click()
  await page.getByRole('heading',{name:'Optimization Lab'}).waitFor()
  await page.getByRole('table').waitFor()
  await page.getByLabel('Maximum listed price').fill('1.2')
  const calculation=page.waitForResponse(r=>r.url().includes('/api/studio/optimization?')&&new URL(r.url()).searchParams.get('budget')==='1.2'&&r.ok())
  await page.getByRole('button',{name:'Compute Pareto frontier'}).click()
  const computed=await (await calculation).json()
  assert.equal(computed.candidates.length,1)
  await page.getByText(/Last calculation: .*budget 1\.2 cr/).waitFor()
  await page.getByText('Preference-based choice: Compact Summary',{exact:true}).waitFor()
  const table=page.getByRole('table')
  assert.equal(await table.getByRole('row').count(),2)
  assert.match(await table.textContent(),/Pareto-optimal/)
  await page.screenshot({path:'visual-output/optimization.png',fullPage:true})
  await page.setViewportSize({width:390,height:844})
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'No mobile horizontal overflow')
  await page.getByRole('button',{name:'Open workspace navigation'}).click()
  await page.getByRole('navigation',{name:'Workspace navigation'}).getByRole('link',{name:'Workflow Studio'}).click()
  await page.getByRole('heading',{name:'Workflow Studio'}).waitFor()
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'No mobile workflow overflow')
  await page.screenshot({path:'visual-output/workflow-mobile.png',fullPage:true})
  assert.deepEqual(errors,[])
  console.log('REAL STUDIO E2E PASSED: registration, approved DAG, PDF artifact, saved plan, Arena ratings, 191.7 credits, 6 attempts, Pareto constraint and mobile navigation.')
} finally {
  await browser?.close()
  frontend.kill();backend.kill()
  // The database is unique to this test; no user data is touched.
  rmSync(dir,{recursive:true,force:true})
}
