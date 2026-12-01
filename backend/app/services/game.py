import math
import time
from fastapi import HTTPException
from app.core.config import settings
from app.services.catalog import DIFFICULTIES

YEAR_SECONDS = 365 * 86400


def ensure_credit(a):
    # Add defaults in memory for older JSON accounts; preserve the existing game.
    a.setdefault('credit_collateral', a['initial'] + DIFFICULTIES[a['difficulty']]['loan'])
    a.setdefault('credit_ratio', settings.credit_collateral_ratio)
    a.setdefault('credit_rate', settings.credit_annual_rate)
    a.setdefault('credit_limit_unit', settings.credit_limit_unit)
    a.setdefault('credit_positions', {})


def credit_totals(a):
    ensure_credit(a)
    principal = sum(p['principal'] for p in a['credit_positions'].values())
    interest = sum(p['interest'] for p in a['credit_positions'].values())
    unit = a['credit_limit_unit']
    limit = math.floor(a['credit_collateral'] / a['credit_ratio'] / unit) * unit
    # A credit order contributes cash alongside the loan; headroom is not a second wallet.
    available = min(max(0, math.floor(limit - principal + 1e-7)),
                    max(0, math.floor(a['cash'] / a['credit_ratio'] + 1e-7)))
    return {'credit_principal': principal, 'credit_interest': interest, 'credit_limit': limit,
            'credit_available': available, 'credit_buying_power': max(0, math.floor(a['cash'] + available)),
            'credit_daily_interest': principal * a['credit_rate'] / 365}


def create_account(difficulty,source):
    d=DIFFICULTIES[difficulty]
    a={'difficulty':difficulty,'initial':settings.initial_capital,'cash':settings.initial_capital+d['loan'],'principal':d['loan'],'rate':d['rate'],'interest':0.0,'accrued_at':time.time(),'started_at':time.time(),'ends_at':time.time()+settings.game_days*86400,'rewards':0,'positions':{},'trades':[],'completed':[],'source':source}
    ensure_credit(a)
    return a

def accrue(a,now=None):
    ensure_credit(a)
    now=time.time() if now is None else now
    elapsed=max(0,now-a['accrued_at'])
    a['interest']+=a['principal']*a['rate']*elapsed/YEAR_SECONDS
    for p in a['credit_positions'].values():
        p['interest']+=p['principal']*a['credit_rate']*elapsed/YEAR_SECONDS
    a['accrued_at']=now

def summary(a,quotes):
    credit=credit_totals(a)
    prices={q['symbol']:q for q in quotes}
    positions=[]
    for symbol,p in a['positions'].items():
        q=prices[symbol]
        c=a['credit_positions'].get(symbol,{})
        cq=c.get('quantity',0)
        cashq=p['quantity']-cq
        cashcost=p['quantity']*p['average']-cq*c.get('average',0)
        positions.append(dict(symbol=symbol,name=q['name'],quantity=p['quantity'],average=p['average'],price=q['price'],value=p['quantity']*q['price'],profit=(q['price']-p['average'])*p['quantity'],color=q['color'],cash_quantity=cashq,credit_quantity=cq,cash_average=cashcost/cashq if cashq else 0,credit_average=c.get('average',0),credit_principal=c.get('principal',0),credit_interest=c.get('interest',0)))
    assets=sum(p['value'] for p in positions)
    net=a['cash']+assets-a['principal']-a['interest']-credit['credit_principal']-credit['credit_interest']
    basis=a['initial']+a['rewards']
    visible={k:v for k,v in a.items() if k!='credit_positions'}
    loan_daily=a['principal']*a['rate']/365
    return {**visible,**credit,'positions':positions,'stock_value':assets,'net_assets':round(net),'profit':round(net-basis),'return_rate':round((net-basis)/basis*100,4),'loan_daily_interest':loan_daily,'daily_interest':round(loan_daily+credit['credit_daily_interest']),'total_principal':a['principal']+credit['credit_principal'],'total_interest':a['interest']+credit['credit_interest'],'days_left':max(0,int((a['ends_at']-time.time())/86400)+1),'status':'bankrupt' if net<=0 else 'ended' if time.time()>=a['ends_at'] else 'active'}

