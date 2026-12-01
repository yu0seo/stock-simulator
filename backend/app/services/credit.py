"""Bind risk acknowledgement to the server's account version and quoted price."""
import base64
import hashlib
import hmac
import json
import math
import secrets
import time
from fastapi import HTTPException
from app.services.game import check_credit_buy, credit_totals

_KEY = secrets.token_bytes(32)


def preview(uid, version, a, symbol, quantity, price):
    allocation = check_credit_buy(a, quantity, price)
    amount = quantity * price
    credit = credit_totals(a)
    payload = {'uid': uid, 'version': version, 'symbol': symbol, 'quantity': quantity,
               'price': price, 'expires': time.time() + 120}
    encoded = base64.urlsafe_b64encode(json.dumps(payload, sort_keys=True).encode()).decode()
    token = encoded + '.' + hmac.new(_KEY, encoded.encode(), hashlib.sha256).hexdigest()
    loss = amount * 0.05
    cash_used, credit_used = allocation['cash_used'], allocation['credit_used']
    remaining_after = min(max(0, math.floor(credit['credit_limit'] - credit['credit_principal'] - credit_used + 1e-7)),
                          max(0, int((a['cash'] - cash_used) / a['credit_ratio'] + 1e-7)))
    return {**credit, **allocation, 'symbol': symbol, 'quantity': quantity, 'price': price, 'amount': amount,
            'remaining_after': remaining_after, 'cash_after': a['cash'] - cash_used,
            'buying_power_after': a['cash'] - cash_used + remaining_after, 'annual_rate': a['credit_rate'],
            'collateral': a['credit_collateral'], 'collateral_ratio': a['credit_ratio'],
            'initial_capital': a['initial'], 'loss_at_five_percent': loss,
            'loss_rate_of_initial': loss / a['initial'] * 100,
            'loss_rate_of_cash': loss / cash_used * 100,
            'unleveraged_loss_at_five_percent': cash_used * .05,
            'additional_loss_at_five_percent': credit_used * .05,
            'additional_daily_interest': credit_used * a['credit_rate'] / 365,
            'loan_daily_interest': a['principal'] * a['rate'] / 365,
            'total_daily_interest_after': (a['principal'] * a['rate'] +
                                           (credit['credit_principal'] + credit_used) * a['credit_rate']) / 365,
            'preview_token': token}


def verify(token, uid, version, symbol, quantity, price):
    try:
        encoded, signature = token.split('.')
        expected = hmac.new(_KEY, encoded.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected): raise ValueError()
        payload = json.loads(base64.urlsafe_b64decode(encoded))
        if payload['expires'] < time.time() or any(payload[k] != value for k, value in
            [('uid', uid), ('version', version), ('symbol', symbol), ('quantity', quantity), ('price', price)]):
            raise ValueError()
    except (ValueError, KeyError, TypeError):
        raise HTTPException(409, '가격·계정 정보가 바뀌었거나 위험 안내가 만료됐어요. 신용융자 안내를 다시 확인해주세요.') from None
