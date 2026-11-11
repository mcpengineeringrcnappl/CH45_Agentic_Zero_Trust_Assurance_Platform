import { chromium, expect as baseExpect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mkdir, readFile, writeFile, unlink } from 'node:fs/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root=process.env.IMPLEMENTATIONS_ROOT??resolve(fileURLToPath(new URL('../../../',import.meta.url)));
const expect=baseExpect.configure({timeout:30000});
const directory=resolve(root,process.argv[2]??'CH12_Diagnostic_Results_Context_Server');
const profile=JSON.parse(await readFile(resolve(directory,'profile.json'),'utf8'));
const base=process.env.BASE_URL??`http://127.0.0.1:${profile.ui_port}`;
const destination=resolve(directory,'docs/screenshots');
await mkdir(destination,{recursive:true});
const browser=await chromium.launch();
const context=await browser.newContext({viewport:{width:1440,height:1050},reducedMotion:'reduce'});
const page=await context.newPage();
const checks=[];const errors=[];const captures=[];
page.on('pageerror',error=>errors.push(error.message));
async function visit(path){await page.goto(base+path);await page.waitForLoadState('networkidle');}
async function capture(name,fullPage=true){await page.evaluate(()=>{window.scrollTo(0,0);return document.fonts.ready;});await page.screenshot({path:resolve(destination,name+'.png'),fullPage});captures.push(name+'.png');}
async function checked(name,callback){await callback();checks.push(name);}
async function call(path,actor='demo-operator',method='GET',body){const response=await fetch(base+path,{method,headers:{Authorization:`Bearer ${actor}`,'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()},body:body===undefined?undefined:JSON.stringify(body)});return {status:response.status,data:await response.json()};}
async function scan(name){const report=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();expect(report.violations).toEqual([]);checks.push(name);}
const report={chapter:profile.chapter,project:profile.title,started_at:new Date().toISOString(),checks,captures,status:'running'};
try{
  await checked('live resource workspace and opaque record navigation',async()=>{await visit('/');await expect(page.getByRole('heading',{name:profile.title,exact:true})).toBeVisible();await expect(page.locator('tbody tr')).toHaveCount(2);});
  await scan('workspace WCAG A/AA');await capture('01-workspace');
  const first=(await call('/api/v1/records?workspace=workspace-east')).data.records[0];
  await visit(`/workflow?record=${first.id}`);
  await checked('real MCP guided review with provenance and structured facts',async()=>{await page.getByRole('button',{name:'Inspect context',exact:true}).click();await expect(page.locator('.result-heading .status')).toHaveText('completed');await expect(page.locator('.evaluation')).toHaveCount(profile.capabilities.length);await expect(page.locator('.provenance')).toContainText('sandbox://');});
  await capture('02-guided-review');
  await checked('feedback persists through API',async()=>{await page.getByLabel('Feedback reason').fill('Useful chapter-specific policy and source evidence');await page.getByRole('button',{name:'Save feedback',exact:true}).click();await expect(page.getByRole('button',{name:'Feedback saved',exact:true})).toBeVisible();});
  await page.getByRole('tab',{name:'Resource JSON',exact:true}).click();await expect(page.locator('.results pre').first()).toContainText(first.id);await capture('03-resource-template');
  await page.getByRole('tab',{name:'Reviewed prompt',exact:true}).click();await expect(page.locator('.results pre').first()).toContainText('1.0');checks.push('live MCP resource and versioned prompt');
  await page.getByRole('tab',{name:'Review workflow',exact:true}).click();
  if(!profile.read_only){
    await checked('independent exact-snapshot sandbox approval',async()=>{
      await page.getByRole('button',{name:'Propose sandbox review',exact:true}).click();await expect(page.locator('.result-heading .status')).toHaveText('pending');
      await expect(page.getByRole('button',{name:'Review approval',exact:true})).toHaveCount(0);
      await page.getByLabel('Demo identity').selectOption('demo-reviewer');await page.getByRole('button',{name:'Review approval',exact:true}).click();
      const dialog=page.getByRole('dialog',{name:'Approve this exact sandbox update?'});await expect(dialog).toBeVisible();await expect(dialog.getByRole('button',{name:'Approve sandbox review',exact:true})).toBeDisabled();
      await capture('04-approval',false);await scan('approval dialog WCAG A/AA');await dialog.getByRole('checkbox').check();await dialog.getByRole('button',{name:'Approve sandbox review',exact:true}).click();await expect(page.locator('.result-heading .status')).toHaveText('approved');await expect(page.getByRole('status')).toContainText('No external system changed');
    });
  }else{await expect(page.getByRole('button',{name:'Propose sandbox review',exact:true})).toHaveCount(0);checks.push('read-only domain has no proposed mutation control');}
  await visit('/capabilities');await expect(page.locator('.capability')).toHaveCount(profile.capabilities.length+(profile.read_only?4:5)+(profile.servers.length-1)*4);await capture('05-mcp-capabilities');checks.push('live MCP discovery with server ownership and contracts');
  const names=[['about','06-about-project'],['concept','07-chapter-concept'],['code','08-explain-code'],['tools','09-tools-frameworks'],['glossary','10-term-glossary'],['safety','11-safety-governance']];
  for(const [slug,name]of names){await visit(`/knowledge/${slug}`);await expect(page.locator('.learning-section').first()).toBeVisible();await capture(name);}
  await visit('/knowledge/code');await scan('code knowledge WCAG A/AA');checks.push('six required chapter-aware Knowledge Base menus');
  for(const [slug]of names){await visit(`/understanding?topic=${slug}`);await expect(page.getByRole('group')).toHaveCount(7);const response=await page.evaluate(async()=>{return Array.from(document.querySelectorAll('fieldset')).map(field=>Array.from(field.querySelectorAll('label')).map(label=>label.textContent));});expect(response.length).toBe(7);}
  await visit('/understanding?topic=about');
  const correct=[profile.domain,profile.concept,profile.entities[0],'Synthetic, source-labeled fixtures','In the host application','Origin and provenance, not guaranteed correctness','No, the README lists unverified production gates'];
  for(let index=0;index<7;index++)await page.getByRole('group').nth(index).getByRole('radio',{name:correct[index],exact:true}).check();
  await page.getByRole('button',{name:'Check answers',exact:true}).click();await expect(page.getByRole('heading',{name:'7 of 7 correct',exact:true})).toBeVisible();await capture('12-understanding');checks.push('42 questions and scored seven-answer assessment');
  await visit('/api');await expect(page.locator('.endpoint')).toHaveCount(17);await page.getByRole('textbox',{name:'Search APIs',exact:true}).fill('/api/v1/health');await page.locator('.endpoint summary').first().click();await page.getByRole('button',{name:'Run GET',exact:true}).click();await expect(page.getByLabel('API response')).toContainText('ready');await capture('13-api-explorer');checks.push('all 17 live OpenAPI operations and actual GET invocation');
  await visit('/docs');await expect(page.locator('.swagger-ui')).toBeVisible();await capture('14-swagger');checks.push('working Swagger UI');
  await visit('/history');await expect(page.locator('.history-row').first()).toBeVisible();await page.getByRole('button',{name:'Audit chain',exact:true}).click();await expect(page.locator('.success')).toContainText('verified');await capture('15-evidence');checks.push('durable workflow and verified hash-linked evidence');
  await page.getByLabel('Demo identity').selectOption('demo-admin');await page.getByRole('link',{name:'Administration',exact:true}).click();const name=profile.capabilities[0].name;
  try{
    const toggle=page.getByRole('checkbox',{name:`Enable ${name}`,exact:true});await expect(toggle).toBeChecked();await toggle.click();await expect(toggle).not.toBeChecked();
    const response=await call('/api/v1/requests','demo-operator','POST',{workspace:'workspace-east',record_id:first.id,parameters:profile.example_parameters,intent:'inspect',reason:'Verify administrator capability enforcement'});expect(response.status).toBe(409);
  }finally{await call('/api/v1/admin/capabilities/'+name,'demo-admin','PATCH',{workspace:'workspace-east',enabled:true});}
  await visit('/admin');await page.getByLabel('Demo identity').selectOption('demo-admin');await page.getByRole('checkbox',{name:`Enable ${name}`,exact:true}).waitFor();await capture('16-administration');checks.push('admin availability controls enforced by the domain boundary');
  await page.route('**/api/v1/records?**',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{category:'dependency_unavailable',message:'Synthetic browser outage',retryable:true,correlation_id:'browser-retry-'+profile.chapter}})}));
  await visit('/');await expect(page.getByRole('alert')).toContainText('browser-retry-'+profile.chapter);await page.unroute('**/api/v1/records?**');await page.getByRole('button',{name:'Retry',exact:true}).click();await expect(page.locator('tbody tr')).toHaveCount(2);checks.push('retryable failures show correlation and recover');
  await page.getByLabel('Demo identity').selectOption('demo-subject');await expect(page.locator('tbody tr')).toHaveCount(1);checks.push('subject-specific resource listing');
  await page.setViewportSize({width:390,height:844});await visit('/');await expect(page.locator('tbody tr')).toHaveCount(2);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);await capture('17-workspace-mobile');
  await page.getByRole('button',{name:'Open navigation',exact:true}).click();await page.getByRole('link',{name:'Knowledge Base',exact:true}).click();await page.getByRole('button',{name:'Open navigation',exact:true}).click();await page.getByRole('link',{name:'Term Glossary',exact:true}).click();await expect(page.getByRole('heading',{name:'Term Glossary',exact:true})).toBeVisible();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.getByRole('button',{name:'Open navigation',exact:true}).click();await expect(page.getByRole('complementary',{name:'Main navigation'}).getByRole('link').last()).toContainText('Check My Understanding');await page.getByRole('button',{name:'Close navigation',exact:true}).click({position:{x:375,y:30}});await capture('18-knowledge-mobile');checks.push('mobile containment and dedicated glossary/bottom assessment navigation');
  expect(errors).toEqual([]);checks.push('no uncaught browser errors');report.status='passed';await unlink(resolve(destination,'failure.png')).catch(()=>{});
}catch(error){report.status='failed';report.error=String(error);await page.screenshot({path:resolve(destination,'failure.png'),fullPage:true}).catch(()=>{});throw error;}
finally{report.finished_at=new Date().toISOString();await writeFile(resolve(directory,'docs/browser-verification.json'),JSON.stringify(report,null,2)+'\n');await browser.close();}
console.log(`CH${profile.chapter}: ${checks.length} browser checks passed; ${captures.length} working screenshots.`);