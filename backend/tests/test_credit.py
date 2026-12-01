import asyncio
import copy
import math
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app.services import credit
from app.services.game import create_account,accrue,credit_totals,trade,summary,repay_credit,YEAR_SECONDS
from app.services.store import store
from app.services.leaderboard import Leaderboard
from app.services.market import market
from test_platform import client,signup


def quote(price=100000):
    return [{'symbol':'005930','name':'삼성전자','color':'#2057ad','price':price}]


@pytest.mark.parametrize('difficulty,limit',[('easy',14200000),('normal',28500000),('hard',42800000)])
def test_one_order_uses_all_cash_plus_credit_in_every_difficulty(difficulty,limit):
    a=create_account(difficulty,'sample')
    cash=a['cash']
    assert credit_totals(a)['credit_limit']==limit
    assert credit_totals(a)['credit_buying_power']==cash+limit
    trade(a,'005930','buy',(cash+limit)//100000,100000,'credit')
    assert a['cash']==0
    assert credit_totals(a)['credit_available']==0
    assert credit_totals(a)['credit_principal']==limit
    assert a['trades'][0]['cash_used']==cash and a['trades'][0]['credit_used']==limit
    assert summary(a,quote())['net_assets']==a['initial']
    with pytest.raises(HTTPException):trade(a,'005930','buy',1,100000,'credit')


def test_rounding_example_and_legacy_accounts_are_supported():
    a=create_account('easy','sample')
    a['credit_collateral']=10000000
    assert credit_totals(a)['credit_limit']==7100000
    for key in list(a):
        if key.startswith('credit_'):a.pop(key)
    a['principal']=1000  # Existing repayments do not rewrite the starting funding basis.
    accrue(a)
    assert credit_totals(a)['credit_limit']==14200000
    assert a['credit_positions']=={}


def test_user_example_buys_17100000_of_stock_in_one_order():
    a=create_account('easy','sample')
    a.update(cash=10000000,principal=0,credit_collateral=10000000)
    risk=credit.preview('owner',1,a,'005930',57,300000)
    assert risk['credit_buying_power']==17100000
    assert risk['cash_used']==10000000 and risk['credit_used']==7100000
    assert risk['loss_at_five_percent']==855000
    assert risk['loss_rate_of_cash']==8.55
    trade(a,'005930','buy',57,300000,'credit')
    assert a['cash']==0 and a['credit_positions']['005930']['principal']==7100000
    assert summary(a,quote(300000))['net_assets']==10000000


def test_300000_share_combines_175000_cash_and_125000_credit():
    a=create_account('easy','sample')
    a.update(cash=10000000,principal=0,credit_collateral=10000000)
    risk=credit.preview('owner',1,a,'005930',1,300000)
    assert risk['cash_used']==175000 and risk['credit_used']==125000
    assert risk['additional_daily_interest']==pytest.approx(125000*.09/365)
    assert risk['unleveraged_loss_at_five_percent']==8750
    assert risk['additional_loss_at_five_percent']==6250
    assert risk['loss_rate_of_cash']==pytest.approx(8.5714285714)
    trade(a,'005930','buy',1,300000,'credit')
    assert a['cash']==9825000
    assert a['credit_positions']['005930']['principal']==125000
    assert a['credit_positions']['005930']['quantity']==1
    assert a['trades'][0]['cash_used']+a['trades'][0]['credit_used']==300000


def test_multiple_combined_orders_can_use_the_entire_rounded_budget():
    a=create_account('easy','sample')
    a.update(cash=10000000,principal=0,credit_collateral=10000000)
    for _ in range(57):trade(a,'005930','buy',1,300000,'credit')
    assert a['cash']==0
    assert credit_totals(a)['credit_principal']==7100000
    assert a['positions']['005930']['quantity']==57
    assert summary(a,quote(300000))['net_assets']==10000000


def test_previous_fully_borrowed_holdings_keep_their_original_debt():
    a=create_account('easy','sample')
    a['positions']={'005930':{'quantity':10,'average':100000}}
    a['credit_positions']={'005930':{'quantity':10,'average':100000,'principal':1000000,'interest':90000}}
    # Existing records are not retrospectively converted to mixed funding.
    trade(a,'005930','sell',4,100000,'credit')
    assert credit_totals(a)['credit_principal']==600000
    assert credit_totals(a)['credit_interest']==54000
    assert a['trades'][0]['principal_repaid']==400000


def test_cash_spending_reduces_combined_buying_power_without_creating_credit_debt():
    a=create_account('easy','sample')
    trade(a,'005930','buy',199,100000,'cash')
    totals=credit_totals(a)
    assert totals['credit_available']==71428 and totals['credit_buying_power']==171428
    before=copy.deepcopy(a)
    with pytest.raises(HTTPException):trade(a,'005930','buy',2,100000,'credit')
    assert a==before
    trade(a,'005930','buy',1,100000,'cash')
    assert credit_totals(a)['credit_buying_power']==0
    assert credit_totals(a)['credit_principal']==0


def test_two_interests_accrue_separately_and_partial_sale_settles_proportionally():
    a=create_account('easy','sample')
    a['ends_at']+=3*YEAR_SECONDS
    start=a['accrued_at']
    trade(a,'005930','buy',10,100000,'credit')
    accrue(a,start+YEAR_SECONDS)
    totals=credit_totals(a)
    assert totals['credit_interest']==pytest.approx(37499.94)
    assert a['interest']==400000
    trade(a,'005930','sell',4,90000,'credit')
    assert credit_totals(a)['credit_principal']==pytest.approx(249999.6)
    assert credit_totals(a)['credit_interest']==pytest.approx(22499.964)
    assert a['cash']==pytest.approx(20000000-583334+360000-166666.4-14999.976)
    assert a['trades'][0]['principal_repaid']==pytest.approx(166666.4)
    assert a['trades'][0]['interest_repaid']==pytest.approx(14999.976)
    assert a['credit_positions']['005930']['quantity']==6
    value=summary(a,quote(90000))
    assert value['positions'][0]['credit_quantity']==6
    assert value['total_interest']==pytest.approx(422499.964)
    assert value['net_assets']==round(10000000-100000-400000-37499.94)


def test_new_credit_purchase_is_not_charged_for_time_before_purchase():
    a=create_account('easy','sample');a['ends_at']+=3*YEAR_SECONDS
    start=a['accrued_at']
    trade(a,'005930','buy',10,100000,'credit')
    accrue(a,start+YEAR_SECONDS)
    trade(a,'005930','buy',10,100000,'credit')
    accrue(a,start+2*YEAR_SECONDS)
    assert credit_totals(a)['credit_interest']==pytest.approx(112499.82)


def test_mixed_cash_and_credit_holdings_keep_separate_quantities_and_costs():
    a=create_account('easy','sample')
    trade(a,'005930','buy',10,100000)
    trade(a,'005930','buy',10,200000,'credit')
    trade(a,'005930','sell',5,110000)
    trade(a,'005930','sell',2,190000,'credit')
    p=summary(a,quote())['positions'][0]
    assert p['quantity']==13 and p['cash_quantity']==5 and p['credit_quantity']==8
    assert p['cash_average']==pytest.approx(100000)
    assert p['credit_average']==200000
    assert p['average']==pytest.approx(2100000/13)
    with pytest.raises(HTTPException):trade(a,'005930','sell',6,100000,'cash')
    with pytest.raises(HTTPException):trade(a,'005930','sell',9,100000,'credit')


def test_insufficient_sale_proceeds_leave_debt_that_accrues_and_can_be_repaid():
    a=create_account('easy','sample');a['ends_at']+=3*YEAR_SECONDS
    trade(a,'005930','buy',10,100000,'credit')
    a['cash']=0
    trade(a,'005930','sell',10,10000,'credit')
    assert a['cash']==0 and not a['positions']
    assert credit_totals(a)['credit_principal']==316666
    accrue(a,a['accrued_at']+YEAR_SECONDS)
    assert credit_totals(a)['credit_interest']==pytest.approx(28499.94)
    a['cash']=600000
    repay_credit(a,345166)
    assert a['cash']==pytest.approx(254834.06) and not a['credit_positions']
    assert credit_totals(a)['credit_principal']==0


def test_manual_repayment_pays_interest_first_without_removing_shares():
    a=create_account('easy','sample')
    trade(a,'005930','buy',10,100000,'credit')
    a['credit_positions']['005930']['interest']=90000.25
    repay_credit(a,100000)
    assert credit_totals(a)['credit_interest']==0
    assert credit_totals(a)['credit_principal']==406666.25
    repay_credit(a,406667)
    assert credit_totals(a)['credit_principal']==0
    assert a['positions']['005930']['quantity']==10
    trade(a,'005930','sell',10,100000,'credit')
    assert not a['credit_positions']


def begin(c):
    uid=signup(c)['id']
    assert c.post('/api/game/start',json={'difficulty':'easy'}).status_code==200
    return uid


def order_body(**kwargs):
    return {'symbol':'005930','side':'buy','quantity':10,'funding':'credit',**kwargs}


def test_preview_is_read_only_and_credit_buy_requires_current_risk_acknowledgement(client):
    uid=begin(client)
    before=asyncio.run(store.raw_account(uid))
    assert client.post('/api/trades',json=order_body()).status_code==409
    r=client.post('/api/trades/preview',json=order_body())
    assert r.status_code==200,r.text
    risk=r.json()
    assert risk['amount']==728000 and risk['loss_at_five_percent']==36400
    assert risk['loss_rate_of_initial']==pytest.approx(.364)
    assert risk['cash_used']==424667 and risk['credit_used']==303333
    assert risk['remaining_after']==14200000-303333
    assert risk['additional_daily_interest']==pytest.approx(303333*.09/365)
    assert asyncio.run(store.raw_account(uid))==before
    body=order_body(preview_token=risk['preview_token'])
    assert client.post('/api/trades',json=body).status_code==200
    assert client.post('/api/trades',json=body).status_code==409
    account=client.get('/api/portfolio').json()['account']
    assert account['cash']==20000000-424667
    assert account['credit_principal']==303333
    assert account['positions'][0]['credit_quantity']==10
    assert account['net_assets']<=10000000
    assert 'credit_positions' not in account
    assert asyncio.run(store.raw_account(uid))[0]['credit_positions']['005930']['quantity']==10


@pytest.mark.parametrize('change',['quantity','price','expiry','signature','account'])
def test_changed_credit_order_requires_new_confirmation(change,monkeypatch):
    a=create_account('easy','sample')
    token=credit.preview('owner',1,a,'005930',10,100000)['preview_token']
    uid,qty,price='owner',10,100000
    if change=='quantity':qty=11
    if change=='price':price=100100
    if change=='account':uid='someone-else'
    if change=='signature':token=token[:-1]+('0' if token[-1]!='0' else '1')
    if change=='expiry':monkeypatch.setattr(credit,'time',SimpleNamespace(time=lambda:math.inf))
    with pytest.raises(HTTPException) as exc:credit.verify(token,uid,1,'005930',qty,price)
    assert exc.value.status_code==409


def test_cash_buy_has_no_credit_confirmation_requirement_and_credit_sell_auto_repays(client):
    begin(client)
    assert client.post('/api/trades',json=order_body(funding='cash')).status_code==200
    risk=client.post('/api/trades/preview',json=order_body()).json()
    assert client.post('/api/trades',json=order_body(preview_token=risk['preview_token'])).status_code==200
    assert client.post('/api/trades',json=order_body(side='sell',quantity=4)).status_code==200
    account=client.get('/api/portfolio').json()['account']
    assert account['positions'][0]['cash_quantity']==10
    assert account['positions'][0]['credit_quantity']==6
    assert account['credit_principal']==pytest.approx(303333*.6)
    assert account['trades'][0]['principal_repaid']==pytest.approx(303333*.4)
    assert client.post('/api/credit/repay',json={'amount':100000}).status_code==200
    account=client.get('/api/portfolio').json()['account']
    assert account['credit_principal']<303333*.6


def test_ranking_deducts_credit_debt_and_interest_without_mutating_accounts(client,monkeypatch):
    uid=begin(client)
    a,version=asyncio.run(store.account(uid))
    trade(a,'005930','buy',10,72800,'credit')
    a['credit_positions']['005930']['interest']=10000
    before=copy.deepcopy(a)
    async def accounts():return [{'id':uid,'nickname':'투자자','data':a}]
    monkeypatch.setattr(store,'ranking_accounts',accounts)
    ranks=asyncio.run(Leaderboard().get())
    assert ranks['items'][0]['net_assets']<=9990000
    assert -.101<ranks['items'][0]['return_rate']<=-.1
    assert a==before


def test_preview_checks_auth_limit_and_input(client):
    assert client.post('/api/trades/preview',json=order_body()).status_code==401
    begin(client)
    assert client.post('/api/trades/preview',json=order_body(quantity=100000)).status_code==400
    assert client.post('/api/trades',json=order_body(funding='unlimited')).status_code==422