def check_credit_buy(a,quantity,price):
    if time.time()>=a['ends_at']: raise HTTPException(400,'투자 기간이 종료됐어요.')
    amount=quantity*price
    totals=credit_totals(a)
    if amount>totals['credit_buying_power']:
        raise HTTPException(400,'현금과 신용융자를 합친 매수 가능 금액을 초과했어요. 수량을 줄여주세요.')
    # Cash must cover 140% of the borrowed portion. At a rounded-down loan limit,
    # use slightly more cash so the entire remaining cash + loan budget is usable.
    cash_used=max(math.ceil(amount*a['credit_ratio']/(1+a['credit_ratio'])),
                  amount-totals['credit_available'])
    return {'cash_used':cash_used,'credit_used':amount-cash_used}


def trade(a,symbol,side,quantity,price,funding='cash'):
    if time.time()>=a['ends_at']: raise HTTPException(400,'투자 기간이 종료됐어요.')
    ensure_credit(a)
    amount=quantity*price
    p=dict(a['positions'].get(symbol,{'quantity':0,'average':0}))
    c=dict(a['credit_positions'].get(symbol,{'quantity':0,'average':0,'principal':0.0,'interest':0.0}))
    principal_paid=interest_paid=0.0
    cash_used=credit_used=0
    if side=='buy':
        if funding=='credit':
            allocation=check_credit_buy(a,quantity,price)
            cash_used,credit_used=allocation['cash_used'],allocation['credit_used']
            if credit_used:
                c['average']=(c['quantity']*c['average']+amount)/(c['quantity']+quantity)
                c['quantity']+=quantity
                c['principal']+=credit_used
            else:
                funding='cash'
        if funding=='cash':
            if a['cash']<amount: raise HTTPException(400,'주문할 수 있는 예수금이 부족해요.')
            cash_used=amount
        a['cash']-=cash_used
        p['average']=(p['quantity']*p['average']+amount)/(p['quantity']+quantity)
        p['quantity']+=quantity
    else:
        available=c['quantity'] if funding=='credit' else p['quantity']-c['quantity']
        if available<quantity: raise HTTPException(400,'선택한 매수 방식의 보유 수량보다 많이 매도할 수 없어요.')
        cost=p['quantity']*p['average']
        sold_average=c['average'] if funding=='credit' else (cost-c['quantity']*c['average'])/available
        a['cash']+=amount
        if funding=='credit':
            fraction=quantity/c['quantity']
            due_interest,due_principal=c['interest']*fraction,c['principal']*fraction
            payment=min(a['cash'],due_interest+due_principal)
            interest_paid=min(payment,due_interest)
            principal_paid=min(payment-interest_paid,due_principal)
            c['interest']=max(0,c['interest']-interest_paid)
            c['principal']=max(0,c['principal']-principal_paid)
            c['quantity']-=quantity
            a['cash']=max(0,a['cash']-payment)
            if not c['quantity']: c['average']=0
        p['quantity']-=quantity
        p['average']=(cost-sold_average*quantity)/p['quantity'] if p['quantity'] else 0
    if p['quantity']: a['positions'][symbol]=p
    else: a['positions'].pop(symbol,None)
    if c['quantity'] or c['principal']>1e-7 or c['interest']>1e-7: a['credit_positions'][symbol]=c
    else: a['credit_positions'].pop(symbol,None)
    a['trades'].insert(0,{'id':str(time.time_ns()),'symbol':symbol,'side':side,'funding':funding,'quantity':quantity,'price':price,'amount':amount,'cash_used':cash_used,'credit_used':credit_used,'principal_repaid':principal_paid,'interest_repaid':interest_paid,'created_at':time.time()})

def repay(a,amount):
    due=a['principal']+a['interest']
    if amount>a['cash'] or amount>due: raise HTTPException(400,'예수금과 남은 대출금 안에서 상환해주세요.')
    interest_paid=min(amount,a['interest'])
    a['interest']-=interest_paid
    a['principal']-=amount-interest_paid
    a['cash']-=amount


def repay_credit(a,amount):
    totals=credit_totals(a)
    due=totals['credit_principal']+totals['credit_interest']
    if amount>a['cash'] or amount>math.ceil(due) or due<=0:
        raise HTTPException(400,'예수금과 남은 신용융자금 안에서 상환해주세요.')
    remaining=min(amount,due)
    a['cash']-=remaining
    rows=sorted(a['credit_positions'].values(),key=lambda p:p['quantity']>0)
    for key in ('interest','principal'):
        for p in rows:
            paid=min(remaining,p[key])
            p[key]=max(0,p[key]-paid)
            remaining=max(0,remaining-paid)
    a['credit_positions']={s:p for s,p in a['credit_positions'].items() if p['quantity'] or p['principal']>1e-7 or p['interest']>1e-7}
