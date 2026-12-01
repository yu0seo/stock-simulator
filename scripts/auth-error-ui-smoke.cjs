// Reproduce a successful login followed by a quote-provider error using a local test server.
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const assert=require('node:assert/strict');
const base=process.env.CREDIT_TEST_URL||'http://127.0.0.1:8091';
const message='토스증권 Open API의 허용 IP 등록과 이용 권한을 확인해주세요.';
async function main(){
  const browser=await chromium.launch({headless:true,channel:'msedge'});
  try{
    const context=await browser.newContext({viewport:{width:1440,height:1000}});
    const config=await (await context.request.get(base+'/api/config')).json();
    assert.equal(config.auth_mode,'local');assert.equal(config.market_mode,'sample');
    const suffix=Date.now();
    const email='auth-outage-'+suffix+'@example.com',password='local-outage-check-2026',nickname='연결'+String(suffix).slice(-8);
    assert.equal((await context.request.post(base+'/api/auth/signup',{data:{email,password,nickname}})).status(),200);
    assert.equal((await context.request.post(base+'/api/game/start',{data:{difficulty:'hard'}})).status(),200);
    await context.request.post(base+'/api/auth/logout',{data:{}});
    const page=await context.newPage();
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/api/config',route=>route.fulfill({json:{...config,market_mode:'toss',market_open:false,market_error:message}}));
    await page.route('**/api/market',route=>route.fulfill({status:502,json:{detail:message}}));
    await page.route('**/api/portfolio',route=>route.fulfill({status:502,json:{detail:message}}));
    await page.goto(base,{waitUntil:'networkidle'});
    await page.getByRole('button',{name:'로그인 / 회원가입'}).click();
    await page.getByRole('button',{name:'로그인',exact:true}).click();
    await page.getByRole('textbox',{name:'이메일',exact:true}).fill(email);
    await page.getByLabel('비밀번호',{exact:true}).fill(password);
    await page.locator('form').getByRole('button',{name:'로그인',exact:true}).click();
    await page.getByRole('dialog').waitFor({state:'hidden'});
    await page.getByRole('button').filter({hasText:nickname}).first().waitFor();
    await page.getByText('조회 실패',{exact:true}).first().waitFor();
    assert.equal((await (await context.request.get(base+'/api/auth/me')).json()).nickname,nickname);
    await page.getByRole('button',{name:'내 투자',exact:true}).click();
    await page.getByRole('heading',{name:'자산 정보를 불러오지 못했어요'}).waitFor();
    assert.equal(await page.getByRole('button',{name:'여정 시작하기',exact:true}).count(),0);
    // Recover the account fetch. The original hard difficulty and funds must still be present.
    await page.unroute('**/api/portfolio');
    await page.reload({waitUntil:'networkidle'});
    const account=(await (await context.request.get(base+'/api/portfolio')).json()).account;
    assert.equal(account.difficulty,'hard');assert.equal(account.cash,60000000);
    await page.getByRole('button',{name:'설정 및 이용 안내',exact:true}).click();
    await page.getByRole('heading',{name:'여정 설정과 이용 안내'}).waitFor();
    assert.match(await page.locator('.difficulty.selected').innerText(),/벼랑 끝/);
    for(const [label,value] of [['차근차근','20,000,000원'],['아슬아슬','40,000,000원'],['벼랑 끝','60,000,000원']]){
      await page.getByRole('button',{name:new RegExp(label)}).click();
      assert.match(await page.locator('.starting-funds').innerText(),new RegExp(value));
    }
    assert.deepEqual(errors,[]);
    console.log('Outage UI passed: successful login stays signed in, portfolio error stays outside auth, no new-account prompt, all difficulty funds and current hard selection preserved.');
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
